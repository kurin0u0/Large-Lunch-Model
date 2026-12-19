"""HTTP/SSE adapter. Only Java can admit and settle a turn."""

import asyncio
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, Any

import httpx
from anyio import CancelScope
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .contracts import PROVIDER_DEADLINE, RequestId, Settings, Turn, Usage
from .providers import (
    REGISTRY,
    MockProvider,
    OpenAIProvider,
    Prompt,
    ProviderRejected,
    Reply,
    compact,
    prepare,
    validate_reply,
)

# Java has already applied the public 32 KiB limit. This envelope adds the candidate snapshot.
SNAPSHOT_LIMIT = 256 * 1024
HEARTBEAT_SECONDS = 15


class ServiceBoundary:
    def __init__(self, app: ASGIApp, token: str):
        self.app = app
        self.expected = f"Bearer {token}".encode("ascii")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/health":
            await self.app(scope, receive, send)
            return
        auth = [value for key, value in scope["headers"] if key == b"authorization"]
        if len(auth) != 1 or not secrets.compare_digest(auth[0], self.expected):
            await JSONResponse({"code": "FORBIDDEN"}, status_code=401)(scope, receive, send)
            return

        size = 0

        async def limited_receive() -> Message:
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > SNAPSHOT_LIMIT:
                raise HTTPException(413, "REQUEST_TOO_LARGE")
            return message

        await self.app(scope, limited_receive, send)


@dataclass
class Dispatch:
    turn: Turn
    prompt: Prompt
    cancelled: bool = False
    started: bool = False
    task: asyncio.Task[Reply] | None = None


def create_app(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    active: dict[str, Dispatch] = {}
    capacity = settings.ai_max_active_per_provider
    mock = MockProvider(settings)
    provider: MockProvider | OpenAIProvider
    client: httpx.AsyncClient

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        nonlocal client, provider
        async with httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            transport=transport,
            limits=httpx.Limits(max_connections=capacity * 2, max_keepalive_connections=capacity),
            timeout=httpx.Timeout(PROVIDER_DEADLINE, connect=5, pool=2),
        ) as client:
            provider = mock if settings.ai_provider == "mock" else OpenAIProvider(settings, client)
            yield

    api = FastAPI(
        title="Large Lunch Internal AI",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/internal/v1/openapi.json" if settings.app_env in ("local", "ci") else None,
    )
    api.add_middleware(ServiceBoundary, token=settings.java_to_ai_token.get_secret_value())

    @api.exception_handler(HTTPException)
    async def domain_error(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse({"code": exc.detail}, status_code=exc.status_code)

    @api.exception_handler(RequestValidationError)
    async def validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        # FastAPI's default error includes invalid field values, potentially conversation text.
        return JSONResponse({"code": "VALIDATION_ERROR"}, status_code=422)

    @api.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "UP"}

    @api.get("/internal/v1/agents")
    async def agents() -> dict[str, Any]:
        return {
            "provider": settings.ai_provider,
            "model": settings.model,
            "persona": REGISTRY["persona"],
            "skill": REGISTRY["skill"],
            "capabilities": REGISTRY["capabilities"],
        }

    async def callback(request_id: str, action: str, data: dict[str, int]) -> int:
        url = f"{settings.java_base_url}internal/v1/ai-requests/{request_id}/{action}"
        try:
            async with asyncio.timeout(5):
                response = await client.post(
                    url,
                    json=data,
                    headers={
                        "Authorization": f"Bearer {settings.ai_to_java_token.get_secret_value()}",
                    },
                )
                if action == "claim" and response.status_code in (401, 403, 409):
                    try:
                        problem = response.json()
                    except ValueError:
                        problem = None
                    code = problem.get("code") if isinstance(problem, dict) else None
                    if isinstance(code, str) and (response.status_code, code) in {
                        (409, "DATA_CHANGED"),
                        (401, "SESSION_REVOKED"),
                        (403, "SOURCE_NOT_PERMITTED"),
                    }:
                        raise HTTPException(response.status_code, code)
                return response.status_code
        except (TimeoutError, httpx.HTTPError):
            return 503

    async def report(turn: Turn, usage: Usage) -> bool:
        # A client disconnect should not interrupt an already known receipt.
        status = 503
        with CancelScope(shield=True):
            status = await callback(turn.requestId, "usage", usage.model_dump())
        return 200 <= status < 300

    async def admit(turn: Turn) -> AsyncIterator[Dispatch]:
        if turn.provider != settings.ai_provider:
            raise HTTPException(409, "PROVIDER_MISMATCH")
        if turn.provider != "mock" and not all(item.externalAllowed for item in turn.candidates):
            raise HTTPException(403, "SOURCE_NOT_PERMITTED")
        if turn.requestId in active:
            raise HTTPException(409, "DISPATCH_REJECTED")
        # One event loop per process. No await between the capacity check and insertion.
        if len(active) >= capacity:
            raise HTTPException(503, "AI_CAPACITY_EXHAUSTED")
        try:
            dispatch = Dispatch(turn, prepare(turn, settings))
        except ValueError:
            raise HTTPException(422, "INPUT_LIMIT_EXCEEDED") from None
        active[turn.requestId] = dispatch
        claimed = False
        try:
            status = await callback(turn.requestId, "claim", {})
            if not 200 <= status < 300:
                raise HTTPException(409 if status < 500 else 503, "DISPATCH_REJECTED")
            claimed = True
            yield dispatch
        finally:
            if dispatch.task is not None and not dispatch.task.done():
                dispatch.task.cancel()
            active.pop(turn.requestId, None)
            if claimed and not dispatch.started:
                await report(turn, Usage(inputTokens=0, outputTokens=0))

    async def infer(dispatch: Dispatch) -> Reply:
        dispatch.started = True
        async with asyncio.timeout(PROVIDER_DEADLINE):
            return await provider.infer(dispatch.prompt, dispatch.turn)

    async def stream(dispatch: Dispatch) -> AsyncIterator[str]:
        turn = dispatch.turn
        seq = 0

        def event(name: str, **fields: object) -> str:
            nonlocal seq
            seq += 1
            data = compact({"requestId": turn.requestId, "seq": seq, **fields})
            return f"event: {name}\ndata: {data}\n\n"

        yield event("status", state="RUNNING")
        try:
            if dispatch.cancelled:
                raise asyncio.CancelledError
            dispatch.task = asyncio.create_task(infer(dispatch))
            while not dispatch.task.done():
                done, _ = await asyncio.wait({dispatch.task}, timeout=HEARTBEAT_SECONDS)
                if not done:
                    yield ": heartbeat\n\n"
            reply = dispatch.task.result()
            # Report known usage even when the reply fails schema or candidate validation.
            reported = await report(turn, reply.usage)
            result = validate_reply(dispatch.prompt, turn, reply)
            yield event("result", **result, model=settings.model, usageReported=reported)
        except asyncio.CancelledError:
            if not dispatch.cancelled:
                raise
            yield event("error", code="CANCELLED")
        except ProviderRejected as rejection:
            if rejection.usage is not None:
                await report(turn, rejection.usage)
            yield event("error", code="AI_TEMPORARILY_UNAVAILABLE")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
            await report(turn, Usage(inputTokens=0, outputTokens=0))
            yield event(
                "error",
                code="PROVIDER_TIMEOUT"
                if isinstance(exc, httpx.TimeoutException)
                else "AI_TEMPORARILY_UNAVAILABLE",
            )
        except (httpx.TimeoutException, TimeoutError):
            yield event("error", code="PROVIDER_TIMEOUT")
        except httpx.HTTPError:
            yield event("error", code="AI_TEMPORARILY_UNAVAILABLE")
        except (TypeError, KeyError, ValueError, IndexError, AttributeError):
            yield event("error", code="INVALID_MODEL_OUTPUT")
        finally:
            if dispatch.task is not None and not dispatch.task.done():
                dispatch.task.cancel()
        yield event("done")

    @api.post(
        "/internal/v1/recommendations/stream",
        response_class=StreamingResponse,
        responses={
            200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
            401: {"description": "Invalid service credentials or revoked session"},
            403: {"description": "Candidate not approved for external processing"},
            409: {"description": "Claim denied or provider mismatch"},
            503: {"description": "Capacity exhausted or claim unavailable"},
        },
    )
    async def recommend(
        dispatch: Annotated[Dispatch, Depends(admit)],
    ) -> StreamingResponse:
        return StreamingResponse(
            stream(dispatch),
            media_type="text/event-stream",
            headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
        )

    @api.post("/internal/v1/ai-requests/{request_id}/cancel")
    async def cancel(request_id: RequestId) -> dict[str, bool]:
        dispatch = active.get(request_id)
        if dispatch is None or (dispatch.task is not None and dispatch.task.done()):
            return {"accepted": False}
        dispatch.cancelled = True
        if dispatch.task is not None:
            dispatch.task.cancel()
        return {"accepted": True}

    if settings.ai_mock_barrier:

        @api.get("/internal/v1/mock")
        async def stats() -> dict[str, int]:
            return mock.stats()

        @api.post("/internal/v1/mock/release")
        async def release() -> dict[str, int]:
            mock.latch.set()
            return mock.stats()

        @api.post("/internal/v1/mock/reset")
        async def reset() -> dict[str, int]:
            if active:
                raise HTTPException(409, "MOCK_BUSY")
            mock.reset()
            return mock.stats()

    return api

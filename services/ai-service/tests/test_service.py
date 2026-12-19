"""Synthetic contract tests. No network, provider key, catalog or database required."""

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.contracts import Settings
from app.server import SNAPSHOT_LIMIT, create_app

INBOUND = "a" * 40
OUTBOUND = "b" * 40
AUTH = {"Authorization": f"Bearer {INBOUND}"}
STREAM = "/internal/v1/recommendations/stream"
MOCK = "/internal/v1/mock"
BASE = "/internal/v1/ai-requests/turn-42"
TURN = {
    "requestId": "turn-42",
    "provider": "mock",
    "message": "Any ideas for lunch?",
    "budgetCents": 2000,
    "candidates": [
        {"id": "item-7", "name": "Steamed noodles", "cents": 1650},
        {"id": "item-9", "name": "Yellow curry", "cents": 1210},
    ],
}
EXTERNAL = {
    "ai_provider": "openai",
    "ai_allow_external": True,
    "openai_api_key": "synthetic-provider-key",
}
APPROVED = {
    **TURN,
    "provider": "openai",
    "candidates": [dict(item, externalAllowed=True) for item in TURN["candidates"]],
}


@pytest.fixture(autouse=True)
def isolate_model_config(monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL_ALLOWLIST", raising=False)


def config(**kwargs):
    options = {
        "java_to_ai_token": INBOUND,
        "ai_to_java_token": OUTBOUND,
        "app_env": "ci",
        "java_base_url": "http://business-api:8080",
        "ai_provider": "mock",
        "ai_allow_external": False,
        "ai_mock_barrier": False,
        "ai_mock_delay_ms": 0,
        "ai_max_active_per_provider": 5,
        "openai_api_key": None,
    }
    return Settings(**(options | kwargs))


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "private, no-store"
    chunks = [chunk.splitlines() for chunk in response.text.strip().split("\n\n")]
    return [
        (name.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for name, data in chunks
    ]


class FakeNetwork:
    def __init__(self, *, claim=200, usage=200, choice=None, failure=None):
        self.claim = claim
        self.usage = usage
        self.choice = choice or {"index": 0, "reason": "preference"}
        self.failure = failure
        self.response_model = "gpt-4.1-mini-2025-04-14"
        self.requests = []
        self.claimed = set()

    def __call__(self, request):
        self.requests.append(request)
        assert request.method == "POST"
        if request.url.host == "api.openai.com":
            assert request.headers["authorization"] == "Bearer synthetic-provider-key"
            if self.failure:
                raise self.failure
            return httpx.Response(
                200,
                json={
                    "model": self.response_model,
                    "usage": {"prompt_tokens": 215, "completion_tokens": 34},
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": json.dumps(self.choice)},
                        }
                    ],
                },
            )
        assert request.url.host == "business-api"
        assert request.headers["authorization"] == f"Bearer {OUTBOUND}"
        if request.url.path.endswith("/claim"):
            assert json.loads(request.content) == {}
            if request.url.path in self.claimed:
                return httpx.Response(409)
            self.claimed.add(request.url.path)
            return httpx.Response(self.claim)
        assert request.url.path.endswith("/usage")
        return httpx.Response(self.usage)

    def client(self, **kwargs):
        app = create_app(config(**kwargs), httpx.MockTransport(self))
        return TestClient(app, headers=AUTH)


def test_internal_scope_and_no_sensitive_error_echo():
    net = FakeNetwork()
    with net.client() as client:
        assert client.get("/health", headers={"Authorization": ""}).json() == {"status": "UP"}
        assert client.get("/internal/v1/mock").status_code == 404
        assert client.get("/docs").status_code == 404
        assert client.get("/internal/v1/agents").json()["model"] == "deterministic-v1"
        for token in ("", f"Bearer {OUTBOUND}"):
            response = client.post(STREAM, headers={"Authorization": token}, content="bad-json")
            assert response.status_code == 401
        invalid = client.post(STREAM, json={**TURN, "unknown": "private conversation"})
        assert invalid.status_code == 422
        assert "private conversation" not in invalid.text
        response = client.post(STREAM, content=b"x" * (SNAPSHOT_LIMIT + 1))
        assert response.status_code == 413
    assert net.requests == []


@pytest.mark.parametrize(
    "fields",
    [
        {"app_env": "production", "ai_mock_barrier": True},
        {"ai_provider": "openai", "ai_allow_external": True},
        {**EXTERNAL, "ai_allow_external": False},
        {**EXTERNAL, "ai_mock_delay_ms": 100},
        {"ai_to_java_token": INBOUND},
        {"java_to_ai_token": "short"},
        {"java_base_url": "http://user:password@localhost:8080/api"},
    ],
)
def test_configuration_guards(fields):
    with pytest.raises(ValidationError):
        config(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"provider": "openai"},
        {"requestId": "../other"},
        {"message": "a" * 2001},
        {"message": "午餐" * 1000},
        {"budgetCents": 1200},
        {"budgetCents": "3000"},
        {"candidates": [TURN["candidates"][0]] * 2},
        {"candidates": []},
        {"candidates": [{"cents": 11, "id": "1", "externalAllowed": "true"}]},
        {"candidates": [{"cents": 11, "id": "1", "review": "confidential"}]},
    ],
)
def test_snapshot_rejected_before_claim(fields):
    net = FakeNetwork()
    with net.client() as client:
        assert client.post(STREAM, json={**TURN, **fields}).status_code in (409, 422)
    assert net.requests == []


def test_mock_dispatch_stream_history_truncation_usage_and_replay():
    net = FakeNetwork()
    with net.client() as client:
        turn = {**TURN, "history": ["x" * 2000] * 10}
        sse = events(client.post(STREAM, json=turn))
        assert [name for name, _ in sse] == ["status", "result", "done"]
        assert [data["seq"] for _, data in sse] == [1, 2, 3]
        assert all(data["requestId"] == "turn-42" for _, data in sse)
        result = sse[1][1]
        assert result["id"] == "item-9" and result["quantity"] == 1
        assert result["truncated"] and result["usageReported"]
        assert 0 < result["usage"]["inputTokens"] <= 6000
        assert json.loads(net.requests[1].content) == result["usage"]
        assert client.post(STREAM, json=turn).status_code == 409
    assert [r.url.path for r in net.requests] == [BASE + "/claim", BASE + "/usage", BASE + "/claim"]


@pytest.mark.parametrize("status", [302, 403, 409, 503])
def test_claim_failure_never_calls_provider(status):
    net = FakeNetwork(claim=status)
    with net.client(**EXTERNAL) as client:
        assert client.post(STREAM, json=APPROVED).status_code in (409, 503)
    assert len(net.requests) == 1


def test_source_policy_must_cover_every_candidate():
    net = FakeNetwork()
    with net.client(**EXTERNAL) as client:
        mixed = [APPROVED["candidates"][0], TURN["candidates"][1]]
        assert client.post(STREAM, json={**APPROVED, "candidates": mixed}).status_code == 403
    assert net.requests == []


def test_adapter_uses_only_approved_fields_and_preserves_usage_on_callback_outage():
    net = FakeNetwork(usage=503)
    with net.client(**EXTERNAL) as client:
        result = events(client.post(STREAM, json=APPROVED))[1][1]
    assert len(net.requests) == 3
    body = net.requests[1].content.decode()
    for secret in (INBOUND, OUTBOUND, "turn-42", "item-7", "externalAllowed"):
        assert secret not in body
    assert json.loads(body)["max_completion_tokens"] == 1000
    assert result["id"] == "item-7" and result["usageReported"] is False
    assert result["usage"] == {"inputTokens": 215, "outputTokens": 34}


def test_overview_never_forwards_personal_message_or_history():
    net = FakeNetwork(choice={"index": 1, "reason": "overview"})
    with net.client(**EXTERNAL) as client:
        payload = {**APPROVED, "task": "overview", "history": ["private history"]}
        assert events(client.post(STREAM, json=payload))[1][0] == "result"
    assert b"private history" not in net.requests[1].content
    assert TURN["message"].encode() not in net.requests[1].content


@pytest.mark.parametrize(
    "choice",
    [
        {"index": -1, "reason": "value"},
        {"index": 99, "reason": "value"},
        {"index": 1, "reason": "value", "url": "not-allowed"},
        {"index": 0, "reason": "value"},
        {"index": 1, "reason": "overview"},
        {"index": 1, "reason": "<script>..."},
    ],
)
def test_invalid_model_output_is_not_rendered_or_retried_but_usage_is_reported(choice):
    net = FakeNetwork(choice=choice)
    with net.client(**EXTERNAL) as client:
        sse = events(client.post(STREAM, json=APPROVED))
    assert [event for event, _ in sse] == ["status", "error", "done"]
    assert sse[1][1]["code"] == "INVALID_MODEL_OUTPUT"
    assert len(net.requests) == 3
    assert net.requests[2].url.path == BASE + "/usage"


def test_unknown_usage_is_not_reported_as_zero_and_no_fallback():
    net = FakeNetwork(failure=httpx.ReadTimeout("private details"))
    with net.client(**EXTERNAL) as client:
        sse = events(client.post(STREAM, json=APPROVED))
    assert sse[1][1]["code"] == "PROVIDER_TIMEOUT"
    assert "private details" not in str(sse)
    assert len(net.requests) == 2


def test_barrier_rejects_excess_without_waiting_and_supports_cancellation():
    net = FakeNetwork()
    with (
        net.client(ai_mock_barrier=True, ai_max_active_per_provider=1) as client,
        ThreadPoolExecutor(1) as pool,
    ):
        running = pool.submit(client.post, STREAM, json=TURN)
        try:
            deadline = time.monotonic() + 3
            while client.get(MOCK).json()["waiting"] < 1:
                assert time.monotonic() < deadline
                time.sleep(0.01)
            assert client.post(STREAM, json=TURN).status_code == 409
            assert client.post(STREAM, json={**TURN, "requestId": "other"}).status_code == 503
            assert client.post(MOCK + "/reset").status_code == 409
            assert client.post(BASE + "/cancel").json() == {"accepted": True}
            assert events(running.result(3))[1][1]["code"] == "CANCELLED"
            assert client.get(MOCK).json() == {"started": 1, "active": 0, "peak": 1, "waiting": 0}
            assert client.post(MOCK + "/reset").json()["started"] == 0
        finally:
            client.post(MOCK + "/release")
        assert client.post(BASE + "/cancel").json() == {"accepted": False}
        assert len(net.requests) == 1
        other = {**TURN, "requestId": "other", "message": "I want steamed noodles"}
        assert events(client.post(STREAM, json=other))[1][1]["id"] == "item-7"


def test_remove_contact_details_from_external_turns():
    net = FakeNetwork()
    with net.client(**EXTERNAL) as client:
        payload = {
            **APPROVED,
            "message": "I live at 123 Sample Road. Prefer Yellow curry near https://example.test/",
            "history": ["email alice@example.test, call +61 478 111 222"],
        }
        assert events(client.post(STREAM, json=payload))[1][0] == "result"
    body = net.requests[1].content.decode()
    assert "example.test" not in body and "123 Sample Road" not in body and "478" not in body
    assert "Yellow curry" in body


@pytest.mark.parametrize(
    ("model", "allowlist"),
    [
        ("gpt-4.1-nano-2025-04-14", ["gpt-4.1-mini-2025-04-14"]),
        ("gpt-4.1-mini", ["gpt-4.1-mini"]),
        ("gpt-4.1-mini-2025-04-14", []),
        ("gpt-4.1-mini-2025-04-14", ["gpt-4.1-mini-2025-04-14", "*"]),
    ],
)
def test_rejects_unapproved_or_unpinned_model_on_startup(monkeypatch, model, allowlist):
    monkeypatch.setenv("OPENAI_MODEL", model)
    monkeypatch.setenv("OPENAI_MODEL_ALLOWLIST", json.dumps(allowlist))
    with pytest.raises(ValidationError):
        config(**EXTERNAL)


def test_registry_provider_request_and_result_share_the_selected_snapshot(monkeypatch):
    net = FakeNetwork()
    net.response_model = "gpt-4.1-nano-2025-04-14"
    monkeypatch.setenv("OPENAI_MODEL", net.response_model)
    monkeypatch.setenv("OPENAI_MODEL_ALLOWLIST", json.dumps([net.response_model]))
    with net.client(**EXTERNAL) as client:
        assert client.get("/internal/v1/agents").json()["model"] == net.response_model
        result = events(client.post(STREAM, json=APPROVED))[1][1]
    assert result["model"] == net.response_model
    assert json.loads(net.requests[1].content)["model"] == net.response_model
    assert json.loads(net.requests[1].content)["max_completion_tokens"] == 1000
    assert len(net.requests) == 3
    assert config().model == "deterministic-v1"


def test_unexpected_provider_model_is_rejected_but_charged_once():
    net = FakeNetwork()
    net.response_model = "gpt-4.1-nano-2025-04-14"
    with net.client(**EXTERNAL) as client:
        sse = events(client.post(STREAM, json=APPROVED))
    assert sse[1][1]["code"] == "INVALID_MODEL_OUTPUT"
    assert len(net.requests) == 3
    assert json.loads(net.requests[2].content) == {"inputTokens": 215, "outputTokens": 34}


def test_no_implicit_local_profile(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = Settings(java_to_ai_token=INBOUND, ai_to_java_token=OUTBOUND)
    assert settings.app_env == "prod"
    with TestClient(create_app(settings), headers=AUTH) as client:
        assert client.get("/internal/v1/openapi.json").status_code == 404


@pytest.mark.parametrize(
    "options",
    [
        {"java_to_ai_token": "local-" + INBOUND},
        {"ai_to_java_token": "CHANGE_ME" + OUTBOUND},
        {**EXTERNAL, "openai_api_key": "   "},
        {**EXTERNAL, "openai_api_key": "abc\ndef"},
    ],
)
def test_production_configuration_rejects_placeholder_secrets(options):
    with pytest.raises(ValidationError):
        config(app_env="prod", **options)


@pytest.mark.parametrize(
    ("status", "code"),
    [(409, "DATA_CHANGED"), (401, "SESSION_REVOKED"), (403, "SOURCE_NOT_PERMITTED")],
)
def test_claim_codes_are_preserved_without_forwarding_sensitive_details(status, code):
    class Rejected(FakeNetwork):
        def __call__(self, request):
            assert request.url.path == BASE + "/claim"
            return httpx.Response(status, json={"code": code, "message": "private"})

    with Rejected().client(**EXTERNAL) as client:
        response = client.post(STREAM, json=APPROVED)
    assert response.status_code == status
    assert response.json() == {"code": code}


class ProviderResponse(FakeNetwork):
    def __init__(self, status, body):
        super().__init__()
        self.status = status
        self.body = body

    def __call__(self, request):
        if request.url.host == "api.openai.com":
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)
        return super().__call__(request)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500, 503])
def test_provider_errors_report_zero_only_on_explicit_rejection(status):
    net = ProviderResponse(status, {"error": {"message": "private"}})
    with net.client(**EXTERNAL) as client:
        response = client.post(STREAM, json=APPROVED)
    assert "private" not in response.text
    assert events(response)[1][1]["code"] == "AI_TEMPORARILY_UNAVAILABLE"
    if status < 500:
        assert len(net.requests) == 3 and net.requests[2].url.path == BASE + "/usage"
        assert json.loads(net.requests[2].content) == {"inputTokens": 0, "outputTokens": 0}
    else:
        assert len(net.requests) == 2


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ConnectTimeout])
def test_unreachable_provider_has_no_token_charge(failure):
    net = FakeNetwork(failure=failure("private"))
    with net.client(**EXTERNAL) as client:
        response = client.post(STREAM, json=APPROVED)
    assert events(response)[1][0] == "error" and "private" not in response.text
    assert json.loads(net.requests[2].content) == {"inputTokens": 0, "outputTokens": 0}


@pytest.mark.parametrize("tokens", [6150, 2147483647, -1, 2147483648, 1.5, True, "60", None])
def test_report_actual_receipt_even_when_over_reservation(tokens):
    net = ProviderResponse(
        200, {"usage": {"prompt_tokens": tokens, "completion_tokens": 1150}, "choices": []}
    )
    with net.client(**EXTERNAL) as client:
        response = client.post(STREAM, json=APPROVED)
    assert events(response)[1][1]["code"] == "INVALID_MODEL_OUTPUT"
    if type(tokens) is int and 0 <= tokens <= 2147483647:
        assert json.loads(net.requests[2].content) == {"inputTokens": tokens, "outputTokens": 1150}
    else:
        assert len(net.requests) == 2


@pytest.mark.parametrize(
    "message", ["中" * 1333 + "a", '"' * 1000, "\\" * 1000, "\t" * 1333 + "a", "a@b." * 500]
)
def test_budget_accepts_boundary_messages_even_when_candidate_is_large(message):
    net = FakeNetwork()
    with net.client(**EXTERNAL) as client:
        response = client.post(
            STREAM,
            json={
                **APPROVED,
                "message": message,
                "candidates": [dict(APPROVED["candidates"][0], name="中" * 512)],
            },
        )
    assert events(response)[1][0] == "result"
    assert len(net.requests[1].content) + 256 <= 6000


@pytest.mark.parametrize(
    "message", ["中" * 1334, '"' * 1001, "\\" * 1001, "\n" * 1334, "\x01" * 572]
)
def test_message_budget_rejected_before_claim(message):
    net = FakeNetwork()
    with net.client() as client:
        assert client.post(STREAM, json={**TURN, "message": message}).status_code == 422
    assert not net.requests


@pytest.mark.parametrize("before_inference", [True, False])
def test_asgi_cancel_before_inference_or_disconnect_after_heartbeat(monkeypatch, before_inference):
    from app import server

    assert server.HEARTBEAT_SECONDS == 15
    monkeypatch.setattr(server, "HEARTBEAT_SECONDS", 0.01)
    net = FakeNetwork()
    app = create_app(
        config(ai_mock_barrier=True, ai_max_active_per_provider=1), httpx.MockTransport(net)
    )

    async def exercise():
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), headers=AUTH, base_url="http://api"
            ) as client,
        ):
            disconnected = asyncio.Event()
            sent = False

            async def receive():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": json.dumps(TURN).encode()}
                await disconnected.wait()
                return {"type": "http.disconnect"}

            async def send(frame):
                chunk = frame.get("body", b"")
                if before_inference and chunk.startswith(b"event: status"):
                    assert (await client.post(BASE + "/cancel")).json()["accepted"]
                if chunk.startswith(b": heartbeat"):
                    disconnected.set()

            await app(
                {
                    "type": "http",
                    "asgi": {"version": "3.0", "spec_version": "2.3"},
                    "http_version": "1.1",
                    "method": "POST",
                    "scheme": "http",
                    "path": STREAM,
                    "query_string": b"",
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"authorization", AUTH["Authorization"].encode()),
                    ],
                },
                receive,
                send,
            )
            stats = (await client.get(MOCK)).json()
            assert stats["active"] == 0
            assert (await client.post(MOCK + "/reset")).is_success
            if before_inference:
                assert stats["started"] == 0
                assert json.loads(net.requests[1].content) == {"inputTokens": 0, "outputTokens": 0}
            else:
                assert stats["started"] == 1 and disconnected.is_set()
                assert len(net.requests) == 1

    async def bounded():
        async with asyncio.timeout(3):
            await exercise()

    asyncio.run(bounded())


@pytest.mark.parametrize("status", [429, 500])
def test_provider_error_with_actual_usage_preserves_receipt(status):
    net = ProviderResponse(
        status,
        {"error": {"message": "private"}, "usage": {"prompt_tokens": 60, "completion_tokens": 3}},
    )
    with net.client(**EXTERNAL) as client:
        assert events(client.post(STREAM, json=APPROVED))[1][0] == "error"
    assert json.loads(net.requests[2].content) == {"inputTokens": 60, "outputTokens": 3}

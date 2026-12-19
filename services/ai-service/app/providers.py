"""One bounded model call per granted turn. No tools, repair pass or provider fallback."""

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from langchain_core.prompts import ChatPromptTemplate

from .contracts import INPUT_LIMIT, OUTPUT_LIMIT, Candidate, Choice, Settings, Turn, Usage

PROMPTS = Path(__file__).parent / "prompts"
REGISTRY = json.loads((PROMPTS / "registry.json").read_text("utf-8"))
TEMPLATES = {
    task: ChatPromptTemplate.from_messages(
        [
            ("system", (PROMPTS / f"{REGISTRY['persona']}.md").read_text("utf-8")),
            ("system", (PROMPTS / f"{prompt}.md").read_text("utf-8")),
            ("human", "{payload}"),
        ]
    )
    for task, prompt in REGISTRY["prompts"].items()
}
FORMAT = {
    "type": "json_schema",
    "json_schema": {"name": "lunch_choice", "strict": True, "schema": Choice.model_json_schema()},
}
MODEL_ENDPOINT = "https://api.openai.com/v1/chat/completions"


# Java sends no profile fields. Limit accidental disclosure in free-text turns too.
CONTACT = re.compile(
    r"https?://\S+|[\w.+-]+@[\w.-]+|\bBearer\s+\S+|"
    r"\+?\d[\d -]{7,}\d|"
    r"\b\d{1,5}\s+(?:[a-z]+\s+){1,4}(?:rd|road|st|street|avenue|ave|drive|dr|lane|ln)\b",
    re.IGNORECASE,
)


def compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Prompt:
    body: dict[str, Any]
    items: list[Candidate]
    input_bound: int
    truncated: bool


def prepare(turn: Turn, settings: Settings) -> Prompt:
    """Count UTF-8 bytes conservatively, including schema and chat framing. Trim oldest context."""
    personal = turn.task == "recommendation"
    history = list(turn.history or []) if personal else []
    message = turn.message
    if personal and settings.ai_provider == "openai":
        history = [CONTACT.sub("*", text) for text in history]
        message = CONTACT.sub("*", message)
    items = list(turn.candidates)
    truncated = False
    while items:
        data: dict[str, Any] = {
            "items": [{"cents": item.cents, "name": item.name} for item in items]
        }
        if personal:
            data.update(message=message, history=history, budgetCents=turn.budgetCents)
        messages = TEMPLATES[turn.task].format_messages(payload=compact(data))
        body = {
            "model": settings.model,
            "messages": [
                {"role": "user" if m.type == "human" else "system", "content": m.content}
                for m in messages
            ],
            "response_format": FORMAT,
            "max_completion_tokens": OUTPUT_LIMIT,
            "store": False,
        }
        bound = len(compact(body).encode()) + 256
        if bound <= INPUT_LIMIT:
            return Prompt(body, items, bound, truncated)
        truncated = True
        if history:
            history.pop(0)
        elif len(items) > 1:
            items.pop()
        elif items[0].name:
            # Keep the last eligible offer and the complete user instruction even when a
            # particularly long dish name would have exhausted the reserved prompt budget.
            items[0] = items[0].model_copy(update={"name": None})
        else:
            break
    raise ValueError("Prompt exceeds reserved input budget")


@dataclass(frozen=True)
class Reply:
    content: str
    usage: Usage


class MockProvider:
    """A test-only barrier makes concurrent claims observable across Java instances."""

    def __init__(self, settings: Settings):
        self.delay = settings.ai_mock_delay_ms / 1000
        self.latch = asyncio.Event()
        if not settings.ai_mock_barrier:
            self.latch.set()
        self.started = self.active = self.peak = 0

    def stats(self) -> dict[str, int]:
        return {
            "started": self.started,
            "active": self.active,
            "peak": self.peak,
            "waiting": 0 if self.latch.is_set() else self.active,
        }

    def reset(self) -> None:
        self.started = self.peak = 0
        self.latch.clear()

    async def infer(self, prompt: Prompt, turn: Turn) -> Reply:
        self.started += 1
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await self.latch.wait()
            await asyncio.sleep(self.delay)
            cheapest = min(range(len(prompt.items)), key=lambda i: prompt.items[i].cents)
            if turn.task == "overview":
                pick = Choice(index=0, reason="overview")
            else:
                query = turn.message.casefold()
                index = next(
                    (
                        i
                        for i, item in enumerate(prompt.items)
                        if item.name and item.name.casefold() in query
                    ),
                    cheapest,
                )
                pick = Choice(index=index, reason="value" if index == cheapest else "preference")
            content = pick.model_dump_json()
            return Reply(content, Usage(inputTokens=prompt.input_bound, outputTokens=len(content)))
        finally:
            self.active -= 1


class ProviderRejected(Exception):
    def __init__(self, usage: Usage | None):
        super().__init__("Provider rejected the request")
        self.usage = usage


def read_usage(body: dict[str, Any]) -> Usage:
    return Usage(
        inputTokens=body["usage"]["prompt_tokens"],
        outputTokens=body["usage"]["completion_tokens"],
    )


def rejection_usage(response: httpx.Response) -> Usage | None:
    # No inference on explicit validation, credential or rate-limit rejection.
    # A broken response or a server-side failure is not proof of zero usage.
    try:
        body = response.json()
        if isinstance(body, dict):
            if "usage" in body:
                return read_usage(body)
            if (
                response.status_code in (400, 401, 403, 404, 429)
                and isinstance(body.get("error"), dict)
                and body["error"]
            ):
                return Usage(inputTokens=0, outputTokens=0)
    except (TypeError, ValueError, KeyError):
        pass
    return None


class OpenAIProvider:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        assert settings.openai_api_key is not None
        self.key = settings.openai_api_key.get_secret_value()
        self.client = client

    async def infer(self, prompt: Prompt, turn: Turn) -> Reply:
        # A complete structured answer is small. Never forward unvalidated partial JSON.
        response = await self.client.post(
            MODEL_ENDPOINT,
            headers={"Authorization": f"Bearer {self.key}"},
            json=prompt.body,
        )
        if not response.is_success:
            raise ProviderRejected(rejection_usage(response))
        body = response.json()
        usage = read_usage(body)
        # Preserve the receipt even when the response structure is malformed.
        choices = body.get("choices")
        if (
            body.get("model") == prompt.body["model"]
            and isinstance(choices, list)
            and len(choices) == 1
            and isinstance(choices[0], dict)
            and choices[0].get("finish_reason") == "stop"
        ):
            message = choices[0].get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return Reply(message["content"], usage)
        return Reply("", usage)


def validate_reply(prompt: Prompt, turn: Turn, reply: Reply) -> dict[str, Any]:
    choice = Choice.model_validate_json(reply.content)
    if not 0 <= choice.index < len(prompt.items):
        raise ValueError("Unknown candidate")
    item = prompt.items[choice.index]
    if (turn.task == "overview") != (choice.reason == "overview"):
        raise ValueError("Unexpected task")
    if choice.reason == "value" and item.cents != min(i.cents for i in prompt.items):
        raise ValueError("Unsubstantiated claim")
    reasons = {
        "value": "这道菜在本轮比较的候选中价格最低。",
        "preference": "结合你这次提出的偏好，可以先看看这道菜。",
        "overview": "可以从这道菜开始了解本店当前收录的菜单。",
    }
    return {
        "id": item.id,
        "quantity": 1,
        "reason": reasons[choice.reason],
        "usage": reply.usage.model_dump(),
        "truncated": prompt.truncated,
    }

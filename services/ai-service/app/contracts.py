"""Private Java ↔ AI boundary. Reject unknown data before creating any provider request."""

import json
from typing import Annotated, Literal, Self

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INPUT_LIMIT = 6000
OUTPUT_LIMIT = 1000
PROVIDER_DEADLINE = 60
Provider = Literal["mock", "openai"]
DEFAULT_OPENAI_MODEL = "gpt-4.1-mini-2025-04-14"
# Only named, pinned snapshots. Moving aliases cannot be reconciled with response.model.
ModelSnapshot = Annotated[
    str, Field(max_length=96, pattern=r"^gpt-[a-z0-9][a-z0-9.-]*-[0-9]{4}-[0-9]{2}-[0-9]{2}$")
]
Message = Annotated[str, Field(min_length=1, max_length=2000)]
Cents = Annotated[int, Field(gt=0, le=2_147_483_647)]
RequestId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)
    app_env: str = "prod"
    java_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8080")
    java_to_ai_token: SecretStr
    ai_to_java_token: SecretStr
    ai_provider: Provider = "mock"
    ai_allow_external: bool = False
    openai_api_key: SecretStr | None = None
    openai_model: ModelSnapshot = DEFAULT_OPENAI_MODEL
    openai_model_allowlist: tuple[ModelSnapshot, ...] = Field(
        default=(DEFAULT_OPENAI_MODEL,), min_length=1, max_length=16
    )
    ai_mock_delay_ms: int = Field(default=0, ge=0, le=55_000)
    ai_mock_barrier: bool = False
    ai_max_active_per_provider: int = Field(default=5, ge=1, le=32)

    @property
    def model(self) -> str:
        return "deterministic-v1" if self.ai_provider == "mock" else self.openai_model

    @model_validator(mode="after")
    def credentials(self) -> Self:
        base = self.java_base_url
        if base.path != "/" or base.query or base.fragment or base.username or base.password:
            raise ValueError("JAVA_BASE_URL must be the Java service origin")
        for token in (self.java_to_ai_token, self.ai_to_java_token):
            raw = token.get_secret_value()
            if self.app_env not in ("local", "ci") and raw.startswith(("local-", "CHANGE_ME")):
                raise ValueError("Use production service credentials")
            if len(raw) < 32 or not raw.isascii() or not raw.isprintable() or " " in raw:
                raise ValueError("Use a random ASCII service credential of at least 32 characters")
        if self.java_to_ai_token == self.ai_to_java_token:
            raise ValueError("Directional service credentials must differ")
        if self.openai_model not in self.openai_model_allowlist:
            raise ValueError("OPENAI_MODEL must match an approved OPENAI_MODEL_ALLOWLIST snapshot")
        if self.openai_api_key is not None:
            key = self.openai_api_key.get_secret_value()
            if not key or not key.isascii() or not key.isprintable() or " " in key:
                raise ValueError("OPENAI_API_KEY must be a non-empty credential without spaces")
        if self.ai_provider == "openai" and not (self.ai_allow_external and self.openai_api_key):
            raise ValueError("External inference requires explicit opt-in and provider credentials")
        if (self.ai_mock_barrier or self.ai_mock_delay_ms) and (
            self.ai_provider != "mock" or self.app_env not in ("local", "ci")
        ):
            raise ValueError("Mock controls are restricted to isolated local / CI tests")
        return self


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Candidate(WireModel):
    id: Annotated[str, Field(min_length=1, max_length=255)]
    cents: Cents
    name: Annotated[str, Field(max_length=512)] | None = None
    externalAllowed: bool = False


class Turn(WireModel):
    requestId: RequestId
    provider: Provider
    message: Message
    budgetCents: Cents
    candidates: Annotated[list[Candidate], Field(min_length=1, max_length=30)]
    history: Annotated[list[Message], Field(max_length=12)] | None = None
    task: Literal["recommendation", "overview"] = "recommendation"

    @model_validator(mode="after")
    def validate_snapshot(self) -> Self:
        # The user payload is JSON embedded in the provider request's JSON string.
        # Exclude both pairs of enclosing quotes, which are part of the framing allowance.
        inner = json.dumps(self.message, ensure_ascii=False)[1:-1]
        if len(json.dumps(inner, ensure_ascii=False)[1:-1].encode()) > 4000:
            raise ValueError("Message exceeds its encoded byte budget")
        if len({item.id for item in self.candidates}) != len(self.candidates):
            raise ValueError("A candidate must identify exactly one offer")
        if any(item.cents > self.budgetCents for item in self.candidates):
            raise ValueError("Snapshot contains an out-of-budget candidate")
        return self


class Usage(WireModel):
    # Reservations cap requests, never discard actual receipts above the estimate.
    inputTokens: Annotated[int, Field(ge=0, le=2_147_483_647)]
    outputTokens: Annotated[int, Field(ge=0, le=2_147_483_647)]


class Choice(WireModel):
    # The provider cannot set IDs, links, prices, claims about ingredients or user-visible copy.
    index: int
    reason: Literal["preference", "value", "overview"]

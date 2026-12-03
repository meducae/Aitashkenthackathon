"""Analyst configuration, read from the environment and `server/.env` (the file xray.settings also reads).

The key and the model ids use the names fixed by docs/directives/03: ANTHROPIC_API_KEY, ANTHROPIC_STANDARD_MODEL,
ANTHROPIC_DEEP_MODEL, ANTHROPIC_FAST_MODEL. Every other knob is XRAY_ANALYST_<FIELD>. The key is a SecretStr, is never
logged and never leaves the server. Defaults follow the recommendations verified in provider.py; an empty variable
means "use the default" (server/.env.example ships empty values)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from xray.settings import REPO_ROOT

Effort = Literal["low", "medium", "high", "xhigh", "max"]
Mode = Literal["standard", "deep"]
CacheTtl = Literal["5m", "1h"]

MODEL_ENV = {
    "standard": "ANTHROPIC_STANDARD_MODEL",
    "deep": "ANTHROPIC_DEEP_MODEL",
    "fast": "ANTHROPIC_FAST_MODEL",
}
DEFAULT_MODELS = {"standard": "claude-sonnet-5-5", "deep": "claude-opus-5-5", "fast": "claude-haiku-5-5"}


@dataclass(frozen=True)
class ModeLimits:
    """Per-run limits of one analysis mode. Thinking tokens count toward `max_tokens` (per model request)."""

    mode: Mode
    model: str
    effort: Effort
    max_tokens: int
    max_tool_calls: int
    max_rounds: int
    timeout_s: float
    max_run_tokens: int


class AnalystConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="XRAY_ANALYST_",
        env_file=(str(REPO_ROOT / "server" / ".env"),),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    standard_model: str = Field(default=DEFAULT_MODELS["standard"], validation_alias=MODEL_ENV["standard"])
    deep_model: str = Field(default=DEFAULT_MODELS["deep"], validation_alias=MODEL_ENV["deep"])
    fast_model: str = Field(default=DEFAULT_MODELS["fast"], validation_alias=MODEL_ENV["fast"])

    # Sonnet 5.5 recommends `medium` for well-specified multistep tool use; deep analysis runs Opus 5.5 one level
    # above its `medium` default. Each mode keeps one level so the prompt cache is not invalidated mid-run.
    standard_effort: Effort = "medium"
    deep_effort: Effort = "high"
    standard_max_tokens: int = Field(default=16_000, ge=1_024, le=128_000)
    deep_max_tokens: int = Field(default=32_000, ge=1_024, le=128_000)
    standard_max_tool_calls: int = Field(default=8, ge=1, le=50)
    deep_max_tool_calls: int = Field(default=25, ge=1, le=100)
    standard_max_rounds: int = Field(default=12, ge=1, le=100)
    deep_max_rounds: int = Field(default=40, ge=1, le=200)
    standard_timeout_s: float = Field(default=90.0, gt=0, le=900)
    deep_timeout_s: float = Field(default=360.0, gt=0, le=1800)
    standard_max_run_tokens: int = Field(default=400_000, ge=1_000)
    deep_max_run_tokens: int = Field(default=2_000_000, ge=1_000)
    daily_token_budget: int = Field(default=3_000_000, ge=0)
    # Concurrent runs: at most this many per user, and one per session (409 otherwise).
    max_active_runs_per_user: int = Field(default=2, ge=1, le=10)

    request_timeout_s: float = Field(default=120.0, gt=0, le=600)  # per HTTP request; streams ping while busy
    max_provider_retries: int = Field(default=3, ge=0, le=10)
    retry_base_s: float = Field(default=1.0, ge=0, le=30)
    retry_max_s: float = Field(default=20.0, ge=0, le=120)
    max_retry_after_s: float = Field(default=60.0, ge=0, le=600)
    models_cache_s: float = Field(default=600.0, ge=0)
    cache_ttl: CacheTtl = "5m"
    strict_tools: bool = True
    max_parallel_tools: int = Field(default=4, ge=1, le=8)  # analytical calls of one turn run concurrently
    result_cache: bool = True  # reuse snapshot-pure tool results across runs on the same snapshot (cache.py)
    cancel_poll_s: float = Field(default=1.0, gt=0, le=30)  # how often a run reads its own cancel status
    # JSON object {model_id: {input, output, cache_write_5m, cache_write_1h, cache_read[, long_prompt, ...]}}
    # overriding or extending provider.PRICING (USD per million tokens).
    pricing_json: str | None = None
    # Development and tests only: replay recorded responses from this directory instead of calling Anthropic
    # (modules/analyst/replay.py). Refused in production.
    replay_dir: str | None = None

    @field_validator("api_key", mode="before")
    @classmethod
    def _empty_key_is_missing(cls, value: Any) -> Any:
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("standard_model", "deep_model", "fast_model", mode="before")
    @classmethod
    def _empty_model_is_default(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_MODELS[str(info.field_name).removesuffix("_model")]
        return value.strip() if isinstance(value, str) else value

    @field_validator("pricing_json", mode="after")
    @classmethod
    def _pricing_is_json_object(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise ValueError("XRAY_ANALYST_PRICING_JSON must be a JSON object keyed by model id")
        return value

    @model_validator(mode="after")
    def _no_replay_in_production(self) -> AnalystConfig:
        # Fails closed when the configuration is built: the production startup checks build it, so a replay
        # directory there stops the server instead of answering with recorded responses.
        if self.replay_dir:
            from xray.settings import get_settings

            if get_settings().env == "prod":
                raise ValueError("XRAY_ANALYST_REPLAY_DIR is not allowed in production (XRAY_ENV=prod)")
        return self

    @property
    def replaying(self) -> bool:
        return bool(self.replay_dir)

    @property
    def configured(self) -> bool:
        return self.api_key is not None or self.replaying

    def missing(self) -> list[str]:
        return [] if self.api_key is not None else ["ANTHROPIC_API_KEY"]

    def models(self) -> dict[str, str]:
        return {"standard": self.standard_model, "deep": self.deep_model, "fast": self.fast_model}

    def limits(self, mode: Mode) -> ModeLimits:
        if mode == "deep":
            return ModeLimits(
                mode="deep",
                model=self.deep_model,
                effort=self.deep_effort,
                max_tokens=self.deep_max_tokens,
                max_tool_calls=self.deep_max_tool_calls,
                max_rounds=self.deep_max_rounds,
                timeout_s=self.deep_timeout_s,
                max_run_tokens=self.deep_max_run_tokens,
            )
        return ModeLimits(
            mode="standard",
            model=self.standard_model,
            effort=self.standard_effort,
            max_tokens=self.standard_max_tokens,
            max_tool_calls=self.standard_max_tool_calls,
            max_rounds=self.standard_max_rounds,
            timeout_s=self.standard_timeout_s,
            max_run_tokens=self.standard_max_run_tokens,
        )


@lru_cache(maxsize=1)
def get_analyst_config() -> AnalystConfig:
    return AnalystConfig()


def check_production_config() -> None:
    """For the production startup checks (app.create_app): the analyst configuration must build there, so a replay
    directory stops the server at startup instead of failing each analyst request."""
    from pydantic import ValidationError

    try:
        get_analyst_config()
    except ValidationError as exc:
        raise RuntimeError("; ".join(str(e["msg"]) for e in exc.errors())) from None

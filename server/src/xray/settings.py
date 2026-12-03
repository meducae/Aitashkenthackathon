"""Runtime configuration. Every value comes from the environment (prefix XRAY_) or server/.env; nothing secret has a
default. `get_settings()` is cached; tests build their own Settings objects instead of mutating the cached one."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="XRAY_",
        env_file=(str(REPO_ROOT / "server" / ".env"),),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://xray:xray@127.0.0.1:54330/xray"
    db_pool_size: int = 10
    db_statement_timeout_ms: int = 30_000

    # Writable runtime area: content-addressed object store, analytical snapshots, generated reports.
    var_dir: Path = REPO_ROOT / "var"
    # Read-only source locations. The organizer registry is never copied into git (see data/reference/SOURCES.md).
    registry_dir: Path | None = None
    reference_dir: Path = REPO_ROOT / "data" / "reference"

    # Sessions and browser security.
    session_ttl_hours: int = 12
    session_idle_minutes: int = 120
    cookie_secure: bool = True
    cookie_name: str = "xray_session"
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    # Decision 51: one-click sign-in as the fictional judge personas (GET /auth/judges, POST /auth/judge-sign-in).
    # Off by default: both answer 404. Turning it on in the judging deployment is a deployment change the user confirms.
    judge_signin: bool = False
    # Keyed hashing for pseudonymous identifiers (fiscal claimants, merchant TINs). Required outside dev/test.
    pseudonym_key: SecretStr | None = None

    max_upload_mb: int = 200
    allow_network_sources: bool = False

    # AI analyst. The platform works without it; with no key the AI endpoints report "not configured".
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    ai_model: str = "claude-sonnet-5-5"
    ai_timeout_s: float = 60.0
    ai_max_tool_rounds: int = 6

    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"
    otel_endpoint: str | None = None

    @field_validator("var_dir", "reference_dir", mode="after")
    @classmethod
    def _absolute(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("registry_dir", mode="after")
    @classmethod
    def _absolute_optional(cls, value: Path | None) -> Path | None:
        return value.expanduser().resolve() if value is not None else None

    @property
    def objects_dir(self) -> Path:
        return self.var_dir / "objects"

    @property
    def snapshots_dir(self) -> Path:
        return self.var_dir / "analytics"

    @property
    def reports_dir(self) -> Path:
        return self.var_dir / "reports"

    def require_pseudonym_key(self) -> bytes:
        if self.pseudonym_key is not None:
            return self.pseudonym_key.get_secret_value().encode()
        if self.env in ("dev", "test"):
            # A fixed development key keeps local runs reproducible. Production refuses to start without a real one.
            return b"xray-development-pseudonym-key-not-for-production"
        raise RuntimeError("XRAY_PSEUDONYM_KEY must be set in production")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

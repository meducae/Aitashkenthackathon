"""Structured logging. One JSON object per line with the request and job identifiers from context variables, so a
log line can always be traced to the request or job that produced it. Secrets never reach the formatter: callers log
identifiers, not payloads, and `redact()` masks known sensitive keys in structured extras."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
job_id_var: ContextVar[str | None] = ContextVar("job_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "new_password",
        "current_password",
        "token",
        "csrf_token",
        "authorization",
        "cookie",
        "api_key",
        "secret",
        "claimant",
        "phone",
        "passport",
        "pinfl",
    }
)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("[redacted]" if k.lower() in SENSITIVE_KEYS else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, var in (("request_id", request_id_var), ("job_id", job_id_var), ("user_id", user_id_var)):
            value = var.get()
            if value:
                payload[key] = value
        extra = getattr(record, "extra_fields", None)
        if extra:
            payload.update(redact(extra))
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        rid = request_id_var.get()
        jid = job_id_var.get()
        tags = " ".join(t for t in (f"req={rid}" if rid else "", f"job={jid}" if jid else "") if t)
        extra = getattr(record, "extra_fields", None)
        tail = f" {json.dumps(redact(extra), ensure_ascii=False, default=str)}" if extra else ""
        return f"{base} {tags}{tail}".rstrip()


def configure_logging(level: str = "INFO", fmt: str = "json") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        JsonFormatter() if fmt == "json" else TextFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    for noisy in ("uvicorn.access", "httpx", "httpcore", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def log_event(logger: logging.Logger, level: int, msg: str, **fields: Any) -> None:
    """Log with structured fields: log_event(log, logging.INFO, "ingest.done", rows=10)."""
    logger.log(level, msg, extra={"extra_fields": fields})

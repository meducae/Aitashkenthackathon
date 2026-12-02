"""Canonical JSON and hashes: equal inputs give byte-equal documents, so result hashes are reproducible."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

FLOAT_DIGITS = 10


def normalize(value: Any) -> Any:
    """JSON-ready value with floats rounded to FLOAT_DIGITS significant decimals (platform noise never changes a
    hash), dates as ISO strings and mappings with sorted keys."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return round(value, FLOAT_DIGITS) + 0.0
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return normalize(value.value)
    if isinstance(value, dict):
        return {str(k): normalize(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, list | tuple):
        return [normalize(v) for v in value]
    if isinstance(value, set | frozenset):
        return sorted(normalize(v) for v in value)
    if hasattr(value, "model_dump"):
        return normalize(value.model_dump(mode="json"))
    raise TypeError(f"not canonical: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    return json.dumps(normalize(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_of(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def short_id(prefix: str, *parts: Any, length: int = 20) -> str:
    """Deterministic id from its parts (evidence ids inside a run, request keys)."""
    return f"{prefix}_{sha256_of(list(parts))[:length]}"

"""Canonical JSON and hashes: equal inputs give byte-equal documents, so result hashes are reproducible.

Rule: a float enters at 12 significant digits (13326300.0 and 13326300.000000002 are one value at any scale), a
magnitude below 1e-12 as zero, a non-finite value as null; Decimals as their exact string. Equal hashes are
guaranteed for equal inputs on the same code version (runs store it): another platform's floating-point results may
differ beyond the 12th digit, which the rounding absorbs in practice but cannot promise."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID, uuid5

SIGNIFICANT_DIGITS = 12
ZERO_BELOW = 1e-12


def normalize(value: Any) -> Any:
    """JSON-ready value: floats at SIGNIFICANT_DIGITS significant digits, dates as ISO strings, mappings with sorted
    keys."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if abs(value) < ZERO_BELOW:
            return 0.0
        return float(f"{value:.{SIGNIFICANT_DIGITS}g}") + 0.0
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


REQUEST_NAMESPACE = UUID("7d0c9f43-5a54-4c1e-9a8e-0b1f2c3d4e5f")  # hyp.evidence_requests ids


def request_uuid(request_key: str) -> str:
    """The evidence request's id: one per request key (event + template), equal in every run of the event, so the id
    an evaluation names and hashes is the stored hyp.evidence_requests id."""
    return str(uuid5(REQUEST_NAMESPACE, request_key))


def short_id(prefix: str, *parts: Any, length: int = 20) -> str:
    """Deterministic id from its parts (evidence ids inside a run, request keys)."""
    return f"{prefix}_{sha256_of(list(parts))[:length]}"

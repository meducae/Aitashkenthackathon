"""Identifiers. UUIDv7 (time-ordered) for rows, so primary-key indexes stay append-friendly and ids sort by creation."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid


def uuid7() -> uuid.UUID:
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76  # version
    value |= ((rand >> 62) & 0xFFF) << 64  # rand_a, 12 bits
    value |= 0b10 << 62  # variant
    value |= rand & ((1 << 62) - 1)  # rand_b
    return uuid.UUID(int=value)


def short_id(prefix: str) -> str:
    """Readable sortable id such as snp_20261202T101500_3f9a2c."""
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    return f"{prefix}_{stamp}_{os.urandom(3).hex()}"


def stable_key(*parts: object) -> str:
    """Deterministic fingerprint of an ordered tuple of values (used for signal keys and record identity)."""
    joined = "\x1f".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:32]


def pseudonym(key: bytes, namespace: str, value: str) -> str:
    """Keyed, non-reversible pseudonym for personal or sensitive identifiers (HMAC-SHA256, namespaced)."""
    digest = hmac.new(key, f"{namespace}:{value}".encode(), hashlib.sha256).hexdigest()
    return f"{namespace[:3]}_{digest[:24]}"

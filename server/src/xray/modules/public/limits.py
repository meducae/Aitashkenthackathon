"""Per-client-IP rate limit and the per-snapshot result cache of the public endpoints.

Both are in-process: each API process limits and caches on its own. The limit is a fixed window per IP; the table of
clients is bounded (least recently seen dropped first), so a flood of distinct addresses cannot grow memory without
limit. Cached results are keyed by the snapshot id (plus, for the simulation teaser, the run id), so a newly promoted
snapshot is computed afresh; a TTL bounds how long registry rows read from PostgreSQL can stay unchanged."""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import TypeVar

T = TypeVar("T")


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, max_clients: int = 10_000) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_clients = max_clients
        self._lock = threading.Lock()
        self._clients: OrderedDict[str, tuple[float, int]] = OrderedDict()  # ip -> (window start, hits)

    def hit(self, client: str, now: float | None = None) -> int | None:
        """Count one request. Returns None when allowed, otherwise the seconds until the window resets."""
        now = time.monotonic() if now is None else now
        with self._lock:
            start, hits = self._clients.pop(client, (now, 0))
            if now - start >= self.window:
                start, hits = now, 0
            hits += 1
            self._clients[client] = (start, hits)
            while len(self._clients) > self.max_clients:
                self._clients.popitem(last=False)
            if hits > self.limit:
                return max(1, math.ceil(self.window - (now - start)))
            return None

    def reset(self) -> None:
        with self._lock:
            self._clients.clear()


class SnapshotCache:
    def __init__(self, max_entries: int = 32, ttl_seconds: float = 600.0) -> None:
        self.max_entries = max_entries
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._entries: OrderedDict[Hashable, tuple[float, object]] = OrderedDict()
        self.computed = 0  # how many times a value was computed (tests read it)

    def get_or_compute(self, key: Hashable, compute: Callable[[], T]) -> T:
        now = time.monotonic()
        with self._lock:
            hit = self._entries.get(key)
            if hit is not None and now - hit[0] < self.ttl:
                self._entries.move_to_end(key)
                return hit[1]  # type: ignore[return-value]
        value = compute()  # outside the lock: a slow computation never blocks other keys
        with self._lock:
            self._entries[key] = (time.monotonic(), value)
            self._entries.move_to_end(key)
            self.computed += 1
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self.computed = 0

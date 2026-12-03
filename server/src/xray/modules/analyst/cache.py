"""Per-snapshot caches for the analyst (directive 09 §14: query caching, tool selection latency).

A published snapshot file never changes, so anything computed from it alone is valid for as long as the file is the
same file. Every key carries the snapshot's version: its id, path, size and modification time. A rebuilt or replaced
file is a new version and never meets an old entry.

Two caches, both in-process and bounded:

* availability: an availability check that reads only the snapshot (does it have observations, deals,
  districts...) runs once per snapshot version instead of once per run, so the registry is built without querying
  the snapshot before the first model request;
* results: the outputs of tools whose results depend only on their validated arguments and the snapshot (no
  Postgres, no user, no clock beyond computed_at). A hit is stored again under the asking run with new result ids,
  so citations stay per run; only the computation is reused. computed_at stays the time it was computed.

Cached results are shared between runs and never mutated: storing reads them (results.store_results)."""

from __future__ import annotations

import functools
import json
import os
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from xray.contracts.results import AnalyticResult


@dataclass(frozen=True)
class SnapshotVersion:
    snapshot_id: str
    path: str
    size: int
    mtime_ns: int


def snapshot_version(snapshot_id: str | None, path: str | None) -> SnapshotVersion | None:
    """The version of a snapshot file, or None when there is no file to key on (nothing is cached then)."""
    if not snapshot_id or not path:
        return None
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return SnapshotVersion(snapshot_id, os.path.realpath(path), stat.st_size, stat.st_mtime_ns)


def _weight(outputs: Sequence[AnalyticResult]) -> int:
    """Rows held, at least one per result."""
    return sum(max(1, sum(len(t.rows) for t in r.tables)) for r in outputs)


class ResultCache:
    """LRU over (tool, snapshot version, canonical arguments), bounded by entries and by rows held."""

    def __init__(self, max_entries: int = 256, max_rows: int = 400_000, max_entry_rows: int = 50_000) -> None:
        self.max_entries = max_entries
        self.max_rows = max_rows
        self.max_entry_rows = max_entry_rows
        self._entries: OrderedDict[tuple[str, SnapshotVersion, str], tuple[list[AnalyticResult], int]] = (
            OrderedDict()
        )
        self._rows = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(tool: str, version: SnapshotVersion, args: dict[str, Any]) -> tuple[str, SnapshotVersion, str]:
        return tool, version, json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)

    def get(self, key: tuple[str, SnapshotVersion, str]) -> list[AnalyticResult] | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self.misses += 1
                return None
            self._entries.move_to_end(key)
            self.hits += 1
            return list(entry[0])

    def put(self, key: tuple[str, SnapshotVersion, str], outputs: Sequence[AnalyticResult]) -> bool:
        weight = _weight(outputs)
        if weight > self.max_entry_rows or self.max_entries <= 0:
            return False
        with self._lock:
            old = self._entries.pop(key, None)
            if old is not None:
                self._rows -= old[1]
            self._entries[key] = (list(outputs), weight)
            self._rows += weight
            while self._entries and (len(self._entries) > self.max_entries or self._rows > self.max_rows):
                _, (_, dropped) = self._entries.popitem(last=False)
                self._rows -= dropped
        return True

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._rows = 0
            self.hits = self.misses = 0

    def __len__(self) -> int:
        return len(self._entries)


RESULTS = ResultCache()

_AVAILABILITY: OrderedDict[tuple[str, SnapshotVersion], bool] = OrderedDict()
_AVAILABILITY_MAX = 512
_availability_lock = threading.Lock()


def per_snapshot(
    version_of: Callable[[Any], SnapshotVersion | None],
) -> Callable[[Callable[[Any], bool]], Any]:
    """Cache an availability check that reads only the snapshot: one answer per check and snapshot version.

    `version_of(ctx)` gives the run's snapshot version; without one the check runs every time. Only a True answer is
    kept: the checks map any error to False (a missing table, but also a query interrupted by a cancelled run), and a
    False kept for the snapshot's lifetime would hide a tool that has data. A False answer is asked again next run."""

    def decorate(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
        name = f"{check.__module__}.{check.__qualname__}"

        @functools.wraps(check)
        def cached(ctx: Any) -> bool:
            version = version_of(ctx)
            if version is None:
                return check(ctx)
            key = (name, version)
            with _availability_lock:
                if key in _AVAILABILITY:
                    _AVAILABILITY.move_to_end(key)
                    return _AVAILABILITY[key]
            answer = bool(check(ctx))
            if answer:
                with _availability_lock:
                    _AVAILABILITY[key] = True
                    while len(_AVAILABILITY) > _AVAILABILITY_MAX:
                        _AVAILABILITY.popitem(last=False)
            return answer

        return cached

    return decorate


def clear_availability() -> None:
    with _availability_lock:
        _AVAILABILITY.clear()

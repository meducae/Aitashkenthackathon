"""The market-watch endpoint's cache (cached_market_watch): the snapshot part is computed once per process and key,
concurrent identical requests wait for one computation, live providers run on every request, and the bytes equal
market_watch()'s."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import duckdb
import pytest

from xray.contracts.observations import MarketWatchCount, MarketWatchRequest, MarketWatchRow
from xray.modules.intl.testing import SNAPSHOT_ID, build_world
from xray.modules.observations import market_watch as mw

NOW = datetime(2026, 12, 4, 1, 0, tzinfo=UTC)
World = tuple[duckdb.DuckDBPyConnection, str]


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[World]:
    path = tmp_path_factory.mktemp("market_watch_cache") / "world.duckdb"
    build_world(path)
    con = duckdb.connect(str(path), read_only=True)
    yield con, str(path)
    con.close()


class Live:
    """A provider over state outside the snapshot: the episodes of the first row it is given; with `counting`, each
    call returns a higher count, as a new run would."""

    def __init__(self) -> None:
        self.calls = 0
        self.counting = False

    def __call__(self, con: Any, req: Any, rows: list[MarketWatchRow]) -> mw.ProviderResult:
        self.calls += 1
        n = self.calls if self.counting else 3
        cell = MarketWatchCount(count=n, event_keys=[f"episode:e{n}"])
        return mw.ProviderResult(cells={rows[0].row_id: {"episodes": cell}}, note=f"run {n}")


def stored(con: Any, req: Any, rows: list[MarketWatchRow]) -> mw.ProviderResult:
    """A provider over the snapshot only: the signals of the last row."""
    return mw.ProviderResult(
        cells={rows[-1].row_id: {"signals": MarketWatchCount(count=7, event_keys=["signal:s7"])}}
    )


@pytest.fixture
def setup(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    live = Live()
    monkeypatch.setattr(mw, "_test_live", live, raising=False)
    monkeypatch.setattr(mw, "_test_stored", stored, raising=False)
    monkeypatch.setattr(
        mw,
        "PROVIDERS",
        (  # the live provider first: its status must keep its place although it runs last on a cache hit
            mw.Provider("t.live", "test", f"{mw.__name__}:_test_live", ("episodes",), live=True),
            mw.Provider("t.stored", "test", f"{mw.__name__}:_test_stored", ("signals",)),
        ),
    )
    monkeypatch.setattr(mw, "utcnow", lambda: NOW)
    computed: list[MarketWatchRequest] = []
    real = mw._market_watch

    def spy(
        con: duckdb.DuckDBPyConnection,
        snapshot_id: str,
        req: MarketWatchRequest,
        registry: tuple[mw.Provider, ...],
    ) -> tuple[mw.MarketWatchOut, list[str]]:
        computed.append(req)
        return real(con, snapshot_id, req, registry)

    monkeypatch.setattr(mw, "_market_watch", spy)
    mw._CACHE.clear()
    yield {"live": live, "computed": computed}
    mw._CACHE.clear()


def watch(world: World, snapshot_id: str = SNAPSHOT_ID, **params: Any) -> mw.MarketWatchOut:
    con, path = world
    return mw.cached_market_watch(con.cursor(), snapshot_id, MarketWatchRequest(**params), path=path)


def _episodes(out: mw.MarketWatchOut) -> list[int]:
    return [r.episodes.count for g in out.groups for r in g.rows if r.episodes is not None]


def test_a_second_identical_request_is_not_recomputed(world: World, setup: dict[str, Any]) -> None:
    first = watch(world, market="retail")
    assert first.groups and len(setup["computed"]) == 1
    second = watch(
        world, market="retail", include_demo=True
    )  # the default, stated: the same canonical request
    assert len(setup["computed"]) == 1
    assert second.model_dump_json() == first.model_dump_json()


def test_another_snapshot_or_parameter_is_recomputed(world: World, setup: dict[str, Any]) -> None:
    watch(world, market="retail")
    other = watch(world, "snp_other", market="retail")
    assert other.snapshot_id == "snp_other" and len(setup["computed"]) == 2
    watch(world, market="retail", range_bound="max")
    assert len(setup["computed"]) == 3
    watch(world, market="retail")
    assert len(setup["computed"]) == 3


def test_concurrent_identical_requests_compute_once(
    world: World, setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = mw._market_watch

    def slow(*args: Any) -> tuple[mw.MarketWatchOut, list[str]]:
        time.sleep(0.3)  # long enough that every thread arrives while the first computes
        return spy(*args)

    monkeypatch.setattr(mw, "_market_watch", slow)
    start = threading.Barrier(4)
    out: list[str] = []

    def call() -> None:
        start.wait()
        out.append(watch(world, market="retail").model_dump_json())

    threads = [threading.Thread(target=call) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(setup["computed"]) == 1
    assert len(out) == 4 and len(set(out)) == 1


def test_the_cached_response_is_byte_identical_to_market_watch(world: World, setup: dict[str, Any]) -> None:
    con, _ = world
    cold = watch(world, market="retail")
    reference = mw.market_watch(con.cursor(), SNAPSHOT_ID, MarketWatchRequest(market="retail"))
    warm = watch(world, market="retail")
    assert len(setup["computed"]) == 2  # the cache's one computation and market_watch()'s own
    # not vacuous: both providers filled a cell, and the live one's status is listed first
    assert [(p.provider_id, p.status, p.cells_filled) for p in reference.providers] == [
        ("t.live", "ok", 1),
        ("t.stored", "ok", 1),
    ]
    assert _episodes(reference) == [3]
    assert cold.model_dump_json() == reference.model_dump_json() == warm.model_dump_json()


def test_live_providers_run_on_every_request(world: World, setup: dict[str, Any]) -> None:
    setup["live"].counting = True
    first = watch(world, market="retail")
    second = watch(world, market="retail")
    assert len(setup["computed"]) == 1 and setup["live"].calls == 2
    assert (_episodes(first), _episodes(second)) == ([1], [2])
    assert [p.note for p in second.providers] == ["run 2", None]


def test_callers_never_share_a_response(world: World, setup: dict[str, Any]) -> None:
    first = watch(world, market="retail")
    first.groups[0].rows[0].product_label = "changed"
    first.notes.append("changed")
    second = watch(world, market="retail")
    assert second.groups[0].rows[0].product_label != "changed" and "changed" not in second.notes


def test_a_registry_with_rows_of_its_own_is_not_cached(
    world: World, setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = mw.Provider("t.rows", "test", "xray.modules.no_such_module:rows", adds_rows=True)
    monkeypatch.setattr(mw, "PROVIDERS", (*mw.PROVIDERS, rows))
    watch(world, market="retail")
    watch(world, market="retail")
    assert len(setup["computed"]) == 2 and len(mw._CACHE) == 0


def test_the_cache_keeps_the_most_recent_entries(
    world: World, setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mw._CACHE, "maxsize", 2)
    watch(world, market="retail")
    watch(world, market="retail", range_bound="max")
    watch(world, market="retail", include_demo=False)
    assert len(mw._CACHE) == 2 and len(setup["computed"]) == 3
    watch(world, market="retail", range_bound="max")  # kept
    watch(world, market="retail")  # the oldest, evicted
    assert len(setup["computed"]) == 4

"""Per-series staleness (surveillance/freshness.py): the newest observation older than 2 x the source's expected
cadence + 7 days at the snapshot build date. Matrix rows and episodes carry it; the web never computes it."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import duckdb
import pytest
from surveillance_helpers import NO_RATES

from xray.contracts.surveillance import MatrixRequest
from xray.modules.surveillance import data, service
from xray.modules.surveillance.freshness import Freshness, dataset_freshness, stale_after_days
from xray.modules.surveillance.store import _episode
from xray.warehouse.testing import TRUTH

BUILT = date(2025, 6, 30)
CUT_LAST = date(2025, 6, 13)  # E1 last seen 17 days before the build: beyond 2 x 1 + 7


def test_stale_limit_follows_the_source_cadence() -> None:
    assert stale_after_days("P1D") == 9 and stale_after_days("P7D") == 21 and stale_after_days("P1M") == 67
    assert stale_after_days("static") is None and stale_after_days(None) is None
    f = Freshness(BUILT, 9)
    assert not f.stale(date(2025, 6, 21)) and f.stale(date(2025, 6, 20))  # 9 days is still fresh, 10 is stale
    assert not f.stale(None) and not Freshness(None, 9).stale(date(2000, 1, 1))


def test_static_and_unknown_sources_are_never_stale(con) -> None:  # type: ignore[no-untyped-def]
    meta = data.require_dataset(con, TRUTH.daily_dataset)  # source "fixture": not in the catalogue
    assert dataset_freshness(con, meta).limit_days is None


@pytest.fixture(scope="module")
def daily_source_snapshot(tmp_path_factory: pytest.TempPathFactory, surveillance_snapshot: Path) -> Path:
    """Test copy: the daily dataset as if from uzex_monitoring (P1D), built on BUILT, with E1 last seen on CUT_LAST."""
    path = tmp_path_factory.mktemp("freshness") / "fresh.duckdb"
    shutil.copyfile(surveillance_snapshot, path)
    with duckdb.connect(str(path)) as c:
        c.execute(
            "UPDATE meta.datasets SET source_id = 'uzex_monitoring' WHERE dataset_id = ?",
            [TRUTH.daily_dataset],
        )
        c.execute("UPDATE meta.snapshot SET built_at = ?", ["2025-06-30 05:00:00+05"])
        c.execute(
            "DELETE FROM obs.price_observations WHERE dataset_id = ? AND entity_id = 'E1' AND obs_date > ?",
            [TRUTH.daily_dataset, CUT_LAST],
        )
    return path


@pytest.fixture()
def fresh_con(daily_source_snapshot: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    c = duckdb.connect(str(daily_source_snapshot), read_only=True)
    try:
        yield c
    finally:
        c.close()


def test_matrix_rows_carry_the_series_last_observation_and_staleness(fresh_con, rules) -> None:  # type: ignore[no-untyped-def]
    service.clear_cache()
    window = MatrixRequest(
        dataset_id=TRUTH.daily_dataset, date_from=date(2025, 3, 3), date_to=date(2025, 5, 30)
    )
    resp = service.matrix(fresh_con, "snp_fresh", window, rules, NO_RATES)
    rows = {r.entity_id: r for r in resp.rows}
    assert set(rows) == {"E1", "E2", "E3", "E4"}
    # the window ends on 30 May, but the date is the series' newest observation over its whole history
    assert rows["E4"].last_observation_date == date(2025, 6, 23) and rows["E4"].stale is False
    assert rows["E1"].last_observation_date == CUT_LAST and rows["E1"].stale is True


def test_episodes_carry_their_series_staleness(fresh_con, rules) -> None:  # type: ignore[no-untyped-def]
    meta = data.require_dataset(fresh_con, TRUTH.daily_dataset)
    comp = service.compute_dataset(fresh_con, meta, rules, NO_RATES)
    episodes = comp.episodes()
    assert episodes
    stale = [e for e in episodes if e.stale]
    assert stale and {e.entity_id for e in stale} == {"E1"}  # only E1's series stopped
    assert all(e.last_observation_date == CUT_LAST for e in stale)
    assert all(e.last_observation_date == date(2025, 6, 23) for e in episodes if not e.stale)


def test_stored_episodes_round_trip_the_flags() -> None:
    row = {
        "id": "x",
        "episode_key": "k",
        "dataset_id": "d",
        "data_class": "observed_public",
        "series_key": "s",
        "entity_id": "E4",
        "product_key": "p",
        "price_type": "range_min",
        "mode": "strict",
        "before_date": date(2025, 1, 6),
        "start_date": date(2025, 1, 7),
        "end_date": date(2025, 1, 9),
        "before_price": "100",
        "end_price": "110",
        "cumulative_pct": 10.0,
        "increases": 2,
        "observed_days": 3,
        "calendar_days": 3,
        "missing_trading_days": 0,
        "status": "closed",
        "rule_version": "1",
    }
    stored = _episode({**row, "evidence_refs": {"last_observation_date": "2025-06-13", "stale": True}})
    assert stored.last_observation_date == CUT_LAST and stored.stale is True
    old = _episode(
        {**row, "evidence_refs": {"observation_ids": ["o1"]}}
    )  # a run stored before the fields existed
    assert old.last_observation_date is None and old.stale is False

"""The shared fixture snapshot satisfies the contract and the aggregate definitions hold on it."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from xray.warehouse.contract import contract_tables
from xray.warehouse.testing import CEMENT, TRUTH, build_fixture_snapshot


@pytest.fixture(scope="module")
def snap(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("snap") / "fixture.duckdb"
    build_fixture_snapshot(path)
    return path


def test_every_contract_table_exists(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    existing = {
        f"{s}.{t}" for s, t in con.execute("SELECT schema_name, table_name FROM duckdb_tables()").fetchall()
    }
    assert set(contract_tables()) <= existing


def test_quarantined_deals_are_not_in_aggregates(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    eligible = con.execute("SELECT count(*) FROM norm.deals WHERE eligible").fetchone()[0]
    in_agg = con.execute("SELECT sum(deals) FROM ana.market_day").fetchone()[0]
    assert eligible == in_agg
    leaked = con.execute(
        "SELECT count(*) FROM ana.seller_week, unnest(deal_ids) t(d) WHERE d LIKE 'F-Q-%'"
    ).fetchone()[0]
    assert leaked == 0


def test_returns_capture_the_group_move(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    week = TRUTH.group_weeks[0]
    rows = dict(
        con.execute(
            "SELECT seller_inn, start_lr FROM ana.seller_week_returns WHERE product_key = ? AND week = ?"
            " AND consecutive",
            [CEMENT, week],
        ).fetchall()
    )
    for inn in TRUTH.group_sellers:
        assert rows[inn] == pytest.approx(0.058, abs=0.01)  # ln(1.06) with noise
    for inn in TRUTH.control_sellers:
        assert abs(rows[inn]) < 0.01


def test_concentration_bounds(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    lo, hi, cr4 = con.execute(
        "SELECT min(hhi_value), max(hhi_value), max(cr4_value) FROM ana.concentration_quarter"
    ).fetchone()
    assert 0 < lo <= hi <= 10000 and 0 < cr4 <= 1.0000001


def test_quarantined_deals_exist_and_are_not_eligible(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    rows = con.execute(
        "SELECT deal_id, reliability_state, eligible, is_realized FROM norm.deals WHERE deal_id LIKE 'F-Q-%' ORDER BY 1"
    ).fetchall()
    assert rows == [("F-Q-1", "quarantined", False, True), ("F-Q-2", "quarantined", False, True)]
    findings = {r[0] for r in con.execute("SELECT record_id FROM meta.quality_findings").fetchall()}
    assert findings == {"F-Q-1", "F-Q-2"}


def test_obs_layer_daily_ground_truth(snap: Path) -> None:
    from xray.warehouse.testing import TRUTH, trading_days

    con = duckdb.connect(str(snap), read_only=True)
    days = trading_days(120, TRUTH.daily_start, TRUTH.holiday_index)
    holiday = con.execute(
        "SELECT cal_date FROM obs.trading_calendar WHERE NOT is_trading_day AND dayofweek(cal_date)"
        " BETWEEN 1 AND 5"
    ).fetchall()
    assert len(holiday) == 1 and holiday[0][0] not in days
    e3 = con.execute(
        "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND entity_id = 'E3' AND"
        " price_type = 'range_min'",
        [TRUTH.daily_dataset],
    ).fetchone()[0]
    assert e3 == 120 - len(TRUTH.gap_days)
    types = {r[0] for r in con.execute("SELECT DISTINCT price_type FROM obs.price_observations").fetchall()}
    assert types == {"executed", "initial_offered", "range_min", "range_max"}
    classes = {r[0] for r in con.execute("SELECT DISTINCT data_class FROM obs.price_observations").fetchall()}
    assert classes == {"synthetic_evaluation"}
    labels = [
        r[0]
        for r in con.execute(
            "SELECT display_label FROM obs.entities WHERE dataset_id = 'fixture_registry'"
        ).fetchall()
    ]
    assert labels and all(label.startswith("S-") for label in labels)


def test_registry_fx_rates_cover_the_deals(snap: Path) -> None:
    con = duckdb.connect(str(snap), read_only=True)
    missing = con.execute(
        "SELECT count(*) FROM norm.deals d LEFT JOIN norm.fx_rates r ON r.dataset_id = d.dataset_id "
        "AND r.rate_date = d.deal_date AND r.currency = 'USD' WHERE r.rate IS NULL"
    ).fetchone()[0]
    assert missing == 0
    step = con.execute(
        "SELECT max(rate) / min(rate) FROM norm.fx_rates WHERE dataset_id = 'fixture_registry'"
    ).fetchone()[0]
    assert step > 1.04

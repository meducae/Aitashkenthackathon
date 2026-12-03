"""The build's data-quality review queue (warehouse/build/quality.py, decision 69): data's own checks, recorded
decisions, the guards' feeds on the cleaned rows, and their open findings, on an in-memory snapshot."""

from __future__ import annotations

import json
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import duckdb
import pytest

from xray.warehouse.build import quality
from xray.warehouse.contract import create_contract_tables

DATASET = "uzex_monitoring"
seen_rows: list[set[str]] = []
AT = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)


def _row(oid: str, day: int, price: str, state: str = "accepted") -> list[Any]:
    p = Decimal(price)
    return [DATASET, "observed_public", DATASET, oid, date(2026, 11, day), None, "day", "seller-1", None, None,
            "urea", "urea~k", "spec", "exchange", None, None, None, None, None, "range_min", p, float(p), "UZS", "t",
            "so‘m/t", None, None, None, state, state == "accepted", "file-1", day]  # fmt: skip


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    create_contract_tables(c)
    rows = [
        _row("c1:1:min", 1, "1000", "quarantined"),  # left quarantined by data's conflicting_price check
        _row("c1:2:min", 2, "1000"),
        _row("c1:3:min", 3, "12000"),  # the guard's scale break (not excluding)
        _row("c1:4:min", 4, "1100"),  # the guard's data conflict (excluding)
        _row("c1:5:min", 5, "1050"),  # rejected by a reviewer before the feeds run
    ]
    c.executemany(f"INSERT INTO obs.price_observations VALUES ({', '.join('?' * 32)})", rows)
    c.execute(
        "INSERT INTO meta.datasets VALUES (?, ?, 'test', 'observed_public', 'exchange', NULL, NULL, 5, '[]', NULL)",
        [DATASET, DATASET],
    )
    return c


def _guard(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, str, str | None]]:
    seen_rows.append(
        {
            r[0]
            for r in con.execute(
                "SELECT observation_id FROM obs.price_observations WHERE eligible"
            ).fetchall()
        }
    )
    return [
        ("t.break", "c1:3:min", "×12: 1000 → 12000"),
        ("t.conflict", "c1:4:min", "2 narx bir kunda"),
        ("t.unregistered", "c1:4:min", "a rule the feed did not register is ignored"),
    ]


def _broken(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, str, str | None]]:
    raise RuntimeError("guard down")


FEEDS = (
    quality.QualityFeed(
        "test.guard",
        "test",
        f"{__name__}:_guard",
        (
            quality.Rule("t.break", "Miqyos uzilishi", "B", excludes=False),
            quality.Rule("t.conflict", "Zid narx", "B", excludes=True),
        ),
    ),
    quality.QualityFeed("test.broken", "test", f"{__name__}:_broken", ()),
    quality.QualityFeed("test.missing", "test", "xray.modules.no_such_module:items", ()),
)


def _states(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[str, bool]]:
    return {
        r[0]: (r[1], r[2])
        for r in con.execute(
            "SELECT observation_id, reliability_state, eligible FROM obs.price_observations ORDER BY 1"
        ).fetchall()
    }


def test_decisions_then_feeds_then_open_findings(con: duckdb.DuckDBPyConnection) -> None:
    assert sys.modules[__name__]  # the feeds' entries resolve to this module
    seen_rows.clear()
    decisions: list[tuple[str, str, str, str | None, Any]] = [
        (DATASET, "c1:1:min", "accept", "conflicting_price", AT),  # a valid extreme: re-admitted
        (
            DATASET,
            "c1:5:min",
            "reject",
            "t.break",
            AT,
        ),  # an artefact found earlier, gone from the cleaned rows
    ]
    stats = quality.apply(con, decisions, FEEDS)
    assert stats["feeds"]["test.guard"] == "ok: 2"
    assert stats["feeds"]["test.broken"].startswith("failed: guard down")
    assert stats["feeds"]["test.missing"].startswith("unavailable")
    # the feed ran on the cleaned rows: the rejected row was gone, the accepted one back
    assert seen_rows == [{"c1:1:min", "c1:2:min", "c1:3:min", "c1:4:min"}]
    assert _states(con) == {
        "c1:1:min": ("accepted", True),
        "c1:2:min": ("accepted", True),
        "c1:3:min": ("accepted", True),  # a scale break stays until decided
        "c1:4:min": ("quarantined", False),  # an excluding finding quarantines until decided
        "c1:5:min": ("rejected", False),
    }
    findings = {
        (r[0], r[2]): (r[3], r[4], r[6])
        for r in con.execute("SELECT * FROM meta.quality_findings ORDER BY 1, 3").fetchall()
    }
    assert findings == {
        ("conflicting_price", "c1:1:min"): ("2026-11-01: 1000.0000 (kunning boshqa narxi bilan zid)", "accept",
                                            "accepted"),
        ("t.break", "c1:3:min"): ("×12: 1000 → 12000", None, "accepted"),
        ("t.conflict", "c1:4:min"): ("2 narx bir kunda", None, "quarantined"),
        ("t.break", "c1:5:min"): (None, "reject", "rejected"),  # the decision keeps its row in the queue
    }  # fmt: skip
    rules = {
        r[0]: (r[3], r[4], r[5], r[6])
        for r in con.execute("SELECT * FROM meta.quality_rules WHERE dataset_id = ?", [DATASET]).fetchall()
    }
    assert rules == {
        "conflicting_price": ("B", "medium", True, 1),
        "t.break": ("B", "medium", False, 1),
        "t.conflict": ("B", "medium", True, 1),
    }


def test_a_valid_extreme_is_readmitted_and_an_undecided_one_stays_out(con: duckdb.DuckDBPyConnection) -> None:
    quality.apply(con, [(DATASET, "c1:4:min", "accept_with_limitations", "t.conflict", AT)], FEEDS)
    assert _states(con)["c1:4:min"] == ("accepted_with_limitations", True)
    decided = con.execute(
        "SELECT decision, resulting_state FROM meta.quality_findings WHERE record_id = 'c1:4:min' "
        "AND rule_id = 't.conflict'"
    ).fetchone()
    assert decided == ("accept_with_limitations", "accepted_with_limitations")
    assert _states(con)["c1:1:min"] == ("quarantined", False)  # data's own check, not decided


def test_demo_datasets_take_no_decisions_and_feed_nothing(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO meta.dataset_demo VALUES (?, 'g', '1', 's')",
        [DATASET],
    )
    seen_rows.clear()
    stats = quality.apply(con, [(DATASET, "c1:2:min", "reject", None, AT)], FEEDS)
    assert seen_rows == [] and stats["feeds"]["test.guard"] == "no_datasets"
    assert _states(con)["c1:2:min"] == ("accepted", True)
    assert json.dumps(stats)  # the stats go into the build report as they are

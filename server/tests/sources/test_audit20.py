"""Directive 11 §20 audit (warehouse/build/audit.py): its feed into the review queue names only checkable artefacts
(a foreign currency stated in the source's own product text, ×10/×100/×1000 steps, a single unit's local extreme)
and hides nothing else; valid broad moves stay eligible. On an in-memory snapshot."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import duckdb
import pytest

from xray.warehouse.build import audit, quality
from xray.warehouse.contract import create_contract_tables

DATASET = "weekly_stats"


def _obs(
    oid: str, entity: str, day: date, price: str, key: str = "tomatoes~k", label: str = "Pomidor"
) -> list[Any]:
    p = Decimal(price)
    return [DATASET, "observed_public", DATASET, oid, day, None, "week", entity, None, None, key.split("~")[0], key,
            label, "retail", None, None, None, None, None, "district_average", p, float(p), "UZS", "t", "so‘m/t",
            None, None, None, "accepted", True, "file-1", 1]  # fmt: skip


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    create_contract_tables(c)
    d0, d1, d2 = date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16)
    rows: list[list[Any]] = []
    entities = [f"d{i}" for i in range(6)]
    for e in entities:
        # every district doubles into the third week (a broad, valid move), and d0 alone triples into the second
        rows.append(_obs(f"{e}:0", e, d0, "10000"))
        rows.append(_obs(f"{e}:1", e, d1, "30000" if e == "d0" else "10500"))
        rows.append(_obs(f"{e}:2", e, d2, "21000"))
    rows.append(
        _obs("fx:0", "x", d0, "4094468.04", "lpg~a", "Suyultirilgan gaz (import) (AQSh dollar) (Forvard)")
    )
    rows.append(
        _obs("fx:1", "x", d1, "800.35", "lpg~a", "Suyultirilgan gaz (import) (AQSh dollar) (Forvard)")
    )
    rows.append(_obs("kg:0", "y", d0, "12000", "sugar~b", "Shakar"))
    rows.append(_obs("kg:1", "y", d1, "12000000", "sugar~b", "Shakar"))
    rows.append(_obs("eu:0", "z", d0, "17000000", "diesel~c", "Dizel yoqilg‘isi EVRO K-5"))
    c.executemany(f"INSERT INTO obs.price_observations VALUES ({', '.join('?' * 32)})", rows)
    c.executemany(
        "INSERT INTO obs.entities VALUES (?, ?, ?, ?, NULL, false, NULL, NULL, false)",
        [[DATASET, e, "district_aggregate", e.upper()] for e in entities]
        + [[DATASET, e, "market_aggregate", e.upper()] for e in ("x", "y", "z")],
    )
    c.execute(
        "INSERT INTO meta.datasets VALUES (?, 'src', 'test', 'observed_public', 'retail', NULL, NULL, 23, '[]', NULL)",
        [DATASET],
    )
    return c


def test_findings_name_only_checkable_artefacts(con: duckdb.DuckDBPyConnection) -> None:
    found = {(rule, oid): detail for rule, oid, detail in audit.findings(con, DATASET)}
    assert set(found) == {
        ("audit20.stated_currency", "fx:0"),
        ("audit20.stated_currency", "fx:1"),  # the stated currency, not the ×5116 step, is the reason
        ("audit20.power_of_ten", "kg:1"),  # ×1000: kilogram against tonne
        ("audit20.local_extreme", "d0:1"),  # one district tripled, the others moved ×1.05
    }
    assert "≈1000" in (found[("audit20.power_of_ten", "kg:1")] or "")
    assert "×3.00" in (found[("audit20.local_extreme", "d0:1")] or "")
    # "EVRO" in a fuel name is an emission standard, not a currency; the broad doubling into week 3 is no finding,
    # and neither is d0's return (×0.70 while the others doubled is below the ratio on its own step)
    assert not any(oid.startswith(("eu:", "d1:", "d0:2")) for _, oid in found)


def test_the_queue_holds_back_only_the_excluding_rule(con: duckdb.DuckDBPyConnection) -> None:
    feeds = (quality.QualityFeed("data.audit20", "data", "xray.warehouse.build.audit:findings", ()),)
    stats = quality.apply(con, [], feeds)
    assert stats["feeds"]["data.audit20"] == "ok: 4"
    held = {
        r[0]
        for r in con.execute(
            "SELECT observation_id FROM obs.price_observations WHERE NOT eligible"
        ).fetchall()
    }
    assert held == {
        "fx:0",
        "fx:1",
    }  # stated currency (A, excluding); the others wait for a reviewer, still shown
    rules = {
        r[0]: (r[3], r[5], r[6])
        for r in con.execute("SELECT * FROM meta.quality_rules WHERE dataset_id = ?", [DATASET]).fetchall()
    }
    assert rules == {
        "audit20.stated_currency": ("A", True, 2),
        "audit20.power_of_ten": ("B", False, 1),
        "audit20.local_extreme": ("B", False, 1),
    }


def test_a_reviewer_readmits_a_valid_extreme(con: duckdb.DuckDBPyConnection) -> None:
    feeds = (quality.QualityFeed("data.audit20", "data", "xray.warehouse.build.audit:findings", ()),)
    at = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)
    quality.apply(con, [(DATASET, "d0:1", "accept", "audit20.local_extreme", at)], feeds)
    row = con.execute(
        "SELECT decision, resulting_state FROM meta.quality_findings WHERE record_id = 'd0:1'"
    ).fetchone()
    assert row == ("accept", "accepted")

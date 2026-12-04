"""uzex.uz contract 467932 (2026-12-03): the source published 3705.00, then 365005.00 (01.12), then 3650.00 (03.12) сум,
min = max. The 100-fold step is the source's own text (a decimal point lost at entry), flagged by audit20.power_of_ten
and the surveillance guard. Until a reviewer decides the record (decision 69), market watch neither compares nor ranks
a change that large through it; the level stays as published."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import duckdb

from xray.modules.observations import market_watch as mw
from xray.warehouse.contract import create_contract_tables

D1, D2, D3 = date(2026, 11, 6), date(2026, 12, 1), date(2026, 12, 3)
PRICES = {D1: Decimal(3705), D2: Decimal(365005), D3: Decimal(3650)}


def _series(suspect: frozenset[str]) -> mw._Series:
    s = mw._Series(
        "uzex_monitoring", "wheat~d7d6644c", "wheat", mw.RANGE_PAIR, "exchange", "day", "", "", "national"
    )
    for day, price in PRICES.items():
        s.values["467932"][day] = (price, price)
        s.ids[("467932", day)] = [f"467932:{day}:range_min:range_min", f"467932:{day}:range_max:range_max"]
    s.suspect = suspect
    return s


def test_an_open_scale_step_is_not_compared() -> None:
    flagged = frozenset({f"467932:{D3}:range_max:range_max", f"467932:{D2}:range_max:range_max"})
    change = mw._change(_series(flagged), "previous", D3, D2, "trading_day", "max", "")
    assert not change.comparable and change.pct_change is None
    assert change.reason == mw.SCALE_STEP_REASON and (change.from_value, change.to_value) == (365005, 3650)
    # an ordinary change through a flagged record is still compared: 3705 -> 3650 is -1.48 %
    ordinary = mw._change(_series(flagged), "1M", D3, D1, "trading_day", "max", "")
    assert ordinary.comparable and ordinary.pct_change == -1.4845


def test_without_an_open_finding_the_step_is_compared_as_published() -> None:
    change = mw._change(_series(frozenset()), "previous", D3, D2, "trading_day", "max", "")
    assert change.comparable and change.pct_change == -99.0


def test_only_undecided_scale_step_findings_count() -> None:
    con = duckdb.connect(":memory:")
    create_contract_tables(con)
    con.executemany(
        "INSERT INTO meta.quality_findings (rule_id, dataset_id, record_id, detail, decision, resulting_state) "
        "VALUES (?, 'uzex_monitoring', ?, '', ?, 'accepted')",
        [
            ("audit20.power_of_ten", "a", None),
            ("price_data_guard.scale_break", "b", None),
            ("audit20.power_of_ten", "c", "readmitted"),  # a reviewer decided: the guard lifts
            ("audit20.local_extreme", "d", None),  # not a scale step
        ],
    )
    assert mw._open_scale_steps(con, ["uzex_monitoring"]) == {"uzex_monitoring": {"a", "b"}}
    assert mw._open_scale_steps(con, []) == {}

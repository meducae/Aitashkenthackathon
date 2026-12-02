"""Review M5: the matrix loads a bounded history before the window and reloads a series' whole history only when that
is not provably enough. These tests compare it with a whole-history analysis (the same code with an unbounded
lookback) cell by cell, on seeded random walks in every episode mode and on the observed fixture with 716 swings."""

from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

import pytest
from surveillance_helpers import DAYS, NO_RATES, rates

from xray.contracts.surveillance import MatrixRequest
from xray.core.schemas import Provenance
from xray.modules.sources.catalog import PRICE_CSV_V1
from xray.modules.surveillance import service
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import RuleSet, default_rules
from xray.modules.surveillance.upload import load_into_duckdb, parse_upload
from xray.warehouse.testing import TRUTH

UNBOUNDED = 20_000  # days: every series' whole history


def _weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _walks(seed: int, n_series: int, n_days: int) -> tuple[bytes, list[date]]:
    """Long rises with flat stretches and dips below the floor (so tolerant modes rarely reset), sudden drops, gaps,
    and sparse series whose previous point lies far before the window."""
    rnd = random.Random(seed)
    days = _weekdays(date(2023, 1, 2), n_days)
    rows, line = [",".join(PRICE_CSV_V1)], 0
    for s in range(n_series):
        price = Decimal(10_000)
        sparse = s % 7 == 0
        for d in days:
            if (sparse and rnd.random() < 0.9) or rnd.random() < 0.05:
                continue  # missing day (a gap when several follow)
            u = rnd.random()
            if u < 0.45:
                price += rnd.choice((1, 50, 200))
            elif u < 0.80:
                pass  # unchanged
            elif u < 0.93:
                price -= rnd.choice((1, 2))  # below a 0.01 % floor
            elif s % 3:
                price -= 500  # a real decrease
            line += 1
            rows.append(f"{d.isoformat()},E{s},,sugar,,t,range_min,{price},,,r{line}")
    return ("\n".join(rows) + "\n").encode(), days


def _load(raw: bytes):  # type: ignore[no-untyped-def]
    """The walks as verify-upload loads them (the shared parser and the build's writers): (con, dataset id)."""
    up = parse_upload(raw, Provenance.observed_public, date(2026, 12, 2))
    return load_into_duckdb(up), up.dataset.dataset_id


def _same(con, snapshot: str, req: MatrixRequest, rules: RuleSet, rate_table: RateTable, monkeypatch) -> int:  # type: ignore[no-untyped-def]
    service.clear_cache()
    bounded = service.matrix(con, snapshot, req, rules, rate_table, all_rows=True)
    service.clear_cache()
    with monkeypatch.context() as m:
        m.setattr(service, "MATRIX_SYNC_DAYS", UNBOUNDED)
        whole = service.matrix(con, snapshot, req, rules, rate_table, all_rows=True)
    service.clear_cache()
    exclude = {"context": {"as_of"}}  # the time the response was made
    assert bounded.model_dump(exclude=exclude) == whole.model_dump(exclude=exclude)
    return bounded.total_rows


@pytest.mark.parametrize("mode", ["strict", "non_decreasing", "flat_interrupted"])
@pytest.mark.parametrize("min_move", [0.0, 0.01, 1.0])
def test_bounded_matrix_equals_the_whole_history(mode: str, min_move: float, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    raw, days = _walks(seed=716, n_series=24, n_days=520)
    con, dataset_id = _load(raw)
    try:
        rules = default_rules()
        for start in (days[5], days[200], days[400], days[-30]):
            for length in (1, 30, 120):
                req = MatrixRequest(
                    dataset_id=dataset_id,
                    date_from=start,
                    date_to=start + timedelta(days=length),
                    mode=mode,
                    min_move_pct=min_move,
                )
                assert _same(con, "snp_walks", req, rules, NO_RATES, monkeypatch) > 0
    finally:
        con.close()


def test_the_reload_path_is_exercised(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Some series of the random walks need their whole history (non_decreasing, small floor), others do not."""
    raw, days = _walks(seed=716, n_series=24, n_days=520)
    con, dataset_id = _load(raw)
    calls: list[int] = []
    real = service.data.load_series

    def counting(*args, **kwargs):  # type: ignore[no-untyped-def]
        out = real(*args, **kwargs)
        calls.append(len(out))
        return out

    try:
        monkeypatch.setattr(service.data, "load_series", counting)
        service.clear_cache()
        req = MatrixRequest(
            dataset_id=dataset_id, date_from=days[400], date_to=days[460], mode="non_decreasing"
        )
        service.matrix(con, "snp_walks", req, default_rules(), NO_RATES, all_rows=True)
        service.clear_cache()
    finally:
        con.close()
    assert len(calls) == 2 and 0 < calls[1] < calls[0]  # a bounded load, then a reload of some series only


def test_bounded_matrix_keeps_swing_cells(observed_con, rules, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """The 716 reference (30 days back, up to 7 more) is inside the bounded load for every day of the window."""
    for start in (date(2025, 2, 21), date(2025, 3, 10), DAYS[0]):
        req = MatrixRequest(dataset_id=TRUTH.daily_dataset, date_from=start, date_to=DAYS[-1])
        assert _same(observed_con, "snp_fixture_observed", req, rules, rates(5.0), monkeypatch) == 4

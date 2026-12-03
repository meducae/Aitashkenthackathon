"""The as-of cut of obs_series (directive 07 scenario 13) on a minimal snapshot: availability is xray.warehouse.asof's,
row by row, for every lag kind and frequency, with and without meta.dataset_publication."""

from __future__ import annotations

from datetime import date

import duckdb
import pytest

from xray.modules.screening.stats.obs_series import AsOfCut, as_of_reasons, cut_sql
from xray.warehouse.asof import UNKNOWN_BASIS


def _snapshot(publication: bool) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("CREATE SCHEMA obs")
    con.execute("CREATE SCHEMA meta")
    con.execute(
        "CREATE TABLE obs.price_observations (dataset_id VARCHAR, observation_id VARCHAR, obs_date DATE, freq VARCHAR)"
    )
    con.execute(
        "INSERT INTO obs.price_observations VALUES"
        " ('weekly', 'w-wed', DATE '2025-03-05', 'week'),"  # a Wednesday: its week ends Monday 10 March
        " ('monthly', 'm-mid', DATE '2025-03-15', 'month'),"  # its month ends 1 April
        " ('stated', 's-day', DATE '2025-03-05', 'day'),"  # stated lag 3: known 8 March
        " ('lower', 'l-day', DATE '2025-03-05', 'day'),"  # at least 10 days: known 15 March
        " ('unknown', 'u-day', DATE '2025-03-05', 'day')"  # no publication row: known 6 March
    )
    if publication:
        con.execute(
            "CREATE TABLE meta.dataset_publication (dataset_id VARCHAR PRIMARY KEY, publication_lag_days INTEGER,"
            " lag_kind VARCHAR NOT NULL, basis VARCHAR NOT NULL)"
        )
        con.execute(
            "INSERT INTO meta.dataset_publication VALUES ('stated', 3, 'stated', 'jadval'),"
            " ('lower', 10, 'lower_bound', 'kuzatilgan eng kichik'), ('weekly', NULL, 'unknown', '—')"
        )
    con.execute(
        "CREATE TABLE meta.source_file_receipts (file_id VARCHAR PRIMARY KEY, received_at TIMESTAMPTZ, origin VARCHAR)"
    )
    con.execute(
        "INSERT INTO meta.source_file_receipts VALUES ('late.csv', TIMESTAMPTZ '2025-03-11 00:00:00+05', 'sinov'),"
        " ('same-day.csv', TIMESTAMPTZ '2025-03-10 23:59:00+05', 'sinov')"
    )
    return con


def _known(con: duckdb.DuckDBPyConnection, as_of: date) -> set[str]:
    join, clause, params = cut_sql(AsOfCut.of(con, as_of))
    rows = con.execute(f"SELECT observation_id FROM obs.price_observations{join} WHERE TRUE{clause}", params)
    return {str(r[0]) for r in rows.fetchall()}


@pytest.mark.parametrize(
    ("as_of", "known"),
    [
        (date(2025, 3, 5), set()),  # nothing is known on its own day without a stated same-day release
        (date(2025, 3, 6), {"u-day"}),
        (date(2025, 3, 8), {"u-day", "s-day"}),
        (date(2025, 3, 9), {"u-day", "s-day"}),  # the week has not ended
        (date(2025, 3, 10), {"u-day", "s-day", "w-wed"}),
        (date(2025, 3, 15), {"u-day", "s-day", "w-wed", "l-day"}),
        (date(2025, 3, 31), {"u-day", "s-day", "w-wed", "l-day"}),  # the month has not ended
        (date(2025, 4, 1), {"u-day", "s-day", "w-wed", "l-day", "m-mid"}),
    ],
)
def test_rows_are_known_by_warehouse_asof(as_of: date, known: set[str]) -> None:
    assert _known(_snapshot(publication=True), as_of) == known


def test_a_snapshot_before_2_4_0_reads_every_lag_as_unknown() -> None:
    con = _snapshot(publication=False)
    assert not AsOfCut.of(con, date(2025, 3, 6)).publication  # type: ignore[union-attr]
    # The stated lag 3 is not in this snapshot: its row is known the next day, like every unknown daily row.
    assert _known(con, date(2025, 3, 6)) == {"u-day", "s-day", "l-day"}


def test_no_cut_changes_no_read() -> None:
    assert cut_sql(None) == ("", "", [])


def test_retrospective_reasons_per_dataset_and_file() -> None:
    con = _snapshot(publication=True)
    cut = AsOfCut.of(con, date(2025, 3, 10))
    assert cut is not None
    reasons = as_of_reasons(
        con, cut, ["stated", "lower", "weekly", "unknown"], ["late.csv", "same-day.csv", "no-receipt.csv"]
    )
    assert (
        reasons
        == [
            "lower: nashr kechikishi kamida 10 kun, davr tugashidan oldin emas",
            f"unknown: {UNKNOWN_BASIS}",
            f"weekly: {UNKNOWN_BASIS}",
            "late.csv fayli 10.03.2025 dan keyin olingan: retrospektiv qayta tiklash",
        ]
    )  # a stated lag is no reason; a file received on the day is known; a file without a receipt is not flagged

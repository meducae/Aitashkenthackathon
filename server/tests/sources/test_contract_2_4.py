"""Snapshot contract 2.4.0 pieces that need no database: as-of availability (warehouse/asof.py), evidence rows from
CSV v1.1 events, and the exchange coverage reading of a ContractsSumNew listing."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import duckdb
import pytest

from xray.modules.sources import ingest
from xray.modules.sources.adapters import uzex
from xray.modules.sources.adapters.common import ContractRecord, Parsed
from xray.modules.sources.adapters.price_csv import PRICE_CSV_EVENTS, PRICE_CSV_V1, parse_price_csv
from xray.warehouse import asof
from xray.warehouse.build import exchange, observed
from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables

FIXTURES = Path(__file__).parent / "fixtures"


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    create_contract_tables(con)
    return con


# ------------------------------------------------------------------------------------------------------ as-of
@pytest.mark.parametrize(
    ("obs_date", "freq", "lag", "kind", "available", "retrospective"),
    [
        (date(2026, 10, 1), "month", 46, "observed", date(2026, 11, 16), False),  # SIAT: one observed release
        (date(2026, 11, 16), "week", 2, "lower_bound", date(2026, 11, 23), True),  # narx.stat.uz: wait for the week
        (date(2026, 11, 16), "week", 9, "lower_bound", date(2026, 11, 25), True),  # a bound past the week's end
        (date(2026, 12, 2), "day", 0, "observed", date(2026, 12, 2), False),  # CBU: known on its own date
        (date(2026, 12, 2), "day", 0, "lower_bound", date(2026, 12, 3), True),  # monitoring: the day must end
        (date(2026, 12, 2), "day", None, "unknown", date(2026, 12, 3), True),
        (date(2026, 12, 1), "month", None, "unknown", date(2027, 1, 1), True),  # across a year
        (date(2026, 10, 1), "quarter", None, "unknown", date(2027, 1, 1), True),
        (date(2026, 12, 6), "week", None, None, date(2026, 12, 7), True),  # no row: unknown, never 0
        (date(2026, 12, 2), "day", None, "observed", date(2026, 12, 3), True),  # a known kind without a lag
    ],
)  # fmt: skip
def test_available_from(
    obs_date: date, freq: str, lag: int | None, kind: str | None, available: date, retrospective: bool
) -> None:
    out = asof.available_from(obs_date, freq, lag, kind)
    assert (out.available_from, out.retrospective_basis) == (available, retrospective)


def test_the_sql_reading_matches_the_python_one() -> None:
    con = _con()
    kinds = {"s": (46, "observed"), "c": (0, "observed"), "w": (2, "lower_bound"), "u": (None, "unknown"),
             "t": (3, "stated")}  # fmt: skip
    for dataset_id, (lag, kind) in kinds.items():
        con.execute("INSERT INTO meta.dataset_publication VALUES (?, ?, ?, 'x')", [dataset_id, lag, kind])
    con.execute("CREATE TABLE o (dataset_id VARCHAR, obs_date DATE, freq VARCHAR)")
    days = [date(2026, 12, 20) + timedelta(days=d) for d in range(20)]  # across a year end
    rows = [(k, d, f) for k in (*kinds, "none") for d in days for f in ("day", "week", "month", "quarter")]
    con.executemany("INSERT INTO o VALUES (?, ?, ?)", rows)
    got = con.execute(
        f"SELECT o.dataset_id, o.obs_date, o.freq, {asof.available_from_sql()}, {asof.retrospective_sql()} "
        f"FROM o {asof.publication_join()}"
    ).fetchall()
    for dataset_id, day, freq, available, retrospective in got:
        lag, kind = kinds.get(dataset_id, (None, None))
        expected = asof.available_from(day, freq, lag, kind)
        assert (available, retrospective) == (expected.available_from, expected.retrospective_basis), (
            dataset_id,
            day,
        )
    assert len(got) == len(rows)


# --------------------------------------------------------------------------------------------------- evidence
def test_evidence_rows_only_where_the_source_states_something() -> None:
    header = ",".join((*PRICE_CSV_V1, *PRICE_CSV_EVENTS))
    lines = [
        header,
        "2026-11-02,D-01,,sugar,1 kg,kg,retail_shelf,15000,,toshkent_shahri,,aksiya,Haftalik chegirma,Do‘kon e’loni",
        "2026-11-03,D-01,,sugar,1 kg,kg,retail_shelf,15500,,toshkent_shahri,,,,",
        "2026-11-04,D-01,,sugar,1 kg,kg,retail_shelf,15600,,toshkent_shahri,,aksiya,,",  # no note, no source
    ]
    parsed = parse_price_csv("\n".join(lines).encode(), "observed_authorized", date(2026, 12, 1))
    assert not parsed.errors and parsed.meta["events_without_source"] == "1"
    con = _con()
    d = observed.DatasetOut(
        "csv_test", "price_observation_csv", "Test", "observed_authorized", "price", "day"
    )
    stats = observed.write_prices(con, d, [(r, "f-1") for r in parsed.prices], write_ref=False)
    rows = con.execute(
        "SELECT o.obs_date, e.event_type, e.event_note, e.event_source FROM obs.price_observations o "
        "LEFT JOIN obs.observation_evidence e USING (dataset_id, observation_id) ORDER BY 1"
    ).fetchall()
    assert rows == [
        (date(2026, 11, 2), "aksiya", "Haftalik chegirma", "Do‘kon e’loni"),
        (date(2026, 11, 3), None, None, None),  # no row: not stated
        (date(2026, 11, 4), None, None, None),
    ]
    assert stats["evidence"] == 1


def test_publication_rows() -> None:
    con = _con()
    for d in (
        observed.dataset_for("narxstat_weekly"),
        observed.dataset_for("uzex_registry_sample"),
        observed.DatasetOut(
            "csv_1", "price_observation_csv", "Yuklama", "observed_authorized", "price", "day"
        ),
    ):
        observed.write_publication(con, d)
    rows = {r[0]: r[1:3] for r in con.execute("SELECT * FROM meta.dataset_publication").fetchall()}
    assert rows == {
        "narxstat_weekly": (2, "lower_bound"),
        "uzex_registry_sample": (None, "unknown"),  # synthetic: no publication date
        "csv_1": (None, "unknown"),  # the uploader does not say
    }
    # The 2.4.0 tables stay in every later contract version (2.5.0 added meta.dataset_demo, decision 53).
    assert tuple(int(part) for part in CONTRACT_VERSION.split(".")) >= (2, 4, 0)


# --------------------------------------------------------------------------------------------- exchange coverage
def _listing_page(day: str, page: int, length: int, contracts: list[tuple[str, str | None]]) -> tuple:
    row = ingest.FileRow(
        id=uuid4(), source_id="uzex_contracts", sha256="0" * 64, bytes=1, original_name=f"contracts_sum_{day}_p{page}.html",
        storage_key="x", origin="fetch", origin_ref=f"https://uzex.uz/Trade/ContractsSumNew?page={page}&status=1&length={length}",
        file_kind="contracts_html", data_class=None, received_at=datetime.fromisoformat(f"{day}T05:00:00+00:00"),
        status="ingested", columns=None, row_count=len(contracts),
    )  # fmt: skip
    parsed = Parsed(columns=[], encoding="utf-8", rows=len(contracts))
    parsed.contracts = [
        ContractRecord(i, cid, f"Shartnoma {cid}", "S", "1", "тонна", Decimal(1), "", product_id)
        for i, (cid, product_id) in enumerate(contracts, start=1)
    ]
    return row, observed.SourceFile(str(row.id), row.original_name, parsed)


def test_exchange_coverage_reads_only_a_complete_listing() -> None:
    con = _con()
    page = uzex.parse_weekly_quotes_html((FIXTURES / "weekly_quotes_sintetik.html").read_bytes(), None)
    observed.write_prices(con, observed.dataset_for("uzex_weekly_quotes"), [(r, "f-w") for r in page.prices],
                          write_ref=True)  # fmt: skip
    con.execute(
        "INSERT INTO meta.source_file_receipts VALUES ('f-w', ?, 'upload')",
        [datetime(2026, 11, 21, 4, tzinfo=UTC)],
    )
    complete = [
        _listing_page("2026-12-01", 1, 2, [("101", "cement"), ("102", "rice")]),
        _listing_page("2026-12-01", 2, 2, [("103", None)]),  # short: the day is complete
    ]
    newer_but_partial = [
        _listing_page("2026-12-02", 1, 2, [("104", "wheat"), ("105", "wheat")])
    ]  # page 2 missing
    pages = complete + newer_but_partial
    rows = [r for r, _ in pages]
    parsed = {f.file_id: f for _, f in pages}
    stats = exchange.write_exchange_coverage(con, rows, parsed)
    cov = {
        r[0]: r[1:]
        for r in con.execute(
            "SELECT product_id, status, checked_on, contracts_listed, unmapped_listed, observed_from, datasets "
            "FROM obs.exchange_coverage"
        ).fetchall()
    }
    assert stats["listing_day"] == "2026-12-01"
    assert cov["sugar"] == (
        "observed",
        date(2026, 11, 21),
        0,
        1,
        date(2026, 11, 16),
        json.dumps(["uzex_weekly_quotes"]),
    )
    assert cov["cement"][:3] == ("observed", date(2026, 11, 21), 1)
    assert cov["rice"][:3] == ("listed_no_prices", date(2026, 12, 1), 1)
    assert cov["wheat"][:4] == (
        "no_public_exchange_data",
        date(2026, 12, 1),
        0,
        1,
    )  # the partial day is not read
    note = con.execute("SELECT note_uz FROM obs.exchange_coverage WHERE product_id = 'wheat'").fetchone()[0]
    assert "1 ta shartnoma nomi hech bir mahsulotga moslanmagan" in note

    # without a complete listing only exchange prices give a row; nothing is read as absent
    con2 = _con()
    observed.write_prices(con2, observed.dataset_for("uzex_weekly_quotes"), [(r, "f-w") for r in page.prices],
                          write_ref=True)  # fmt: skip
    exchange.write_exchange_coverage(
        con2, [r for r, _ in newer_but_partial], {f.file_id: f for _, f in newer_but_partial}
    )
    statuses = con2.execute(
        "SELECT product_id, status, contracts_listed FROM obs.exchange_coverage ORDER BY 1"
    ).fetchall()
    assert statuses == [("cement", "observed", None), ("sugar", "observed", None)]


def test_exchange_coverage_with_nothing_to_read() -> None:
    con = _con()
    stats = exchange.write_exchange_coverage(con, [], {})
    assert stats["listing_day"] is None and stats["observed"] == 0
    assert con.execute("SELECT count(*) FROM obs.exchange_coverage").fetchone() == (0,)

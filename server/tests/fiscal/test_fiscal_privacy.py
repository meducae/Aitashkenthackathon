"""What may reach the model provider (decision 43): aggregates of the public receipt check only, small cells
suppressed, quartiles instead of single receipts' prices, nothing of the authorized export, and no receipt identity,
tax number, merchant code, printed name or district in the payload. The snapshot is built through the real fiscal
projection from TEST lines; no database is needed."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest

from xray.core.errors import UnprocessableData
from xray.modules.fiscal import snapshot
from xray.modules.fiscal.privacy import (
    FISCAL_DATASETS,
    MIN_LINES,
    MIN_MERCHANTS,
    MIN_RECEIPTS,
    MODEL_SAFE_COLUMNS,
    MODEL_SAFE_DATASETS,
    MODEL_SAFE_FACTS,
    find_fiscal_identifiers,
    find_identifiers_in,
    model_safe,
)
from xray.warehouse.build.snapshot import check_classes
from xray.warehouse.contract import create_contract_tables

TASHKENT = timezone(timedelta(hours=5))
CHECK, EXPORT = "soliq_receipt_check", "soliq_fiscal"
PROVENANCE = {CHECK: "observed_public", EXPORT: "observed_authorized"}
SECRETS = ("M-aaaa0001", "M-bbbb0002", "M-cccc0003", "rcpt-", "line-", "TEST shakar", "TEST un", "Chilonzor",
           "10000000000000001", "file-")  # fmt: skip


def _line(n: int, receipt: str, merchant: str, price: str, day: int, *, product: str = "sugar",
          source: str = CHECK, promo: str = "unknown", eligible: bool = True) -> snapshot.FiscalLine:  # fmt: skip
    return snapshot.FiscalLine(
        source_id=source, provenance=PROVENANCE[source], receipt_id=f"rcpt-{receipt}", line_id=f"line-{n}",
        line_no=1, purchased_at=datetime(2026, 11, day, 12, 0, tzinfo=TASHKENT), merchant=merchant,
        branch_code=None, region_id="toshkent_shahri", district="Chilonzor",
        product_key=f"{product}~{'c' if source == CHECK else 'e'}", classification_code="10000000000000001",
        product_name="TEST shakar 1 kg" if product == "sugar" else "TEST un 1 kg", quantity=Decimal("1.000"),
        unit="kg", unit_price=Decimal(price), line_total=Decimal(price), promo=promo,
        reliability_state="accepted_with_limitations" if eligible else "quarantined", eligible=eligible,
        file_id=f"file-{source}", record_ref=n,
    )  # fmt: skip


@pytest.fixture(scope="module")
def con(tmp_path_factory: pytest.TempPathFactory) -> duckdb.DuckDBPyConnection:
    """Week of 23 Nov: sugar, 5 lines from 5 receipts and 2 merchants (shown; one quarantined line left out), flour
    from 2 receipts (suppressed). Week of 30 Nov: sugar from 3 receipts of one merchant (suppressed). The export holds
    a cell that would pass the size rule and is still never given."""
    lines = [
        _line(1, "1", "M-aaaa0001", "14000", 24),
        _line(2, "2", "M-aaaa0001", "14500", 25, promo="yes"),
        _line(3, "3", "M-bbbb0002", "15000", 26),
        _line(10, "7", "M-bbbb0002", "14200", 27),
        _line(11, "8", "M-bbbb0002", "14700", 28),
        _line(4, "9", "M-cccc0003", "99999", 26, eligible=False),
        _line(5, "1", "M-aaaa0001", "7000", 24, product="flour"),
        _line(6, "2", "M-aaaa0001", "7100", 25, product="flour"),
        _line(7, "4", "M-aaaa0001", "14800", 30),
        _line(8, "5", "M-aaaa0001", "14900", 30),
        _line(9, "6", "M-aaaa0001", "15100", 30),
        *(_line(20 + i, f"e{i}", m, "14000", 24, source=EXPORT) for i, m in enumerate(
            ("M-aaaa0001", "M-bbbb0002", "M-cccc0003"))),
    ]  # fmt: skip
    files = [
        snapshot.FiscalFile(file_id=f"file-{s}", source_id=s, name=f"TEST_{s}", sha256="0" * 64, bytes=1, rows=1,
                            columns=[], origin_ref=None)
        for s in (CHECK, EXPORT)
    ]  # fmt: skip
    inputs = snapshot.FiscalInputs(
        files=files, lines=lines, receipts={CHECK: 9, EXPORT: 3}, provenance=PROVENANCE
    )
    c = duckdb.connect(str(tmp_path_factory.mktemp("privacy") / "snap.duckdb"))
    create_contract_tables(c)
    snapshot.write(c, inputs)
    check_classes(c)
    return c


def _rows(result: Any) -> list[dict[str, Any]]:
    table = result.tables[0]
    return [dict(zip([col.name for col in table.columns], row, strict=True)) for row in table.rows]


def test_shows_only_cells_of_enough_receipts_and_merchants_as_quartiles(
    con: duckdb.DuckDBPyConnection,
) -> None:
    result = model_safe(con, "snap-test", "fiscal_receipt_check")
    assert result.eligibility.eligible
    assert _rows(result) == [
        {
            "period_start": datetime(2026, 11, 23).date(), "product_key": "sugar~c",
            "product_label": "Shakar", "price_unit": "so‘m/kg", "receipts": 5,
            "merchants": 2, "lines": 5, "price_p25": 14200.0, "price_median": 14500.0, "price_p75": 14700.0,
            "discounted_lines": 1,
        }
    ]  # fmt: skip
    facts = {f.name: f.value for f in result.facts or []}
    assert facts == {"cells_shown": 1, "cells_suppressed": 2, "min_receipts": MIN_RECEIPTS,
                     "min_merchants": MIN_MERCHANTS, "min_lines": MIN_LINES}  # fmt: skip
    assert result.context.provenance == "observed_public"


def test_a_cell_never_gives_back_its_prices(tmp_path: Path) -> None:
    """Three receipts from two merchants pass the receipt and merchant minimums, but p25, median and p75 of three
    prices would give back all three: the cell is suppressed. From five lines on, the shown quartiles do not depend on
    the cheapest or dearest line."""

    def build(name: str, prices: list[str]) -> Any:
        merchants = ("M-aaaa0001", "M-bbbb0002")
        lines = [_line(i, str(i), merchants[i % 2], p, 24) for i, p in enumerate(prices, start=1)]
        files = [snapshot.FiscalFile(file_id=f"file-{CHECK}", source_id=CHECK, name="TEST", sha256="0" * 64, bytes=1,
                                     rows=1, columns=[], origin_ref=None)]  # fmt: skip
        c = duckdb.connect(str(tmp_path / f"{name}.duckdb"))
        create_contract_tables(c)
        snapshot.write(c, snapshot.FiscalInputs(files=files, lines=lines, receipts={CHECK: len(prices)},
                                                provenance=PROVENANCE))  # fmt: skip
        return model_safe(c, "snap-test", "fiscal_receipt_check")

    three = build("three", ["14000", "14500", "15000"])
    assert _rows(three) == [] and {f.name: f.value for f in three.facts or []}["cells_suppressed"] == 1

    def quartiles(result: Any) -> list[tuple[float, float, float]]:
        return [(r["price_p25"], r["price_median"], r["price_p75"]) for r in _rows(result)]

    middle = ["14200", "14500", "14700"]
    assert quartiles(build("five", ["14000", *middle, "15000"])) == [(14200.0, 14500.0, 14700.0)]
    assert quartiles(build("extremes", ["9000", *middle, "99000"])) == [(14200.0, 14500.0, 14700.0)]


def test_month_cells_aggregate_the_whole_month(con: duckdb.DuckDBPyConnection) -> None:
    rows = _rows(model_safe(con, "snap-test", "fiscal_receipt_check", period="month"))
    # Sugar in November: 8 receipts from 2 merchants, prices 14000 14200 14500 14700 14800 14900 15000 15100.
    assert [
        (r["product_key"], r["receipts"], r["price_p25"], r["price_median"], r["price_p75"]) for r in rows
    ] == [("sugar~c", 8, 14425.0, 14750.0, 14925.0)]


def test_never_gives_the_authorized_export(con: duckdb.DuckDBPyConnection) -> None:
    result = model_safe(con, "snap-test", "fiscal_authorized_export")
    assert not result.eligibility.eligible
    assert "qaror 43" in " ".join(result.eligibility.reasons or [])
    assert not result.tables and not result.facts


def test_never_gives_the_synthetic_sample(con: duckdb.DuckDBPyConnection) -> None:
    result = model_safe(con, "snap-test", "demo_fiscal")
    assert not result.eligibility.eligible and not result.tables and not result.facts
    assert "Namuna ma’lumot" in (result.eligibility.reasons or [""])[0]
    assert result.context.provenance == "synthetic_evaluation"


def test_payload_carries_no_receipt_identity_codes_names_or_district(con: duckdb.DuckDBPyConnection) -> None:
    for kwargs in ({}, {"period": "month"}, {"product_key": "sugar~c"}):
        payload = model_safe(con, "snap-test", "fiscal_receipt_check", **kwargs).model_dump_json()
        assert find_fiscal_identifiers(payload) == []
        assert [s for s in SECRETS if s in payload] == []
    refused = model_safe(con, "snap-test", "fiscal_authorized_export").model_dump_json()
    assert find_fiscal_identifiers(refused) == [] and [s for s in SECRETS if s in refused] == []


def test_tables_and_facts_stay_inside_the_allowlist(con: duckdb.DuckDBPyConnection) -> None:
    result = model_safe(con, "snap-test", "fiscal_receipt_check")
    assert [tuple(c.name for c in t.columns) for t in result.tables or []] == [MODEL_SAFE_COLUMNS]
    assert {f.name for f in result.facts or []} <= set(MODEL_SAFE_FACTS)
    assert "price_min" not in MODEL_SAFE_COLUMNS and "price_max" not in MODEL_SAFE_COLUMNS


def test_an_empty_selection_says_why_and_gives_no_rows(con: duckdb.DuckDBPyConnection) -> None:
    result = model_safe(con, "snap-test", "fiscal_receipt_check", product_key="flour~c")
    assert not result.eligibility.eligible and _rows(result) == []
    assert f"Kamida {MIN_LINES} satr, {MIN_RECEIPTS} chek" in (result.eligibility.reasons or [""])[0]


def test_refuses_unknown_datasets_and_periods_and_reports_a_missing_snapshot(tmp_path: Path,
                                                                             con: duckdb.DuckDBPyConnection) -> None:  # fmt: skip
    with pytest.raises(UnprocessableData):
        model_safe(con, "snap-test", "uzex_registry")
    with pytest.raises(UnprocessableData):
        model_safe(con, "snap-test", "fiscal_receipt_check", period="day")  # type: ignore[arg-type]
    empty = duckdb.connect(str(tmp_path / "empty.duckdb"))
    create_contract_tables(empty)
    missing = model_safe(empty, "snap-test", "fiscal_receipt_check")
    assert not missing.eligibility.eligible and not missing.tables


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        ("https://ofd.soliq.uz/check?t=TESTFM0000000009&r=901", ["receipt_link", "digit_run"]),
        ("sotuvchi M-3b31ed01", ["merchant_code"]),
        ("STIR 300000009", ["digit_run"]),
        ("belgi 900000000901", ["digit_run"]),
        ("JSHSHIR 12345678901234", ["digit_run"]),
        ("uzun 1234567890123456", ["digit_run"]),
        ("FM TESTFM0000000009", ["digit_run"]),
        ('{"price_median": 14500.0, "period_start": "2026-11-23", "receipts": 3, "n": 1234567}', []),
    ],
)
def test_identifier_scan(text: str, kinds: list[str]) -> None:
    assert [k for k, _ in find_fiscal_identifiers(text)] == kinds


def test_payload_walk_scans_strings_and_leaves_measures() -> None:
    """Exchange measures (a deal total, a value per tonne) are JSON numbers and pass; the same digits as a string, a
    planted receipt number or sign, a merchant code in a key, or a link in nested text are caught; UUIDs pass."""
    clean = {
        "result_id": "0195f3a2-7c41-7e2b-9d4f-000000000901",
        "tables": [{"rows": [[125000000, 14500.5, "2026-11-23T12:00:00+05:00", "Shakar"]]}],
        "facts": [{"name": "deal_total", "value": 9876543210}],
    }
    assert find_identifiers_in(clean) == []
    planted = {
        "text": "Chek NAMUNA-0007, belgi 900000000901",
        "rows": [["300000009", 14500]],
        "by_merchant": {"M-3b31ed01": 2},
        "notes": [["https://ofd.soliq.uz/check?t=TESTFM0000000009"]],
    }
    kinds = sorted(k for k, _ in find_identifiers_in(planted))
    assert kinds == ["digit_run", "digit_run", "digit_run", "merchant_code", "receipt_link"]


def test_fiscal_datasets_name_every_fiscal_dataset() -> None:
    assert {"fiscal_receipt_check", "fiscal_authorized_export", "demo_fiscal"} == FISCAL_DATASETS  # noqa: SIM300
    assert MODEL_SAFE_DATASETS < FISCAL_DATASETS

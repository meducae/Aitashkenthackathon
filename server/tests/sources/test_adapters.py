"""Adapters over the committed reference files (no database, no network), the CSV v1 contract and upload guards."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from decimal import Decimal

import pytest

from xray.core.errors import UnprocessableData
from xray.modules.sources.adapters import public, uzex
from xray.modules.sources.adapters.common import UNKNOWN_UNIT, price_per_normalized_unit, split_seller
from xray.modules.sources.adapters.price_csv import PRICE_CSV_V1, parse_price_csv
from xray.modules.sources.files import drift, guard_archive, sniff
from xray.settings import get_settings

REF = get_settings().reference_dir
HEADER = ",".join(PRICE_CSV_V1)


def test_uzex_monitoring_csv_has_four_daily_series() -> None:
    parsed = uzex.parse_monitoring_csv((REF / "uzex-shakar-2024.csv").read_bytes())
    assert not parsed.errors
    assert parsed.rows == len(parsed.prices) == 508
    series = {(p.entity_id, p.price_type) for p in parsed.prices}
    assert len(series) == 4
    assert {p.price_type for p in parsed.prices} == {"range_min", "range_max"}
    assert {p.unit for p in parsed.prices} == {"t"} and {p.freq for p in parsed.prices} == {"day"}
    assert {p.product_id for p in parsed.prices} == {"sugar"}
    assert all(p.real_identity and not p.owner_verified for p in parsed.prices)
    assert len({p.key for p in parsed.prices}) == 508
    assert all("contractid=" in (p.source_url or "") for p in parsed.prices)


def test_siat_zero_is_missing_and_unit_comes_from_metadata() -> None:
    parsed = public.parse_siat_csv((REF / "siat-3780-2026-11-16.csv").read_bytes())
    assert parsed.rows == 41
    assert len(parsed.prices) == 5481 and len(parsed.missing) == 1325
    assert all(p.price > 0 for p in parsed.prices)
    assert {p.freq for p in parsed.prices} == {"month"} and {p.price_type for p in parsed.prices} == {
        "average_market"
    }
    assert {p.unit for p in parsed.prices} <= {"t", "l", "pcs"}
    assert {p.entity_type for p in parsed.prices} == {"city_aggregate"}


def test_narxtahlil_districts_state_no_unit() -> None:
    parsed = public.parse_district_csv((REF / "tuman-kuzatuv.csv").read_bytes())
    assert len(parsed.prices) == 81
    assert {p.unit for p in parsed.prices} == {UNKNOWN_UNIT}
    assert {p.price_type for p in parsed.prices} == {"district_average"} and {
        p.freq for p in parsed.prices
    } == {"week"}
    assert all(p.obs_date.weekday() == 0 for p in parsed.prices)


def test_cbu_csv_rates() -> None:
    parsed = public.parse_cbu_csv((REF / "usd-iyul-2024.csv").read_bytes())
    assert [(f.factor_id, f.obs_date) for f in parsed.factors][:1] == [("usd_uzs", date(2024, 7, 8))]
    assert parsed.factors[0].value == Decimal("12603.72") and len(parsed.factors) == 3


def test_price_csv_example_and_unit_normalisation() -> None:
    parsed = parse_price_csv(
        (REF / "examples" / "price-observations-v1.csv").read_bytes(),
        "observed_authorized",
        date(2026, 12, 1),
    )
    assert not parsed.errors and len(parsed.prices) == 5
    sugar = parsed.prices[0]
    assert (sugar.unit, sugar.price) == ("t", Decimal("14900000"))  # 14 900 so‘m/kg = 14 900 000 so‘m/t
    assert sugar.real_identity and sugar.owner_verified
    flour = parsed.prices[-1]
    assert (flour.price_type, flour.quantity, flour.region_id) == (
        "listed",
        Decimal("12.5"),
        "toshkent_viloyati",
    )


def test_price_csv_rejects_records_with_line_numbers() -> None:
    rows = [
        HEADER,
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,a",  # line 2: valid
        "2026-13-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,b",  # line 3: bad date
        "2026-11-02,Do‘kon,,unobtainium,1 kg,kg,retail_shelf,14900,,,c",  # line 4: unknown product
        "2026-11-02,Do‘kon,,sugar,1 kg,pud,retail_shelf,14900,,,d",  # line 5: unit
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,-5,,,e",  # line 6: price
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,simulated,14900,,,f",  # line 7: simulated in an observed file
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,a",  # line 8: duplicate source_row
        "2026-12-30,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,g",  # line 9: after the receipt date
    ]
    parsed = parse_price_csv("\n".join(rows).encode(), "observed_authorized", date(2026, 12, 1))
    assert len(parsed.prices) == 1
    assert sorted({e.line for e in parsed.errors}) == [3, 4, 5, 6, 7, 8, 9]
    assert all(e.code for e in parsed.errors)


def test_price_csv_rejects_a_changed_header() -> None:
    parsed = parse_price_csv(b"date,entity,price\n2026-11-02,a,1\n", "observed_authorized", date(2026, 12, 1))
    assert not parsed.prices and parsed.errors[0].code == "header" and parsed.errors[0].line == 1


def test_split_seller_and_units() -> None:
    assert split_seller("Сахар ТС-2, ООО «ANGREN SHAKAR»")[1].endswith("ANGREN SHAKAR»")
    assert price_per_normalized_unit(Decimal("14900"), "kg") == (Decimal("14900000"), "t")
    assert price_per_normalized_unit(Decimal("9000"), "l") == (Decimal("9000"), "l")


def test_header_drift() -> None:
    d = drift(["a", "c", "x"], ["a", "b", "c"])
    assert d.missing == ["b"] and d.unexpected == ["x"] and d.blocking
    assert not drift(["a", "b", "c"], ["a", "b", "c"]).any


def test_sniff_and_archive_guards() -> None:
    assert sniff(b"a,b\n1,2\n") == "csv"
    assert sniff(b"<html><table></table></html>") == "html"
    assert sniff(b'{"a": 1}') == "json"
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 5_000_000)
    with pytest.raises(UnprocessableData) as exc:
        guard_archive(bomb.getvalue())
    assert exc.value.code.startswith("archive")
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as z:
        z.writestr("inner.zip", b"PK\x03\x04")
    with pytest.raises(UnprocessableData):
        guard_archive(nested.getvalue())


def test_parse_decimal_accepts_only_explicit_formats() -> None:
    from decimal import Decimal

    from xray.modules.sources.adapters.common import parse_decimal

    assert parse_decimal("12 300 000,00") == Decimal("12300000.00")
    assert parse_decimal("12300000.00 сум") == Decimal("12300000.00")
    assert parse_decimal("12\xa0860\xa0000") == Decimal("12860000")
    for text in ("12860000–13000000", "12 860 000 (1)", "1e5", "٣٤٥", "12,860,000", "1.2.3", "", "12 34"):
        with pytest.raises(ValueError):
            parse_decimal(text)


def test_synthetic_upload_ids_are_codes_not_names() -> None:
    from datetime import date

    from xray.modules.sources.adapters.price_csv import parse_price_csv

    body = (
        "date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row\n"
        "2026-11-02,Olmazor savdo MChJ,Olmazor Holding,sugar,1 kg,kg,retail_shelf,14900,,,a\n"
    ).encode()
    parsed = parse_price_csv(body, "synthetic_evaluation", date(2026, 11, 3))
    record = parsed.prices[0]
    assert record.entity_id == record.entity_label and record.entity_id.startswith("E-")
    assert (
        record.owner_id is not None and record.owner_id.startswith("O-") and "Olmazor" not in record.owner_id
    )

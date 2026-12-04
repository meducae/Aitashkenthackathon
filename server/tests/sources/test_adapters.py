"""Adapters over the committed reference files (no database, no network), the CSV v1 contract and upload guards."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from xray.core.errors import UnprocessableData
from xray.modules.sources.adapters import public, uzex
from xray.modules.sources.adapters.common import (
    UNKNOWN_UNIT,
    entity_key,
    price_per_normalized_unit,
    product_for_name,
    product_key,
    spec_key_text,
    split_seller,
)
from xray.modules.sources.adapters.price_csv import PRICE_CSV_V1, parse_price_csv
from xray.modules.sources.files import drift, guard_archive, sniff
from xray.settings import get_settings

REF = get_settings().reference_dir
FIXTURES = Path(__file__).parent / "fixtures"
HEADER = ",".join(PRICE_CSV_V1)


def test_uzex_monitoring_csv_has_four_daily_series() -> None:
    """The synthetic monitoring fixture (fixtures/README.md): two sellers, a minimum and a maximum each."""
    parsed = uzex.parse_monitoring_csv((FIXTURES / "uzex-synthetic-monitoring.csv").read_bytes())
    assert not parsed.errors
    assert parsed.rows == len(parsed.prices) == 58
    series = {(p.entity_id, p.price_type) for p in parsed.prices}
    assert len(series) == 4
    assert {p.price_type for p in parsed.prices} == {"range_min", "range_max"}
    # the copy states the unit ('birlik') and the lot ('lot', 1): per-tonne prices
    assert {p.unit for p in parsed.prices} == {"t"} and {p.freq for p in parsed.prices} == {"day"}
    # without the lot column the same rows stay lot prices under their own contracts: no lot is assumed
    text = (FIXTURES / "uzex-synthetic-monitoring.csv").read_text(encoding="utf-8-sig")
    no_lot = "\n".join(line.rsplit(",", 1)[0] for line in text.splitlines()).encode()
    unlisted = uzex.parse_monitoring_csv(no_lot)
    assert {p.unit for p in unlisted.prices} == {UNKNOWN_UNIT}
    assert {p.price for p in unlisted.prices if p.key == ("900101", "2026-10-16", "range_min")} == {
        Decimal("12126000.00")
    }
    # the listing's unit and lot, where it has the contract, apply to the copy as well
    listed = {"900101": uzex.ContractInfo("900101", "", "тонна", "ro‘yxat", Decimal(1))}
    with_listing = uzex.parse_monitoring_csv(no_lot, contracts=listed)
    assert {p.unit for p in with_listing.prices if p.key[0] == "900101"} == {"t"}
    assert {p.unit for p in with_listing.prices if p.key[0] == "900102"} == {UNKNOWN_UNIT}
    assert {p.product_id for p in parsed.prices} == {"sugar"}
    assert all(p.real_identity and not p.owner_verified for p in parsed.prices)
    assert len({p.key for p in parsed.prices}) == 58
    assert all("contractid=" in (p.source_url or "") for p in parsed.prices)
    assert {p.entity_label for p in parsed.prices} == {"S-01 (sintetik)", "S-02 (sintetik)"}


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


def test_price_csv_conflicting_prices_reject_every_row_of_the_key() -> None:
    """Parity with surveillance's verify-upload: one key with different prices rejects all its rows, the first
    included ("Zid narx"); the same price again is an exact duplicate, of which only the later row is rejected."""
    rows = [
        HEADER,
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,",  # 2: conflicts with 4 and 6
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900.00,,,",  # 3: the same price as 2 -> duplicate
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,15100,,,",  # 4
        "2026-11-02,Do‘kon,,sugar,5 kg,kg,retail_shelf,15100,,,",  # 5: another spec, another key: kept
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,15300,,,",  # 6
        "2026-11-03,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,",  # 7: another day: kept
    ]
    parsed = parse_price_csv("\n".join(rows).encode(), "observed_authorized", date(2026, 12, 1))
    assert sorted(p.line for p in parsed.prices) == [5, 7]
    assert [(e.line, e.code) for e in parsed.errors] == [
        (2, "conflicting_price"), (3, "invalid_row"), (4, "conflicting_price"), (6, "conflicting_price"),
    ]  # fmt: skip
    by_line = {e.line: e.message for e in parsed.errors}
    assert by_line[2] == "Zid narx: 4, 6-qatorlar bilan bir kalit, narxlar farq qiladi"
    assert by_line[4] == "Zid narx: 2, 6-qatorlar bilan bir kalit, narxlar farq qiladi"
    assert "2-qatorda bor" in by_line[3]
    two = parse_price_csv("\n".join(rows[:2] + rows[3:4]).encode(), "observed_authorized", date(2026, 12, 1))
    assert [e.message for e in two.errors][0] == "Zid narx: 3-qator bilan bir kalit, narxlar farq qiladi"


def test_price_csv_rejects_control_characters_and_keeps_line_numbers() -> None:
    rows = [
        HEADER,
        "2026-11-02,Do‘kon\x00,,sugar,1 kg,kg,retail_shelf,14900,,,",  # 2: NUL in entity
        '2026-11-02,"Do‘kon\nikki",,sugar,1 kg,kg,retail_shelf,14901,,,',  # 3-4: a line break inside a cell
        "2026-11-02,Do‘kon,,sugar,1\tkg,kg,retail_shelf,14902,,,",  # 5: a tab is allowed
        "2026-11-02,Do‘kon,,sugar,1 kg\x1b,kg,retail_shelf,14903,,,",  # 6: ESC in spec
    ]
    parsed = parse_price_csv("\n".join(rows).encode(), "observed_authorized", date(2026, 12, 1))
    assert [(e.line, e.code) for e in parsed.errors] == [
        (2, "invalid_text"),
        (3, "invalid_text"),
        (6, "invalid_text"),
    ]
    assert "U+0000" in parsed.errors[0].message and "U+000A" in parsed.errors[1].message
    assert [p.line for p in parsed.prices] == [5]  # the line where the row starts, as lineage reads it


def test_price_csv_v1_1_events_need_a_note_and_its_source() -> None:
    header = HEADER + ",omil_turi,omil_izohi,omil_manbasi"
    rows = [
        header,
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,,aksiya,Hafta oxiri chegirmasi,do‘kon e’loni 02.11",
        "2026-11-03,Do‘kon,,sugar,1 kg,kg,retail_shelf,15900,,,,aksiya,Chegirma tugadi,",  # no source: dropped
        "2026-11-04,Do‘kon,,sugar,1 kg,kg,retail_shelf,15900,,,,,,",  # no event
        "2026-11-05,Do‘kon,,sugar,1 kg,kg,retail_shelf,15900,,,",  # too few columns for v1.1
    ]
    parsed = parse_price_csv("\n".join(rows).encode(), "observed_authorized", date(2026, 12, 1))
    assert [(e.line, e.code) for e in parsed.errors] == [(5, "row_width")]
    first, second, third = parsed.prices
    assert (first.event_type, first.event_note, first.event_source) == (
        "aksiya", "Hafta oxiri chegirmasi", "do‘kon e’loni 02.11",
    )  # fmt: skip
    assert second.event_type is second.event_note is second.event_source is None and third.event_note is None
    assert parsed.meta["events_without_source"] == "1"
    partial = parse_price_csv((HEADER + ",omil_turi\n").encode(), "observed_authorized", date(2026, 12, 1))
    assert partial.errors[0].code == "header"


def test_split_seller_never_splits_at_a_decimal_comma_or_inside_brackets() -> None:
    """2026-12-03: «2% азота) Ф/х "Турон"» and «5 H CHINA ENERGY ...» were read as sellers, split at the decimal comma
    of 46,2% and 42,5. A comma inside brackets or between digits never separates a seller; the seller is then unknown."""
    urea = 'Карбамид марка Б (в 50кг мешках, состав не меньше 46,2% азота) Ф/х "Турон"'
    assert split_seller(urea) == (urea, "")
    cement = (
        "Композиционный портландцемент ЦЕМ II/B-K 42,5 H CHINA ENERGY INTERNATIONAL GROUP SAMARKAND CEMENT"
    )
    assert split_seller(cement) == (cement, "")
    # a separating comma after the brackets still works
    assert split_seller("Карбамид (46,2% азота), Ф/х Турон") == ("Карбамид (46,2% азота)", "Ф/х Турон")


def test_split_seller_and_units() -> None:
    assert split_seller("Сахар ТС-2, ООО «ANGREN SHAKAR»")[1].endswith("ANGREN SHAKAR»")
    # a legal form after the name (uzex.uz monitoring pages of 2026-12-03): the name before it, never the bare form
    urea = 'Карбамид Б маркали (50кг ли копда, азот микдори 46,2% дан кам булмаган) , "Navoiyazot" AJ'
    assert split_seller(urea) == (
        "Карбамид Б маркали (50кг ли копда, азот микдори 46,2% дан кам булмаган)",
        '"Navoiyazot" AJ',
    )
    assert split_seller("Пшеница 3-класс «DAFNA IFORI» МЧЖ") == ("Пшеница 3-класс", "«DAFNA IFORI» МЧЖ")
    assert split_seller("Портландцемент белый марки ПЦБ I - 1500 JIZZAKH CEMENT PLANT MCHJ") == (
        "Портландцемент белый марки ПЦБ I - 1500",
        "JIZZAKH CEMENT PLANT MCHJ",
    )
    assert split_seller("N15% P15% K15% S6% Mg0.1% Indorama Kokand Fertilizers and Chemicals AJ")[1] == (
        "Indorama Kokand Fertilizers and Chemicals AJ"
    )
    assert entity_key('"Navoiyazot" AJ') == entity_key('АО "Navoiyazot"') == "NAVOIYAZOT"
    # grades stay in the specification; text after the form is not the seller
    assert split_seller("Цемент M400 Kizilkum AJ") == ("Цемент M400", "Kizilkum AJ")
    assert split_seller("Карбамид GOST 2081 Navoiyazot AJ") == ("Карбамид GOST 2081", "Navoiyazot AJ")
    assert split_seller("Масло KOGON YOG-EKSTRAKSIYA AJ (тип сделки-Форвард)") == (
        "Масло (тип сделки-Форвард)",
        "KOGON YOG-EKSTRAKSIYA AJ",
    )
    assert split_seller("Лист марка стали СТ3ПС СП, ЧП Mehri Baraka Qurilish") == (
        "Лист марка стали СТ3ПС СП",
        "ЧП Mehri Baraka Qurilish",
    )
    # unknown rather than guessed: a Cyrillic name before the form, or nothing of the specification left
    assert split_seller("Бетон (7,5) М 300 Мега Лидер МЧЖ") == ("Бетон (7,5) М 300 Мега Лидер", "")
    assert split_seller("AVTOBENZIN AI-80 NEFTGAZ MCHJ") == ("AVTOBENZIN AI-80", "NEFTGAZ MCHJ")
    assert split_seller("AVTOBENZIN NEFTGAZ MCHJ") == ("AVTOBENZIN NEFTGAZ", "")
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
        b"date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row\n"
        b"2026-11-02,Olmazor savdo MChJ,Olmazor Holding,sugar,1 kg,kg,retail_shelf,14900,,,a\n"
    )
    parsed = parse_price_csv(body, "synthetic_evaluation", date(2026, 11, 3))
    record = parsed.prices[0]
    assert record.entity_id == record.entity_label and record.entity_id.startswith("E-")
    assert (
        record.owner_id is not None and record.owner_id.startswith("O-") and "Olmazor" not in record.owner_id
    )


# ------------------------------------------------------------------------------------------- narx.stat.uz weekly
def test_narxstat_weekly_rows_keep_level_unit_region_and_exact_value() -> None:
    """Excerpt of the user's 25.11.2026 file (tests/sources/fixtures/README.md): excerpt line 7 is line 4515 there."""
    parsed = public.parse_narxstat_csv((FIXTURES / "narxstat-2026-11-25-excerpt.csv").read_bytes())
    assert not parsed.errors and parsed.rows == len(parsed.prices) == 8
    assert parsed.encoding == "utf-8-sig"
    by_line = {p.line: p for p in parsed.prices}
    sugar = by_line[7]
    assert (sugar.product_id, sugar.raw_value, sugar.unit) == ("sugar", "12916.666666666666", "t")
    assert (
        sugar.price == Decimal("12916.666666666666") * 1000
    )  # per kg as published -> per t, nothing rounded
    assert (sugar.entity_id, sugar.entity_type, sugar.price_type) == (
        "narxstat:1726290", "district_aggregate", "district_average",
    )  # fmt: skip
    assert (sugar.region_id, sugar.district, sugar.entity_label) == (
        "toshkent_shahri", "Yashnobod tumani", "Yashnobod tumani",
    )  # fmt: skip
    assert (
        sugar.obs_date == date(2026, 11, 23) and sugar.freq == "week"
    )  # the Monday; the Wednesday is in notes
    assert sugar.notes["published_date"] == "2026-11-25" and sugar.published_unit == "so‘m/kg"
    region = by_line[6]
    assert (region.entity_id, region.entity_type, region.price_type, region.district) == (
        "narxstat:1726", "region_aggregate", "average_market", None,
    )  # fmt: skip
    assert region.entity_label == "Toshkent shahri (o‘rtacha)" and region.series_id != sugar.series_id
    eggs = by_line[5]
    assert (eggs.unit, eggs.region_id) == ("pcs", "andijon")
    assert eggs.price == Decimal("12929.890872718253") / 10  # "10 dona": the price of one egg
    assert (by_line[8].unit, by_line[9].unit, by_line[9].product_id) == ("l", "m3", "methane")
    assert by_line[2].price == Decimal("18562500")  # 18 562.5 so‘m/kg exactly, as the file has it
    # Not the 716 list's goods: bread from first-grade flour and fresh milk keep their own products.
    assert (by_line[3].product_id, by_line[4].product_id) == ("bread", "milk_fresh")


def test_narxstat_weekly_change_is_computed_from_the_stored_values() -> None:
    """Yashnobod sugar: 13 000 on 18.11, 12 916.666… on 25.11, a change of −83.33 so‘m/kg (−83 at whole so‘m)."""
    weeks = [
        public.parse_narxstat_csv((FIXTURES / f"narxstat-2026-11-{d}-excerpt.csv").read_bytes())
        for d in (18, 25)
    ]
    before, after = (next(p for p in w.prices if p.series_id == "narxstat:1726290:174") for w in weeks)
    assert (before.obs_date, after.obs_date) == (date(2026, 11, 16), date(2026, 11, 23))
    change_per_kg = (after.price - before.price) / 1000
    assert change_per_kg.quantize(Decimal("0.01")) == Decimal("-83.33")
    assert change_per_kg.quantize(Decimal("1")) == Decimal("-83")


def test_narxstat_weekly_refuses_what_it_cannot_vouch_for() -> None:
    data = (FIXTURES / "narxstat-2026-11-25-excerpt.csv").read_bytes()
    header, *rows = data.decode("utf-8-sig").split("\r\n")
    wrong = public.parse_narxstat_csv(("\r\n".join([header.replace("narx_som", "narx"), *rows])).encode())
    assert [e.code for e in wrong.errors] == ["header"] and not wrong.prices
    edited = [
        rows[0].replace(";Guruch;", ";Guruch (import);"),  # a code whose published name changed
        rows[4].replace(";kg;", ";qop;"),  # a unit the adapter does not know
        rows[6].replace(";Toshkent shahri;", ";Nomaʼlum;"),
        rows[1].replace(";tuman;", ";mahalla;"),
        rows[2].replace(";11800", ";0"),
        rows[3].rsplit(";", 1)[0],  # a truncated row: one field short
        rows[5] + ";izoh",  # one field too many: the columns would be misread
        rows[7].replace(";5849.8", ";5 849,8 – 5 900"),  # a range, not a price
    ]
    parsed = public.parse_narxstat_csv(("\r\n".join([header, *edited])).encode())
    assert [(e.line, e.code) for e in parsed.errors] == [
        (2, "product_name_changed"), (3, "unknown_unit"), (4, "unknown_region"), (5, "unknown_level"),
        (6, "non_positive_price"), (7, "invalid_record"), (8, "invalid_record"), (9, "invalid_record"),
    ]  # fmt: skip
    assert (
        parsed.rows == 8 and parsed.prices == []
    )  # every rejected row is left out, none stored half-understood
    assert "10 ta maydon" in parsed.errors[5].message and "12 ta maydon" in parsed.errors[6].message


def test_diesel_engine_oil_is_not_diesel_fuel() -> None:
    """uzex.uz weekly quotes list "Dizel moyi …" (engine oil) next to "Dizel yoqilg‘isi …"; only the fuel is diesel."""
    for name in ("Dizel moyi M10 G2K bochkalarda 205l (dona)", "Dizel moyi M14B2 kanistrlarda 20 l (litr)"):
        assert product_for_name(name) is None
    for name in ("Dizel yoqilg'isi EVRO EKO К-4 (litr)", "Dizel yoqilg‘isi", "Dizel yo‘ilg‘isi EVRO L-K-4",
                 "Дизельное топливо ЕВРО"):  # fmt: skip
        assert product_for_name(name) == "diesel"


def test_price_csv_one_seller_in_two_regions_is_two_observations() -> None:
    """xray-surveillance's case: the same seller, product and day in two regions are separate observations."""
    rows = [
        HEADER,
        "2026-11-02,Sut Savdo,,milk_packaged,2.5 %,l,retail_shelf,10000,,Toshkent shahri,",
        "2026-11-02,Sut Savdo,,milk_packaged,2.5 %,l,retail_shelf,14000,,Samarqand,",
        "2026-11-02,Sut Savdo,,milk_packaged,2.5 %,l,retail_shelf,14500,,Samarqand,",  # same region: a conflict
        "2026-11-03,Sut Savdo,,milk_packaged,2.5 %,l,retail_shelf,10100,,,",  # no region: key as before
    ]
    parsed = parse_price_csv("\n".join(rows).encode(), "observed_authorized", date(2026, 12, 1))
    assert [(e.line, e.code) for e in parsed.errors] == [(3, "conflicting_price"), (4, "conflicting_price")]
    assert [(r.line, r.region_id) for r in parsed.prices] == [(2, "toshkent_shahri"), (5, None)]
    assert parsed.prices[0].key[-1] == "toshkent_shahri" and len(parsed.prices[1].key) == 6


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Bug‘doy uni 2 nаv", "Bug‘doy uni2 nаv"),  # uzex.uz until 26.10 / from 02.11 (Cyrillic "а" in "nаv")
        ("Bug‘doy uni vitaminli 1 nav", "Bug‘doy univitaminli 1 nav"),
        ("Bug‘doy uni vitaminli 1 nav (Forvard)", "Bug‘doy univitaminli 1 nav (Forvard)"),
    ],
)
def test_weekly_quote_respacing_keeps_one_product_key(before: str, after: str) -> None:
    """D1 (xray-review): a cosmetic respacing of a quoted name at uzex.uz must not split the series."""
    page = (FIXTURES / "weekly_quotes_sintetik.html").read_bytes()
    records = []
    for name in (before, after):
        parsed = uzex.parse_weekly_quotes_html(page.replace(b"Shakar (TS-2 toifali)", name.encode()), None)
        [r] = [p for p in parsed.prices if p.spec_label == name]
        records.append(r)
    old, new = records
    assert old.product_id == new.product_id == "flour"
    assert (old.spec_key, old.series_id, old.key[1]) == (new.spec_key, new.series_id, new.key[1])
    assert product_key(old.product_id, old.spec_key, old.unit) == product_key(
        new.product_id, new.spec_key, new.unit
    )
    assert (old.spec_label, new.spec_label) == (before, after)  # the verbatim text stays the label


def test_spec_key_keeps_decimals_and_distinct_specs_apart() -> None:
    assert spec_key_text("Sut 2,5 %") == spec_key_text("Sut 2.5%") != spec_key_text("Sut 25 %")
    assert spec_key_text("Портландцемент PS II/A-O 42,5H") == spec_key_text("Portlandsement PS II/A-O 42.5 H")
    assert spec_key_text("Bug‘doy uni 1 nav") != spec_key_text("Bug‘doy uni 2 nav")

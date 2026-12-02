"""SIAT 3780 (monthly Tashkent market averages), narxtahlil.uz district averages and CBU USD/UZS rates."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from xray.modules.sources.adapters.common import (
    UNKNOWN_UNIT,
    FactorRecord,
    Parsed,
    PriceRecord,
    RecordError,
    parse_decimal,
    price_per_normalized_unit,
    spec_text,
)

# ------------------------------------------------------------------------------------------------------- SIAT 3780
# SIAT codes -> analytical products. The codes are taken verbatim from the file (their zero padding varies).
SIAT_PRODUCTS: dict[str, str] = {
    "001": "rice", "003": "barley", "0004": "wheat", "005": "corn", "006": "bran", "0008": "meal", "009": "husk",
    "010": "feed", "011": "flour", "0012": "flour", "013": "bread", "017": "beef", "0020": "mutton",
    "022": "poultry", "026": "fish", "027": "milk_fresh", "034": "eggs", "035": "cottonseed_oil",
    "0036": "sunflower_oil", "037": "butter", "039": "lemons", "0040": "apples", "041": "pears", "049": "grapes",
    "0050": "watermelon", "0051": "melon", "053": "raisins", "055": "cabbage", "057": "cucumbers",
    "058": "tomatoes", "059": "eggplant", "0060": "bell_pepper", "061": "pumpkin", "063": "carrots",
    "065": "garlic", "066": "onions", "069": "potatoes", "0070": "beans", "071": "peas", "0072": "mung_beans",
    "073": "sugar",
}  # fmt: skip
_MONTH = re.compile(r"^(\d{4})-M(\d{2})$")
# The dataset's metadata states 'O‘lchov birligi: 1 kg so‘mda'; an item whose name states its own unit uses that.
_SIAT_ITEM_UNIT = (
    (re.compile(r"\(1 litr\)"), "литр", Decimal(1), "so‘m (1 litr)"),
    (re.compile(r"\(10 dona\)"), "штука", Decimal(10), "so‘m (10 dona)"),
)


def parse_siat_csv(data: bytes, url: str | None = None) -> Parsed:
    text = data.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    out = Parsed(
        columns=header, encoding="utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8", rows=0
    )
    months = [
        (i, date(int(m.group(1)), int(m.group(2)), 1)) for i, c in enumerate(header) if (m := _MONTH.match(c))
    ]
    try:
        code_i, uz_i, ru_i = (
            header.index("Code"),
            header.index("Klassifikator"),
            header.index("Klassifikator_ru"),
        )
    except ValueError:
        out.errors.append(RecordError(None, "missing_columns", "Code/Klassifikator ustunlari yo‘q"))
        return out
    for row in reader:
        line = reader.line_num  # the file's own line number (header = 1), as lineage reads it
        out.rows += 1
        if len(row) != len(header):
            out.errors.append(RecordError(line, "row_width", f"{len(row)} ustun, kutilgan {len(header)}"))
            continue
        code, name = row[code_i].strip(), row[uz_i].strip()
        published, per, label = "килограмм", Decimal(1), "so‘m/kg"
        for pattern, unit_raw, count, unit_label_text in _SIAT_ITEM_UNIT:
            if pattern.search(name):
                published, per, label = unit_raw, count, unit_label_text
        product_id = SIAT_PRODUCTS.get(code)
        for i, period in months:
            raw = row[i].strip()
            try:
                value = parse_decimal(raw) if raw else Decimal(0)
            except ValueError:
                out.errors.append(RecordError(line, "invalid_value", f"{header[i]}: {raw!r}"))
                continue
            if value == 0:  # an empty or zero cell (any spelling) is a missing value here, never a price
                out.missing.append((f"siat_3780:{code}", period, raw, line))
                continue
            if value < 0:
                out.errors.append(RecordError(line, "negative_value", f"{header[i]}: {raw}"))
                continue
            price, unit = price_per_normalized_unit(value, published, per)
            out.prices.append(
                PriceRecord(
                    line=line,
                    obs_date=period,
                    freq="month",
                    entity_id="TOSHKENT-SHAHRI-BOZORLAR",
                    entity_label="Toshkent shahri bozorlari (o‘rtacha)",
                    entity_type="city_aggregate",
                    real_identity=False,
                    product_id=product_id,
                    product_name=name,
                    spec_label=name,
                    spec_key=f"siat {code} {spec_text(name)}",
                    unit=unit,
                    price_type="average_market",
                    price=price,
                    raw_value=raw,
                    published_unit=label,
                    market_type="retail",
                    series_id=f"siat_3780:{code}",
                    region_id="toshkent_shahri",
                    source_url=url,
                    key=(code, period.isoformat()),
                    notes={"name_ru": row[ru_i].strip()},
                )
            )
    out.meta["months"] = str(len(months))
    return out


# ------------------------------------------------------------------------------------------ narxtahlil districts
NARXTAHLIL_PRODUCTS: dict[str, tuple[str, str]] = {
    "Ун (олий нав)": ("flour", "oliy nav"),
    "Ун (1-нав)": ("flour", "1-nav"),
    "Гуруч": ("rice", ""),
    "Кунгабоқар ёғи": ("sunflower_oil", ""),
    "Мол гўшти": ("beef", ""),
    "Товуқ гўшти": ("poultry", ""),
    "Пахта ёғи": ("cottonseed_oil", ""),
    "Шакар": ("sugar", ""),
    "Тухум": ("eggs", ""),
}


def parse_district_csv(data: bytes) -> Parsed:
    """The stored weekly district file. The source states no unit, so prices keep the unit 'unknown'."""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    out = Parsed(columns=list(reader.fieldnames or []), encoding="utf-8", rows=0)
    for row in reader:
        line = reader.line_num  # the file's own line number (header = 1), as lineage reads it
        out.rows += 1
        try:
            published_day = date.fromisoformat(row["sana"])
            value = parse_decimal(row["qiymat"])
        except (KeyError, ValueError) as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc), ",".join(row.values())[:200]))
            continue
        if value <= 0:
            out.errors.append(RecordError(line, "non_positive_price", row["qiymat"]))
            continue
        district = row["tuman"].strip()
        mapped = NARXTAHLIL_PRODUCTS.get(row["manba_ustuni"].strip())
        monday = published_day - timedelta(days=published_day.weekday())
        out.prices.append(
            PriceRecord(
                line=line,
                obs_date=monday,
                freq="week",
                entity_id=f"TOSHKENT-{spec_text(district).upper().replace(' ', '-')}",
                entity_label=f"{district} tumani (o‘rtacha)",
                entity_type="district_aggregate",
                real_identity=False,
                product_id=mapped[0] if mapped else None,
                product_name=row["mahsulot"],
                spec_label=f"{row['mahsulot']} ({row['manba_ustuni']})",
                spec_key=f"narxtahlil {mapped[1] if mapped else spec_text(row['manba_ustuni'])}".strip(),
                unit=UNKNOWN_UNIT,
                price_type="district_average",
                price=value,
                raw_value=row["qiymat"],
                published_unit="ko‘rsatilmagan",
                market_type="retail",
                series_id=f"narxtahlil:{spec_text(district)}:{spec_text(row['manba_ustuni'])}",
                region_id="toshkent_shahri",
                district=district,
                source_url=row.get("manba"),
                key=(district, row["manba_ustuni"].strip(), monday.isoformat()),
                notes={"published_date": row["sana"]},
            )
        )
    return out


# ----------------------------------------------------------------------------------------------------- CBU rates
def parse_cbu_csv(data: bytes) -> Parsed:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    out = Parsed(columns=list(reader.fieldnames or []), encoding="utf-8", rows=0)
    for row in reader:
        line = reader.line_num  # the file's own line number (header = 1), as lineage reads it
        out.rows += 1
        try:
            day = datetime.strptime(row["amal_sanasi"], "%d.%m.%Y").date()  # noqa: DTZ007
            value = parse_decimal(row["usd_uzs"])
        except (KeyError, ValueError) as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc)))
            continue
        if value <= 0:
            out.errors.append(RecordError(line, "non_positive_rate", row["usd_uzs"]))
            continue
        out.factors.append(FactorRecord(line, "usd_uzs", day, value, "UZS per USD", row.get("manba")))
    return out


def parse_cbu_json(data: bytes, url: str | None = None) -> Parsed:
    """cbu.uz/uz/arkhiv-kursov-valyut/json/USD/YYYY-MM-DD/: a list with one object {Ccy, Rate, Nominal, Date}."""
    out = Parsed(columns=[], encoding="utf-8", rows=0)
    try:
        items = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        out.errors.append(RecordError(None, "invalid_json", str(exc)[:200]))
        return out
    if isinstance(items, dict):
        items = [items]
    if items and isinstance(items[0], dict):
        out.columns = list(items[0].keys())  # as published
    for line, item in enumerate(items, start=1):
        out.rows += 1
        try:
            if item["Ccy"] != "USD":
                continue
            day = datetime.strptime(item["Date"], "%d.%m.%Y").date()  # noqa: DTZ007
            value = parse_decimal(str(item["Rate"])) / Decimal(str(item.get("Nominal", "1")))
        except (KeyError, TypeError, ValueError, InvalidOperation, ZeroDivisionError) as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc)[:200]))
            continue
        out.factors.append(FactorRecord(line, "usd_uzs", day, value, "UZS per USD", url))
    return out

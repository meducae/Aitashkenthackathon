"""SIAT 3780 (monthly Tashkent market averages), narxtahlil.uz district averages and CBU USD/UZS rates."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from xray.modules.sources import regions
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
                    source_column=header[i],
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
                source_text=row["manba_ustuni"].strip(),
                source_column=row["manba_ustuni"].strip(),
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


# ------------------------------------------------------------------------------------------- narx.stat.uz weekly
NARXSTAT_URL = "https://narx.stat.uz/data"
NARXSTAT_HEADER = (
    "sana", "mahsulot_kodi", "mahsulot", "birlik", "toifa", "daraja", "saoto", "hudud", "viloyat_saoto", "viloyat",
    "narx_som",
)  # fmt: skip
# narx.stat.uz product code -> (catalog product, the name the file publishes for it). A row maps only when both agree,
# so a reused code never lands on the wrong product; it stays in ref.* as published instead. "1-navli bug'doy unidan
# non" is bread from first-grade flour, not the 716 list's "qolipli non"; "Yangi sog'ilgan sut" is fresh milk, not
# packaged milk: their 716 links are labelled needs_review (regulatory.documents.MAPPINGS), never equated.
NARXSTAT_PRODUCTS: dict[str, tuple[str, str]] = {
    "100": ("rice", "Guruch"), "114": ("bread", "1-navli bug'doy unidan non"), "1180": ("beef", "Mol go'shti"),
    "120": ("mutton", "Qo'y go'shti"), "1220": ("poultry", "Tovuq go'shti"), "1250": ("fish", "Turli baliqlar"),
    "127": ("milk_fresh", "Yangi sog'ilgan sut"), "1301": ("cottonseed_oil", "Paxta yog'i, 1 litr"),
    "1302": ("sunflower_oil", "Kungaboqar yog'i, 1 litr"), "135": ("eggs", "Tuxum, 10 donasi"),
    "138": ("butter", "Sariyog'"), "140": ("lemons", "Limon"), "141": ("apples", "Olma"), "142": ("pears", "Nok"),
    "150": ("grapes", "Uzum"), "156": ("cabbage", "Karam"), "158": ("cucumbers", "Bodring"),
    "159": ("tomatoes", "Pomidor"), "160": ("eggplant", "Baqlajon"), "161": ("bell_pepper", "Bulg'or qalampiri"),
    "164": ("carrots", "Sabzi"), "166": ("garlic", "Sarimsoq"), "167": ("onions", "Piyoz"),
    "170": ("potatoes", "Kartoshka"), "171": ("beans", "Loviya"), "172": ("peas", "No'xat"), "173": ("mung_beans", "Mosh"),
    "174": ("sugar", "Shakar"), "4001": ("flour", "Oliy navli bug'doy uni"),
    "4002": ("flour", "Birinchi navli bug'doy uni"), "900000": ("gasoline", "AI-91"), "900001": ("gasoline", "AI-92"),
    "900002": ("gasoline", "AI-95"), "900003": ("gasoline", "AI-100"), "900006": ("gasoline", "AI-98"),
    "900004": ("methane", "Metan"), "900005": ("lpg", "Propan"),
}  # fmt: skip
# 'birlik' as published -> (catalog unit, how many of it the price is for).
NARXSTAT_UNITS: dict[str, tuple[str, Decimal]] = {
    "kg": ("килограмм", Decimal(1)),
    "litr": ("литр", Decimal(1)),
    "m³": ("куб.метр", Decimal(1)),
    "10 dona": ("штука", Decimal(10)),
}
# daraja -> (entity_type, price_type). region_aggregate (contract 2.4.0) is an aggregate type for detectors and the
# observations API alike (screening/stats/obs_series.py, observations/service.py): a statistical average, never a seller.
NARXSTAT_LEVELS = {
    "tuman": ("district_aggregate", "district_average"),
    "viloyat": ("region_aggregate", "average_market"),
}


def parse_narxstat_csv(data: bytes) -> Parsed:
    """A weekly "To‘liq narx to‘plami" file from narx.stat.uz/data. The site builds it from /api/, which robots.txt closes
    to bots, so a person downloads it in a browser. One row per product, week and territory: a region average (daraja
    'viloyat') or a district average ('tuman'); prices are statistical averages, never sellers. Units come from 'birlik'.
    The observation date is the Monday of the published week; the published day is kept in notes and ref.*."""
    text = data.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=";")
    out = Parsed(
        columns=list(reader.fieldnames or []),
        encoding="utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8",
        rows=0,
    )
    if tuple(out.columns) != NARXSTAT_HEADER:
        out.errors.append(
            RecordError(
                1, "header", "sarlavha narx.stat.uz haftalik fayliga mos emas", ";".join(out.columns)[:300]
            )
        )
        return out
    for row in reader:
        line = reader.line_num  # the file's own line number (header = 1), as lineage reads it
        out.rows += 1
        if (
            None in row or None in row.values()
        ):  # more or fewer fields than the header: columns would be misread
            fields = [v for v in row.values() if isinstance(v, str)] + [
                x for v in row.values() if isinstance(v, list) for x in v
            ]
            out.errors.append(
                RecordError(
                    line, "invalid_record", f"{len(fields)} ta maydon, sarlavhada 11", ";".join(fields)[:200]
                )
            )
            continue
        try:
            published = date.fromisoformat(row["sana"])
            value = parse_decimal(row["narx_som"])
        except ValueError as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc), ";".join(row.values())[:200]))
            continue
        level = NARXSTAT_LEVELS.get(row["daraja"])
        if level is None:
            out.errors.append(RecordError(line, "unknown_level", f"daraja {row['daraja']!r}"))
            continue
        if value <= 0:
            out.errors.append(RecordError(line, "non_positive_price", row["narx_som"]))
            continue
        # A row the adapter cannot vouch for is rejected with its reason, never stored half-understood: an unknown unit
        # is never assumed, an unknown region never guessed, and a code whose published name changed is never mapped.
        region_id = regions.resolve(row["viloyat"])
        if region_id is None:
            out.errors.append(RecordError(line, "unknown_region", f"viloyat {row['viloyat']!r}"))
            continue
        unit_spec = NARXSTAT_UNITS.get(row["birlik"])
        if unit_spec is None:
            out.errors.append(RecordError(line, "unknown_unit", f"birlik {row['birlik']!r}"))
            continue
        code = row["mahsulot_kodi"].strip()
        expected = NARXSTAT_PRODUCTS.get(code)
        if expected is not None and expected[1] != row["mahsulot"]:
            out.errors.append(
                RecordError(
                    line, "product_name_changed", f"{code}: {row['mahsulot']!r}, kutilgan {expected[1]!r}"
                )
            )
            continue
        product_id = (
            expected[0] if expected else None
        )  # a new code stays in ref.* as published until it is mapped
        price, unit = price_per_normalized_unit(value, *unit_spec)
        monday = published - timedelta(days=published.weekday())
        entity_type, price_type = level
        territory = row["saoto"].strip()
        is_district = row["daraja"] == "tuman"
        out.prices.append(
            PriceRecord(
                line=line,
                obs_date=monday,
                freq="week",
                entity_id=f"narxstat:{territory}",
                entity_label=row["hudud"] if is_district else f"{row['viloyat']} (o‘rtacha)",
                entity_type=entity_type,
                real_identity=False,
                product_id=product_id,
                product_name=row["mahsulot"],
                spec_label=row["mahsulot"],
                spec_key=f"narxstat {code}",
                unit=unit,
                price_type=price_type,
                price=price,
                raw_value=row["narx_som"],
                published_unit=f"so‘m/{row['birlik']}",
                market_type="retail",
                series_id=f"narxstat:{territory}:{code}",
                region_id=region_id,
                district=row["hudud"] if is_district else None,
                source_url=NARXSTAT_URL,
                soato=territory,
                source_column="narx_som",
                key=(territory, code, monday.isoformat()),  # one row per week: a republished week replaces it
                notes={"published_date": row["sana"], "level": row["daraja"], "category": row["toifa"]},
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

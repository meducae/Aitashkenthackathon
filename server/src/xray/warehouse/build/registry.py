"""The organizer registry (dataset uzex_registry_sample, class synthetic_evaluation) inside a snapshot.

Ported from the organizer's validated engine (`~/Desktop/UZEX(saralash)/uzex_engine/ingest/build.py` and
`ingest/quality.py`): raw CSV rows kept verbatim with file and line, contract attributes normalised in Python so an
unmapped spelling stops the build, exact decimal money, and the 26 class-A structural, referential, value and lifecycle
rules plus three class-C rules. Changes against the original, from the earlier attempt's notes:
  * USD rates are left-joined; rule F01 (class A) flags a USD deal without a rate for its date, and its UZS values use
    the nearest earlier rate of the same dataset so the row stays typed.
  * amount_uzs is rounded half-even to 2 decimals.
  * L07, L09 and U03 use the snapshot's last deal date instead of a fixed date.
  * Sellers and buyers are shown as codes: S-/B- + 8 hex of a keyed hash of the INN (XRAY_PSEUDONYM_KEY), so a code
    cannot be reversed by enumerating INNs and 14k participants get distinct codes; names stay only in raw.*.
  * The dataset's own (fictional) USD rates are used, never CBU's.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

from xray.modules.sources import products as catalog
from xray.modules.sources import regions
from xray.modules.sources.adapters.common import UNITS, product_key, unit_label
from xray.modules.sources.catalog import (
    REGISTRY_BROKERS,
    REGISTRY_CONTRACTS,
    REGISTRY_DEALS,
    REGISTRY_PARTICIPANTS,
    REGISTRY_RATES,
)
from xray.warehouse.aggregates import build_aggregates

DATASET = "uzex_registry_sample"
CLASS = "synthetic_evaluation"
SOURCE = "uzex_registry_sample"

RAW_TABLES = {
    "deals": ("raw.registry_deals", REGISTRY_DEALS),
    "contracts": ("raw.registry_contracts", REGISTRY_CONTRACTS),
    "participants": ("raw.registry_participants", REGISTRY_PARTICIPANTS),
    "brokers": ("raw.registry_brokers", REGISTRY_BROKERS),
    "usd_rates": ("raw.registry_usd_rates", REGISTRY_RATES),
}
STATUS = {
    "Новый": "new",
    "Не подписан": "unsigned",
    "Заключен": "concluded",
    "Ждёт оплату": "awaiting_payment",
    "Оплачен": "paid",
    "Исполнен": "executed",
    "Исполнен(Частично)": "partial",
    "Аннулирован(Не оплачен)": "annulled",
}
AUCTION = {"Английский аукцион": "english", "Обратный аукцион": "reverse", "Двусторонний аукцион": "double"}
AUCTION_LABELS = {
    "english": ("ingliz auksioni", "английский аукцион"),
    "reverse": ("teskari auksion", "обратный аукцион"),
    "double": ("ikki tomonlama auksion", "двусторонний аукцион"),
}
SEGMENT = {"Внутренний": "domestic", "Экспортный": "export"}
FORM = {"Спот": "spot", "Форвард": "forward", "Фьючерс": "futures"}
CURRENCY = {"Узбекский сум": "UZS", "Доллар США": "USD"}


@dataclass(frozen=True)
class RegistryFile:
    file_id: str
    kind: str
    path: Path
    name: str


def _q(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _s(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def load_raw(con: duckdb.DuckDBPyConnection, files: list[RegistryFile]) -> dict[str, int]:
    """raw.registry_*: every column verbatim as VARCHAR, plus _file_id, _line (1-based data line) and _row_sha256."""
    counts: dict[str, int] = {}
    for kind, (table, columns) in RAW_TABLES.items():
        group = sorted((f for f in files if f.kind == kind), key=lambda f: f.name)
        if not group:
            raise ValueError(f"registry file kind {kind} is missing")
        spec = "{" + ", ".join(f"{_s(c)}: 'VARCHAR'" for c in columns) + "}"
        selects = [
            f"""SELECT {", ".join(f"COALESCE({_q(c)}, '') AS {_q(c)}" for c in columns)},
                       {_s(f.file_id)} AS _file_id, row_number() OVER () AS _line
                FROM read_csv({_s(str(f.path))}, header=true, delim=',', quote='"', escape='"', auto_detect=false,
                              columns={spec}, strict_mode=true, parallel=false, null_padding=false)"""
            for f in group
        ]
        con.execute(f"CREATE TABLE {table} AS " + " UNION ALL ".join(selects))
        hash_expr = " || chr(31) || ".join(_q(c) for c in columns)
        con.execute(f"ALTER TABLE {table} ADD COLUMN _row_sha256 VARCHAR")
        con.execute(f"UPDATE {table} SET _row_sha256 = sha256({hash_expr})")
        counts[table] = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # type: ignore[index]
    return counts


def _mapping_table(con: duckdb.DuckDBPyConnection, name: str, mapping: dict[str, str]) -> None:
    con.execute(f"CREATE TEMP TABLE {name} (raw VARCHAR PRIMARY KEY, value VARCHAR NOT NULL)")
    con.executemany(f"INSERT INTO {name} VALUES (?, ?)", list(mapping.items()))


def _assert_mapped(con: duckdb.DuckDBPyConnection, sql: str, what: str) -> None:
    rows = con.execute(sql).fetchall()
    if rows:
        raise ValueError(f"unmapped {what}: {[r[0] for r in rows[:10]]}")


CODE_HEX = 8


def install_codes(con: duckdb.DuckDBPyConnection, key: bytes) -> None:
    """party_code(prefix, inn): the seller/buyer code. The key lives only in this build session (a DuckDB variable and a
    temporary macro), never in the snapshot file."""
    con.execute("SET VARIABLE xray_party_key = ?", [key.decode()])
    con.execute(
        "CREATE OR REPLACE TEMP MACRO party_code(prefix, inn) AS "
        f"prefix || substr(sha256(getvariable('xray_party_key') || inn), 1, {CODE_HEX})"
    )


def party_code(prefix: str, inn: str, key: bytes) -> str:
    """The same code as the build's party_code macro (lineage masks verbatim rows with it)."""
    return prefix + hashlib.sha256(key + inn.encode()).hexdigest()[:CODE_HEX]


def build_dimensions(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Mapping tables, norm.contracts, norm.participants, norm.brokers, norm.fx_rates and registry product keys."""
    _mapping_table(con, "map_status", STATUS)
    _mapping_table(con, "map_auction", AUCTION)
    _mapping_table(con, "map_segment", SEGMENT)
    _mapping_table(con, "map_form", FORM)
    _mapping_table(con, "map_currency", CURRENCY)
    con.execute(
        "CREATE TEMP TABLE map_unit (raw VARCHAR PRIMARY KEY, unit VARCHAR NOT NULL, factor DECIMAL(10,6) NOT NULL)"
    )
    con.executemany(
        "INSERT INTO map_unit VALUES (?, ?, ?)",
        [(k, u, f) for k, (u, f) in UNITS.items() if any("Ѐ" <= ch <= "ӿ" for ch in k)],
    )
    con.execute("CREATE TEMP TABLE map_region (raw VARCHAR PRIMARY KEY, region_id VARCHAR NOT NULL)")
    con.executemany(
        "INSERT INTO map_region VALUES (?, ?)",
        sorted({(r.uz, r.id) for r in regions.REGIONS} | {(r.ru, r.id) for r in regions.REGIONS}),
    )
    for column, table, what in (
        ('"Состояние сделки"', "map_status", "status"),
        ('"Тип торгов"', "map_auction", "auction type"),
        ('"Тип контракта"', "map_segment", "contract kind"),
        ('"Форма контракта"', "map_form", "contract form"),
        ('"Регион"', "map_region", "deal region"),
        ('"Единица измерения"', "map_unit", "unit"),
    ):
        _assert_mapped(
            con,
            f"SELECT DISTINCT d.{column} FROM raw.registry_deals d LEFT JOIN {table} m ON m.raw = d.{column} "
            "WHERE m.raw IS NULL",
            what,
        )
    _assert_mapped(
        con,
        'SELECT DISTINCT c."Валюта" FROM raw.registry_contracts c LEFT JOIN map_currency m ON m.raw = c."Валюта" '
        "WHERE m.raw IS NULL",
        "currency",
    )

    # Contract attributes are normalised in Python (ported rules), so an unmapped spelling stops the build.
    rows = con.execute(
        """SELECT "Номер контракта", "Наименование продукта", "Марка товара", "Размер товара", "Сорт товара",
                  "Тип товара", "Класс товара", "Код ТН ВЭД", "Единица измерения", "Тип контракта", "Форма контракта",
                  "Тип торгов"
           FROM raw.registry_contracts ORDER BY "Номер контракта" """
    ).fetchall()
    attrs = []
    for cid, name, marka, size, grade, typ, cls, tnved, unit_raw, kind_ru, form_ru, auction_ru in rows:
        pid = catalog.product_id_for(tnved, name)
        spec = {
            "variant": catalog.variant_id_for(pid, name),
            "grade": catalog.normalize_grade(grade, name),
            "class": catalog.normalize_class(cls, name),
            "marka": catalog.normalize_marka(marka, name),
            "size": catalog.normalize_size(size, name),
            "type": catalog.normalize_type(typ, name),
        }
        unit = UNITS[unit_raw][0]
        segment, form = SEGMENT[kind_ru], FORM[form_ru]
        spec_key = "|".join(f"{k}={v}" for k, v in sorted(spec.items()) if v)
        auction = AUCTION.get(auction_ru or "", "")
        if auction_ru and not auction:
            raise ValueError(f"unmapped auction type: {auction_ru!r}")
        key = product_key(pid, spec_key, unit, segment, form, auction)
        attrs.append(
            (
                cid,
                pid,
                key,
                json.dumps(spec, ensure_ascii=False, sort_keys=True),
                unit,
                segment,
                form,
                auction,
            )
        )
    con.execute(
        """CREATE TEMP TABLE contract_attrs (contract_id VARCHAR PRIMARY KEY, product_id VARCHAR, product_key VARCHAR,
           spec VARCHAR, unit VARCHAR, segment VARCHAR, contract_form VARCHAR, auction_type VARCHAR)"""
    )
    con.executemany("INSERT INTO contract_attrs VALUES (?,?,?,?,?,?,?,?)", attrs)

    con.execute(
        f"""
        INSERT INTO norm.contracts
        SELECT {_s(DATASET)}, c."Номер контракта", a.product_id, a.product_key, c."Наименование продукта",
               c."ИНН продавца", r.region_id, cur.value,
               TRY_CAST(NULLIF(c."Базисная цена", '') AS DECIMAL(18,2)), CAST(c."Лот" AS DECIMAL(18,3)),
               c."Единица измерения", au.value, a.segment, a.contract_form,
               TRY_CAST(c."Срок оплаты" AS INTEGER), TRY_CAST(c."Срок поставки" AS INTEGER),
               NULLIF(c."Базис поставки", ''), NULLIF(c."Упаковка", ''),
               TRY_CAST(strptime(NULLIF(c."Дата регистрации", ''), '%d.%m.%Y') AS DATE),
               TRY_CAST(strptime(NULLIF(c."Действует до", ''), '%d.%m.%Y') AS DATE),
               c._file_id, c._line
        FROM raw.registry_contracts c
        JOIN contract_attrs a ON a.contract_id = c."Номер контракта"
        JOIN map_currency cur ON cur.raw = c."Валюта"
        LEFT JOIN map_region r ON r.raw = c."Регион"
        LEFT JOIN map_auction au ON au.raw = c."Тип торгов"
        """
    )
    # Pseudonymised: S-/B- codes instead of names; the verbatim names stay in raw.registry_participants only.
    con.execute(
        f"""
        INSERT INTO norm.participants
        SELECT {_s(DATASET)}, p."ИНН",
               party_code(CASE p."Роль" WHEN 'Продавец' THEN 'S-' ELSE 'B-' END, p."ИНН") AS code,
               r.region_id, NULLIF(p."Вид деятельности", ''),
               CASE p."Роль" WHEN 'Продавец' THEN 'seller' WHEN 'Покупатель' THEN 'buyer' ELSE 'unknown' END,
               CASE p."Плательщик НДС" WHEN 'Да' THEN true WHEN 'Нет' THEN false END,
               party_code(CASE p."Роль" WHEN 'Продавец' THEN 'S-' ELSE 'B-' END, p."ИНН"),
               party_code(CASE p."Роль" WHEN 'Продавец' THEN 'S-' ELSE 'B-' END, p."ИНН")
        FROM raw.registry_participants p LEFT JOIN map_region r ON r.raw = p."Регион"
        """
    )
    con.execute(
        f"""
        INSERT INTO norm.brokers
        SELECT {_s(DATASET)}, b."Код брокера", b."Код брокера", NULLIF(b."ИНН", ''), r.region_id
        FROM raw.registry_brokers b LEFT JOIN map_region r ON r.raw = b."Регион"
        """
    )
    con.execute(
        f"""
        INSERT INTO norm.fx_rates
        SELECT {_s(DATASET)}, CAST(strptime("Дата", '%d.%m.%Y') AS DATE), 'USD', CAST("Курс" AS DECIMAL(18,6))
        FROM raw.registry_usd_rates
        """
    )
    return {"contracts": len(attrs)}


def build_deals(con: duckdb.DuckDBPyConnection) -> None:
    """_deals: every typed and derived column the rules and norm.deals need (temporary)."""
    con.execute(
        """
        CREATE TEMP TABLE _deals AS
        WITH t AS (
            SELECT d."Номер сделки" AS deal_id,
                   CAST(strptime(d."Дата сделки", '%d.%m.%Y') AS DATE) AS deal_date,
                   CAST(d."Время сделки" AS TIME) AS deal_time,
                   d."Тип торгов" AS auction_type_ru,
                   CAST(d."Количество" AS BIGINT) AS lots,
                   CAST(replace(d."Сумма сделки", ' ', '') AS DECIMAL(18,2)) AS amount,
                   CAST(replace(d."Стартовая цена", ' ', '') AS DECIMAL(18,2)) AS start_price,
                   d."Номер контракта" AS contract_id,
                   CAST(d."Лот" AS DECIMAL(18,3)) AS lot_size,
                   d."Единица измерения" AS unit_raw,
                   d."Регион" AS region_raw,
                   d."Тип контракта" AS contract_kind_ru,
                   d."Форма контракта" AS contract_form_ru,
                   d."Состояние сделки" AS status_ru,
                   d."ИНН продавца" AS seller_inn, d."ИНН покупателя" AS buyer_inn,
                   d."Брокер продавца" AS seller_broker, d."Брокер покупателя" AS buyer_broker,
                   TRY_CAST(strptime(NULLIF(d."Дата оплаты", ''), '%d.%m.%Y') AS DATE) AS paid_date,
                   TRY_CAST(strptime(NULLIF(d."Дата поставки", ''), '%d.%m.%Y') AS DATE) AS delivered_date,
                   TRY_CAST(NULLIF(d."Поставлено", '') AS BIGINT) AS delivered_lots,
                   d._file_id, d._line, d._row_sha256
            FROM raw.registry_deals d
        )
        SELECT t.*, st.value AS status, st.value <> 'annulled' AS is_realized,
               au.value AS auction_type, sg.value AS segment, fm.value AS contract_form,
               mu.unit, mu.factor, rg.region_id,
               c.product_id, c.product_key, c.currency, c.region_id AS contract_region_id,
               c.seller_inn AS contract_seller_inn, c.lot_size AS contract_lot_size, c.unit_raw AS contract_unit_raw,
               c.auction_type AS contract_auction_type, c.segment AS contract_segment,
               c.contract_form AS contract_contract_form, c.payment_term_days, c.delivery_term_days,
               c.registered_date, c.valid_until,
               fx.rate AS fx_exact,
               t.lots * t.lot_size AS qty_units
        FROM t
        JOIN map_status st ON st.raw = t.status_ru
        JOIN map_auction au ON au.raw = t.auction_type_ru
        JOIN map_segment sg ON sg.raw = t.contract_kind_ru
        JOIN map_form fm ON fm.raw = t.contract_form_ru
        JOIN map_unit mu ON mu.raw = t.unit_raw
        JOIN map_region rg ON rg.raw = t.region_raw
        LEFT JOIN norm.contracts c ON c.dataset_id = 'uzex_registry_sample' AND c.contract_id = t.contract_id
        LEFT JOIN norm.fx_rates fx ON fx.dataset_id = 'uzex_registry_sample' AND fx.currency = 'USD'
                                   AND fx.rate_date = t.deal_date
        """
    )
    missing = con.execute("SELECT count(*) FROM _deals WHERE product_id IS NULL").fetchone()[0]  # type: ignore[index]
    if missing:
        raise ValueError(f"{missing} deals reference a contract that is not in contracts.csv")
    # The rate used for UZS values: the exact date's, else the nearest earlier one (rule F01 flags those deals).
    con.execute(
        """
        CREATE TEMP TABLE _fx AS
        SELECT d.deal_id, coalesce(d.fx_exact, f.rate) AS fx_rate
        FROM _deals d
        ASOF LEFT JOIN (SELECT rate_date, rate FROM norm.fx_rates
                        WHERE dataset_id = 'uzex_registry_sample' AND currency = 'USD') f
          ON d.deal_date >= f.rate_date
        WHERE d.currency = 'USD'
        """
    )


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    classification: (
        str  # A verified_invalid | B suspicious | C legitimate_unusual | D incomplete | E unverified_rule
    )
    where: str  # predicate over _deals d (and joined p_s, p_b), true = violation
    detail: str
    excludes: bool
    note: str = ""


def rules(last_date: str) -> tuple[Rule, ...]:
    """The organizer's rule catalogue (quality.py) over _deals. `last_date` is the snapshot's last deal date."""
    raw_amount = r"'\d{1,3}( \d{3})*(\.\d{1,2})?'"
    return (
        Rule("S01_deal_id_format", "Bitim raqami faqat raqamlardan iborat", "A",
             r"NOT regexp_full_match(d.deal_id, '\d+')", "d.deal_id", True),
        Rule("S02_amount_format", "Summa hujjatlashtirilgan formatda", "A",
             f'NOT regexp_full_match(r."Сумма сделки", {raw_amount})', 'r."Сумма сделки"', True),
        Rule("S03_start_price_format", "Boshlang‘ich narx hujjatlashtirilgan formatda", "A",
             f'NOT regexp_full_match(r."Стартовая цена", {raw_amount})', 'r."Стартовая цена"', True),
        Rule("S04_date_format", "Sana DD.MM.YYYY formatida", "A",
             r"""NOT regexp_full_match(r."Дата сделки", '\d{2}\.\d{2}\.\d{4}')""", 'r."Дата сделки"', True),
        Rule("S05_file_year", "Bitim yili fayl yiliga teng", "A",
             "f.name <> 'deals_' || year(d.deal_date) || '.csv'", "f.name", True),
        Rule("S06_inn_format", "Sotuvchi va xaridor STIR 9 raqam", "A",
             r"NOT regexp_full_match(d.seller_inn, '\d{9}') OR NOT regexp_full_match(d.buyer_inn, '\d{9}')",
             "CASE WHEN NOT regexp_full_match(d.seller_inn, '\\d{9}') THEN 'sotuvchi STIR: ' || length(d.seller_inn) "
             "|| ' belgi' ELSE 'xaridor STIR: ' || length(d.buyer_inn) || ' belgi' END", True),
        Rule("S07_broker_format", "Broker kodi BK + 3 raqam", "A",
             r"NOT regexp_full_match(d.seller_broker, 'BK\d{3}') OR NOT regexp_full_match(d.buyer_broker, 'BK\d{3}')",
             "d.seller_broker || '/' || d.buyer_broker", True),
        Rule("R01_contract_seller_matches", "Bitim sotuvchisi shartnoma sotuvchisiga teng", "A",
             "d.seller_inn <> d.contract_seller_inn",
             "party_code('S-', d.seller_inn) || ' / ' || party_code('S-', d.contract_seller_inn)", True),
        Rule("R02_contract_attrs_match", "Lot, birlik, auksion, tur va shakl shartnomanikiga teng", "A",
             "d.lot_size <> d.contract_lot_size OR d.unit_raw <> d.contract_unit_raw OR "
             "d.auction_type IS DISTINCT FROM d.contract_auction_type OR d.segment <> d.contract_segment OR "
             "d.contract_form <> d.contract_contract_form", "d.contract_id", True),
        Rule("R03_export_currency", "Eksport USD da, ichki bozor UZS da", "A",
             "(d.segment = 'export') <> (d.currency = 'USD')", "d.segment || '/' || d.currency", True),
        Rule("R04_seller_role", "Sotuvchi sotuvchi rolida, xaridor xaridor rolida", "A",
             "p_s.role IS DISTINCT FROM 'seller' OR p_b.role IS DISTINCT FROM 'buyer'",
             "coalesce(p_s.role, '?') || '/' || coalesce(p_b.role, '?')", True),
        Rule("R05_self_trade", "Xaridor sotuvchining o‘zi emas", "A",
             "d.seller_inn = d.buyer_inn", "party_code('S-', d.seller_inn)", True),
        Rule("R06_region_crosswalk", "Bitim hududi shartnoma va sotuvchi hududiga teng", "A",
             "d.region_id IS DISTINCT FROM d.contract_region_id OR d.region_id IS DISTINCT FROM p_s.region_id",
             "d.region_id || '/' || coalesce(d.contract_region_id, '?')", True),
        Rule("V01_positive_values", "Miqdor, summa va boshlang‘ich narx musbat", "A",
             "d.lots <= 0 OR d.amount <= 0 OR d.start_price <= 0",
             "d.lots || '/' || d.amount || '/' || d.start_price", True),
        Rule("V02_english_direction", "Ingliz auksioni boshlang‘ich narxdan past yopilmaydi", "A",
             "d.auction_type = 'english' AND d.amount < d.start_price * d.qty_units",
             "d.amount || '/' || d.start_price", True),
        Rule("V03_reverse_direction", "Teskari auksion boshlang‘ich narxdan yuqori yopilmaydi", "A",
             "d.auction_type = 'reverse' AND d.amount > d.start_price * d.qty_units",
             "d.amount || '/' || d.start_price", True),
        Rule("V04_delivered_bounds", "Yetkazilgan lot sotib olingandan oshmaydi", "A",
             "d.delivered_lots > d.lots", "d.delivered_lots || '/' || d.lots", True),
        Rule("L01_executed_full", "Исполнен = to‘liq yetkazilgan", "A",
             "d.status = 'executed' AND d.delivered_lots IS DISTINCT FROM d.lots",
             "d.delivered_lots || '/' || d.lots", True),
        Rule("L02_partial_part", "Исполнен(Частично) = qisman yetkazilgan", "A",
             "d.status = 'partial' AND NOT (d.delivered_lots > 0 AND d.delivered_lots < d.lots)",
             "d.delivered_lots || '/' || d.lots", True),
        Rule("L03_annulled_no_dates", "Bekor qilingan bitimda to‘lov va yetkazish yo‘q", "A",
             "d.status = 'annulled' AND (d.paid_date IS NOT NULL OR d.delivered_date IS NOT NULL OR "
             "d.delivered_lots IS NOT NULL)", "d.paid_date || '/' || d.delivered_date", True),
        Rule("L04_date_order", "To‘lov bitimdan keyin, yetkazish to‘lovdan keyin", "A",
             "d.paid_date < d.deal_date OR d.delivered_date < d.paid_date",
             "d.deal_date || '/' || d.paid_date || '/' || d.delivered_date", True),
        Rule("L05_within_contract", "Bitim sanasi shartnoma amal qilish oynasida", "A",
             "d.deal_date < d.registered_date OR d.deal_date > d.valid_until",
             "d.registered_date || '..' || d.valid_until", True),
        Rule("L06_payment_within_term", "To‘lov muddatida qilingan", "A",
             "d.paid_date > d.deal_date + d.payment_term_days", "d.paid_date", True),
        Rule("L07_new_is_last_day", "Новый faqat snapshotning oxirgi kunida", "A",
             f"(d.status = 'new') <> (d.deal_date = DATE '{last_date}')", "d.deal_date || '/' || d.status", True),
        Rule("L08_status_form", "Заключен faqat forvard/fyuchers, Ждёт оплату faqat spot", "A",
             "(d.status = 'concluded' AND d.contract_form = 'spot') OR "
             "(d.status = 'awaiting_payment' AND d.contract_form <> 'spot')", "d.status || '/' || d.contract_form", True),
        Rule("L09_no_future_dates", "Snapshot kunidan keyingi to‘lov yoki yetkazish yo‘q", "A",
             f"d.paid_date > DATE '{last_date}' OR d.delivered_date > DATE '{last_date}'",
             "d.paid_date || '/' || d.delivered_date", True),
        Rule("F01_usd_rate_present", "USD bitimi sanasi uchun reyestr kursi bor", "A",
             "d.currency = 'USD' AND d.fx_exact IS NULL", "d.deal_date", True,
             "Kurs yo‘q bo‘lsa so‘mdagi qiymat eng yaqin oldingi kurs bilan hisoblanadi va bitim karantinga tushadi."),
        Rule("U01_late_delivery", "Shartnoma muddatidan keyin yetkazilgan", "C",
             "d.delivered_date > d.paid_date + d.delivery_term_days",
             "d.delivered_date || ' muddat ' || (d.paid_date + d.delivery_term_days)", False,
             "Haqiqiy kechikish: barcha ko‘rsatkichlarda qoladi."),
        Rule("U02_same_broker_both_sides", "Ikki tomonda bir broker", "C",
             "d.seller_broker = d.buyer_broker", "d.seller_broker", False, "Bitim broker uchun bir marta sanaladi."),
        Rule("U03_paid_delivery_overdue", "To‘langan, yetkazilmagan va muddat snapshotda o‘tgan", "C",
             f"d.status = 'paid' AND d.paid_date + d.delivery_term_days < DATE '{last_date}'",
             "d.paid_date || ' muddat ' || (d.paid_date + d.delivery_term_days)", False,
             "Snapshotdagi ochiq majburiyat; tuzilgan bitim sifatida sanaladi."),
    )  # fmt: skip


SEVERITY = {"A": "high", "B": "medium", "C": "low", "D": "medium", "E": "low"}


def run_rules(con: duckdb.DuckDBPyConnection, file_names: dict[str, str]) -> list[dict[str, Any]]:
    last = con.execute("SELECT max(deal_date) FROM _deals").fetchone()[0]  # type: ignore[index]
    con.execute("CREATE TEMP TABLE _files (file_id VARCHAR PRIMARY KEY, name VARCHAR)")
    con.executemany("INSERT INTO _files VALUES (?, ?)", sorted(file_names.items()))
    con.execute(
        "CREATE TEMP TABLE _findings (rule_id VARCHAR, record_id VARCHAR, detail VARCHAR, excludes BOOLEAN, "
        "classification VARCHAR)"
    )
    out = []
    for rule in rules(last.isoformat()):
        con.execute(
            f"""
            INSERT INTO _findings
            SELECT {_s(rule.id)}, d.deal_id, CAST({rule.detail} AS VARCHAR), {str(rule.excludes).lower()},
                   {_s(rule.classification)}
            FROM _deals d
            JOIN raw.registry_deals r ON r._file_id = d._file_id AND r._line = d._line
            JOIN _files f ON f.file_id = d._file_id
            LEFT JOIN norm.participants p_s ON p_s.dataset_id = 'uzex_registry_sample' AND p_s.inn = d.seller_inn
            LEFT JOIN norm.participants p_b ON p_b.dataset_id = 'uzex_registry_sample' AND p_b.inn = d.buyer_inn
            WHERE {rule.where}
            """
        )
        n = con.execute("SELECT count(*) FROM _findings WHERE rule_id = ?", [rule.id]).fetchone()[0]  # type: ignore[index]
        out.append(
            {
                "rule_id": rule.id,
                "title": rule.title,
                "classification": rule.classification,
                "severity": SEVERITY[rule.classification],
                "excludes": rule.excludes,
                "violations": n,
                "note": rule.note or None,
            }
        )
    return out


def apply_states(
    con: duckdb.DuckDBPyConnection, decisions: list[tuple[str, str, str | None, Any]]
) -> dict[str, int]:
    """reliability_state per deal: an excluding (class A) finding quarantines it; the latest analyst decision per
    record overrides (accept, accept_with_limitations, reject, keep_quarantined)."""
    con.execute(
        "CREATE TEMP TABLE _decisions (record_id VARCHAR PRIMARY KEY, decision VARCHAR, rule_id VARCHAR, "
        "decided_at TIMESTAMPTZ)"
    )
    if decisions:
        con.executemany("INSERT INTO _decisions VALUES (?, ?, ?, ?)", decisions)
    con.execute(
        """
        CREATE TEMP TABLE _state AS
        WITH f AS (
            SELECT record_id, bool_or(excludes) AS excluded,
                   list(DISTINCT rule_id ORDER BY rule_id) FILTER (WHERE classification IN ('A', 'B')) AS codes
            FROM _findings GROUP BY record_id
        )
        SELECT d.deal_id,
               CASE dec.decision
                    WHEN 'accept' THEN 'accepted'
                    WHEN 'accept_with_limitations' THEN 'accepted_with_limitations'
                    WHEN 'reject' THEN 'rejected'
                    WHEN 'keep_quarantined' THEN 'quarantined'
                    ELSE CASE WHEN coalesce(f.excluded, false) THEN 'quarantined' ELSE 'accepted' END
               END AS reliability_state,
               CASE WHEN dec.decision = 'accept_with_limitations'
                    THEN list_sort(list_distinct(list_concat(coalesce(f.codes, []), ['analyst_decision'])))
                    ELSE coalesce(f.codes, []) END AS limitation_codes
        FROM _deals d
        LEFT JOIN f ON f.record_id = d.deal_id
        LEFT JOIN _decisions dec ON dec.record_id = d.deal_id
        """
    )
    rows = con.execute("SELECT reliability_state, count(*) FROM _state GROUP BY 1 ORDER BY 1").fetchall()
    return {r[0]: r[1] for r in rows}


def write_deals(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        INSERT INTO norm.deals
        SELECT 'uzex_registry_sample', d.deal_id, d.deal_date, d.deal_date + d.deal_time,
               CAST(date_trunc('week', d.deal_date) AS DATE), CAST(date_trunc('month', d.deal_date) AS DATE),
               CAST(date_trunc('quarter', d.deal_date) AS DATE),
               d.auction_type, d.segment, d.contract_form, d.status, d.is_realized,
               d.contract_id, d.product_id, d.product_key, d.seller_inn, d.buyer_inn, d.seller_broker, d.buyer_broker,
               d.region_id, pb.region_id,
               d.lots, d.lot_size, d.unit_raw,
               CAST(d.qty_units AS DECIMAL(24,3)), CAST(d.qty_units * d.factor AS DECIMAL(24,6)),
               d.currency, d.amount, fx.fx_rate,
               CAST(CASE WHEN d.currency = 'USD' THEN round_even(CAST(d.amount AS DECIMAL(24,2)) * fx.fx_rate, 2) ELSE d.amount END
                    AS DECIMAL(24,2)),
               d.start_price,
               CAST(d.start_price AS DOUBLE) * coalesce(CAST(fx.fx_rate AS DOUBLE), 1.0) / CAST(d.factor AS DOUBLE),
               CAST(CASE WHEN d.currency = 'USD' THEN round_even(CAST(d.amount AS DECIMAL(24,2)) * fx.fx_rate, 2) ELSE d.amount END
                    AS DOUBLE) / CAST(d.qty_units * d.factor AS DOUBLE),
               CAST(d.amount AS DOUBLE) / (CAST(d.start_price AS DOUBLE) * CAST(d.qty_units AS DOUBLE)),
               d.amount = d.start_price * d.qty_units,
               d.paid_date, d.delivered_date, d.delivered_lots,
               s.reliability_state,
               d.is_realized AND s.reliability_state IN ('accepted', 'accepted_with_limitations')
                   AND d.amount > 0 AND d.start_price > 0 AND d.lots > 0,  -- an accepted V01 case is never eligible
               s.limitation_codes, d._file_id, d._line, d._row_sha256
        FROM _deals d
        JOIN _state s USING (deal_id)
        LEFT JOIN _fx fx USING (deal_id)
        LEFT JOIN norm.participants pb ON pb.dataset_id = 'uzex_registry_sample' AND pb.inn = d.buyer_inn
        """
    )


def write_findings(con: duckdb.DuckDBPyConnection, rule_results: list[dict[str, Any]]) -> None:
    for r in rule_results:
        con.execute(
            "INSERT INTO meta.quality_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [r["rule_id"], DATASET, r["title"], r["classification"], r["severity"], r["excludes"], r["violations"],
             r["note"]],
        )  # fmt: skip
    con.execute(
        """
        INSERT INTO meta.quality_findings
        SELECT f.rule_id, 'uzex_registry_sample', f.record_id, f.detail, dec.decision, dec.decided_at, s.reliability_state
        FROM _findings f
        JOIN _state s ON s.deal_id = f.record_id
        LEFT JOIN _decisions dec ON dec.record_id = f.record_id
        """
    )
    # A decision on a record without a finding is still recorded, so the audit trail is complete.
    con.execute(
        """
        INSERT INTO meta.quality_findings
        SELECT coalesce(dec.rule_id, 'analyst_decision'), 'uzex_registry_sample', dec.record_id, NULL, dec.decision,
               dec.decided_at, s.reliability_state
        FROM _decisions dec JOIN _state s ON s.deal_id = dec.record_id
        WHERE dec.record_id NOT IN (SELECT record_id FROM _findings)
        """
    )


def write_product_keys(con: duckdb.DuckDBPyConnection) -> None:
    labels = {p.id: (p.uz, p.ru) for p in catalog.PRODUCTS}
    rows = con.execute(
        """
        SELECT c.product_key, any_value(c.product_id), any_value(a.spec), any_value(a.unit),
               any_value(a.segment), any_value(a.contract_form), any_value(a.auction_type),
               list(DISTINCT c.product_name_raw ORDER BY c.product_name_raw),
               count(d.deal_id), count(DISTINCT d.seller_inn), min(d.deal_date), max(d.deal_date)
        FROM norm.contracts c
        JOIN contract_attrs a ON a.contract_id = c.contract_id
        LEFT JOIN norm.deals d ON d.dataset_id = c.dataset_id AND d.contract_id = c.contract_id
        WHERE c.dataset_id = 'uzex_registry_sample'
        GROUP BY c.product_key ORDER BY c.product_key
        """
    ).fetchall()
    for key, pid, spec, unit, segment, form, auction, spellings, n, sellers, first, last in rows:
        spec_d = json.loads(spec)
        parts = [str(v) for k, v in sorted(spec_d.items()) if v and k != "variant"]
        uz, ru = labels[pid]
        suffix = (" · " + ", ".join(parts)) if parts else ""
        suffix_uz, suffix_ru = suffix, suffix
        if auction:
            suffix_uz += " · " + AUCTION_LABELS[auction][0]
            suffix_ru += " · " + AUCTION_LABELS[auction][1]
        notes = (
            [] if segment == "domestic" else ["Eksport: reyestrning o‘z USD kursi bilan so‘mga o‘girilgan."]
        )
        if auction == "reverse":
            notes.append(
                "Teskari auksion: boshlang‘ich narx xaridorning yuqori chegarasi, sotuvchi taklifi emas."
            )
        con.execute(
            "INSERT OR IGNORE INTO norm.product_keys VALUES (?, 'uzex_registry_sample', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
            " ?, ?, ?, ?)",
            [key, pid, uz + suffix_uz, ru + suffix_ru, spec, unit, unit_label(unit), segment, form,
             json.dumps(spellings, ensure_ascii=False), n, sellers, first, last, json.dumps(notes, ensure_ascii=False)],
        )  # fmt: skip


def write_obs(con: duckdb.DuckDBPyConnection) -> None:
    """obs.*: sellers as coded entities (entity_id and owner_id are the keyed codes; INNs stay in raw.* and norm.*); executed prices per realized deal and initial_offered ones except in reverse
    auctions (there the start price is the buyer's ceiling); deal volume per deal as sold_qty with offered_qty unknown
    (the registry holds deals, not offers); the dataset's own USD rates as a synthetic factor (never CBU's)."""
    con.execute(
        """
        INSERT INTO obs.entities
        SELECT 'uzex_registry_sample', party_code('S-', d.seller_inn), 'enterprise', party_code('S-', d.seller_inn),
               party_code('S-', d.seller_inn), false, any_value(p.region_id), NULL, false
        FROM norm.deals d
        LEFT JOIN norm.participants p ON p.dataset_id = d.dataset_id AND p.inn = d.seller_inn
        WHERE d.dataset_id = 'uzex_registry_sample'
        GROUP BY d.seller_inn
        """
    )
    for price_type, column in (
        ("executed", "unit_price_uzs_norm"),
        ("initial_offered", "start_price_uzs_norm"),
    ):
        con.execute(
            f"""
            INSERT INTO obs.price_observations
            SELECT d.dataset_id, 'synthetic_evaluation', 'uzex_registry_sample', d.deal_id || ':{price_type}',
                   d.deal_date, d.deal_ts, 'day', party_code('S-', d.seller_inn), party_code('S-', d.seller_inn), NULL,
                   d.product_id, d.product_key,
                   k.label_uz, 'exchange', d.contract_form, d.auction_type, d.segment, d.region_id, NULL,
                   '{price_type}', CAST(round(d.{column}, 4) AS DECIMAL(18,4)), d.{column}, 'UZS', k.unit,
                   k.price_unit_label, d.qty_norm, k.unit, NULL, d.reliability_state, d.eligible, d._file_id, d._line
            FROM norm.deals d JOIN norm.product_keys k USING (product_key)
            WHERE d.dataset_id = 'uzex_registry_sample' AND d.is_realized
              {"AND d.auction_type IS DISTINCT FROM 'reverse'" if price_type == "initial_offered" else ""}
            """
        )  # a reverse auction's start price is the buyer's ceiling, not a seller's offer
    con.execute(
        """
        INSERT INTO obs.supply_observations
        SELECT d.dataset_id, 'synthetic_evaluation', 'uzex_registry_sample', 'supply:' || d.deal_id, d.deal_date,
               'day', party_code('S-', d.seller_inn), party_code('S-', d.seller_inn), d.product_key, 'exchange', NULL,
               CASE WHEN d.is_realized THEN d.qty_norm ELSE 0 END, k.unit, d._file_id, d._line
        FROM norm.deals d JOIN norm.product_keys k USING (product_key)
        WHERE d.dataset_id = 'uzex_registry_sample'
        """
    )
    con.execute(
        """
        INSERT INTO obs.factor_observations
        SELECT 'uzex_registry_sample', 'synthetic_evaluation', 'usd_uzs', rate_date, 'day', CAST(rate AS DOUBLE),
               'UZS per USD', NULL, r._file_id, r._line
        FROM norm.fx_rates f
        JOIN raw.registry_usd_rates r ON CAST(strptime(r."Дата", '%d.%m.%Y') AS DATE) = f.rate_date
        WHERE f.dataset_id = 'uzex_registry_sample'
        """
    )


def reconciliation(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    row = con.execute(
        """
        SELECT count(*), count(*) FILTER (WHERE status = 'annulled'), count(*) FILTER (WHERE currency = 'USD'),
               sum(amount_uzs), sum(amount_uzs) FILTER (WHERE is_realized), sum(amount),
               count(*) FILTER (WHERE reliability_state = 'quarantined'), count(*) FILTER (WHERE eligible),
               min(deal_date), max(deal_date)
        FROM norm.deals WHERE dataset_id = 'uzex_registry_sample'
        """
    ).fetchone()
    assert row is not None
    return {
        "deals": row[0],
        "annulled": row[1],
        "usd_deals": row[2],
        "amount_uzs_all": str(row[3]),
        "amount_uzs_realized": str(row[4]),
        "amount_mixed_currency": str(row[5]),
        "quarantined": row[6],
        "eligible": row[7],
        "first_date": str(row[8]),
        "last_date": str(row[9]),
    }


def build(
    con: duckdb.DuckDBPyConnection,
    files: list[RegistryFile],
    decisions: list[tuple[str, str, str | None, Any]],
    key: bytes,
) -> dict[str, Any]:
    install_codes(con, key)
    raw = load_raw(con, files)
    dims = build_dimensions(con)
    codes = con.execute(
        "SELECT count(DISTINCT inn), count(DISTINCT name) FROM norm.participants WHERE dataset_id = ?",
        [DATASET],
    ).fetchone()
    assert codes is not None
    if codes[0] != codes[1]:
        raise ValueError(f"participant codes collide: {codes[0]} INNs, {codes[1]} codes")
    build_deals(con)
    rule_results = run_rules(con, {f.file_id: f.name for f in files})
    states = apply_states(con, decisions)
    write_deals(con)
    write_findings(con, rule_results)
    write_product_keys(con)
    aggregates = build_aggregates(con, DATASET)
    write_obs(con)
    check = con.execute(
        "SELECT (SELECT count(*) FROM raw.registry_deals), (SELECT count(*) FROM norm.deals "
        "WHERE dataset_id = 'uzex_registry_sample')"
    ).fetchone()
    assert check is not None
    if check[0] != check[1]:
        raise ValueError(f"deal grain changed: raw {check[0]} vs norm {check[1]}")
    for table in ("_deals", "_fx", "_state", "_findings", "_decisions", "_files", "contract_attrs"):
        con.execute(f"DROP TABLE IF EXISTS {table}")
    con.execute("RESET VARIABLE xray_party_key")
    return {
        "raw": raw,
        "dimensions": dims,
        "states": states,
        "rules": rule_results,
        "aggregates": aggregates,
        "reconciliation": reconciliation(con),
        "files_sha256": hashlib.sha256("|".join(sorted(f.file_id for f in files)).encode()).hexdigest()[:16],
    }

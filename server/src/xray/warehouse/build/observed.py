"""Public reference sources and uploaded price files inside a snapshot: ref.* (as published) and obs.* (normalized).

Every stored file of a source is parsed with the same adapter ingestion used. When two files carry the same
observation (a re-fetched page, a newer SIAT table), the newest file wins; nothing is averaged across files. Records
without a defensible product mapping stay in ref.* only. Each uploaded price file is its own dataset with its own
declared data class, so classes never mix.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import duckdb
import pandas as pd

from xray.modules.sources import catalog as source_catalog
from xray.modules.sources import products as catalog
from xray.modules.sources.adapters.common import (
    UNKNOWN_UNIT,
    FactorRecord,
    Parsed,
    PriceRecord,
    parse_decimal,
    product_key,
    unit_label,
)
from xray.modules.sources.labels import display_label

Q4 = Decimal("0.0001")
REF_PRICE_TYPE = {
    "range_min": "exchange_min",
    "range_max": "exchange_max",
    "average_market": "average_retail",
    "district_average": "district_retail",
    "exchange_quote": "exchange_quote",
}
KIND_BY_PRICE_TYPE = {
    "retail_shelf": "retail_observations",
    "receipt_line": "retail_observations",
    "range_min": "exchange_price_range",
    "range_max": "exchange_price_range",
    "initial_offered": "posted_offer_prices",
    "listed": "posted_offer_prices",
    "exchange_quote": "posted_offer_prices",
    "executed": "executed_transactions",
    "avg_transaction": "executed_transactions",
    "weighted_avg": "executed_transactions",
    "average_market": "average_market_prices",
    "district_average": "district_retail_prices",
    "simulated": "retail_observations",
}


@dataclass
class SourceFile:
    file_id: str
    name: str
    parsed: Parsed
    data_class: str | None = None
    sha256: str = ""


@dataclass
class DatasetOut:
    dataset_id: str
    source_id: str
    label: str
    data_class: str
    observation_kind: str
    freq: str
    notes: list[str] = field(default_factory=list)
    calendar_id: str | None = None
    rows: int = 0


# meta.dataset_publication (contract 2.4.0; warehouse/asof.py reads it): (publication_lag_days, lag_kind, basis).
# Days count from obs_date, the period's first day. None is unknown, never 0.
PUBLICATION: dict[str, tuple[int | None, str, str]] = {
    "siat_3780": (
        46, "observed",
        "Bitta reliz kuzatilgan: 16.11.2026 da yangilangan, oxirgi oy 10.2026 (oy boshidan 46 kun).",
    ),
    "narxstat_weekly": (
        2, "lower_bound",
        "narx.stat.uz «Yangilanish kalendari» faqat kuzatuv sanalarini beradi, e’lon sanasini emas; 02.12.2026 soat "
        "17:30 da ham 25.11 eng so‘nggisi edi. Fayldagi sana (chorshanba) haftaning dushanbasidan 2 kun keyin: e’lon "
        "kamida shuncha kechikadi, shuning uchun hafta tugashi kutiladi.",
    ),
    "uzex_monitoring": (
        0, "lower_bound",
        "uzex.uz monitoringi kunning minimal va maksimal narxini ko‘rsatadi; kun ichida qachon chiqishi "
        "tekshirilmagan, shuning uchun kun tugashi (keyingi kun) kutiladi.",
    ),
    "uzex_weekly_quotes": (
        None, "unknown",
        "Haftalik kotirovka qachon e’lon qilinishi ko‘rsatilmagan: kotirovka haftasi tugashi (keyingi dushanba) kutiladi.",
    ),
    "narxtahlil_districts": (
        None, "unknown", "narxtahlil.uz e’lon sanasini ko‘rsatmaydi: hafta tugashi (keyingi dushanba) kutiladi.",
    ),
    "cbu_rates": (
        0, "observed",
        "cbu.uz kursni amal qilish sanasidan oldin e’lon qiladi (02.12.2026 da 03.12 kursi chiqqan edi); kurs o‘z "
        "sanasida ma’lum.",
    ),
    "cbu_base_rate": (
        0, "stated", "Asosiy stavka qaror bilan e’lon qilinadi; qatorda amal qilish sanasi bo‘yicha turadi.",
    ),
}  # fmt: skip
UPLOAD_PUBLICATION = (None, "unknown", "Yuklovchi e’lon sanasini aytmaydi.")
SYNTHETIC_PUBLICATION = (None, "unknown", "Sintetik baholash to‘plami: e’lon sanasi yo‘q.")
UNKNOWN_PUBLICATION = (None, "unknown", "E’lon sanasi ma’lum emas.")


def publication_for(dataset: DatasetOut) -> tuple[int | None, str, str]:
    if dataset.dataset_id in PUBLICATION:
        return PUBLICATION[dataset.dataset_id]
    if dataset.data_class in ("synthetic_evaluation", "simulation_output"):
        return SYNTHETIC_PUBLICATION
    if dataset.source_id == "price_observation_csv":
        return UPLOAD_PUBLICATION
    return UNKNOWN_PUBLICATION


def write_publication(con: duckdb.DuckDBPyConnection, dataset: DatasetOut) -> None:
    lag, kind, basis = publication_for(dataset)
    con.execute(
        "INSERT OR REPLACE INTO meta.dataset_publication VALUES (?, ?, ?, ?)",
        [dataset.dataset_id, lag, kind, basis],
    )


def insert_rows(con: duckdb.DuckDBPyConnection, table: str, rows: list[list[Any]]) -> None:
    """Bulk insert through a DataFrame with explicit casts to the contract types (executemany is row by row).
    Decimals travel as text, so exact values stay exact."""
    if not rows:
        return
    schema, name = table.split(".")
    columns = con.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = ? AND table_name = ? "
        "ORDER BY ordinal_position",
        [schema, name],
    ).fetchall()
    frame = pd.DataFrame(
        [[str(v) if isinstance(v, Decimal) else v for v in row] for row in rows],
        columns=[f"c{i}" for i in range(len(columns))],
        dtype=object,
    )
    casts = ", ".join(
        f"CAST(CAST(c{i} AS VARCHAR) AS {t})" if t.startswith("DECIMAL") else f"CAST(c{i} AS {t})"
        for i, (_, t) in enumerate(columns)
    )
    con.register("_rows", frame)
    try:
        con.execute(f"INSERT INTO {table} SELECT {casts} FROM _rows")
    finally:
        con.unregister("_rows")


def _newest_wins(files: list[SourceFile]) -> list[tuple[PriceRecord, str]]:
    """Files arrive oldest first; a later file replaces an earlier record with the same key."""
    chosen: dict[tuple[str, ...], tuple[PriceRecord, str]] = {}
    for f in files:
        for record in f.parsed.prices:
            chosen[record.key or (f.file_id, str(record.line))] = (record, f.file_id)
    return [chosen[k] for k in sorted(chosen)]


def _family_spec(dataset_id: str, record: PriceRecord) -> str:
    """norm.product_keys is keyed by product_key alone, so a key never spans two datasets."""
    return f"{dataset_id} {record.spec_key}"


def upload_dataset_id(file_sha256: str) -> str:
    """The dataset of an uploaded price CSV v1 file: one dataset per file content."""
    return f"csv_{file_sha256[:8]}"


PER_CONTRACT_NOTE = "Alohida shartnoma qatori: shartnoma"


def record_product_key(dataset_id: str, record: PriceRecord) -> str:
    """The product key the build gives a parsed price record (obs.price_observations, norm.product_keys). Public so
    that a check outside the build (surveillance verify-upload) derives the same key from the same parsed record."""
    if record.product_id is None:
        raise ValueError("unmapped record: no product key")
    return product_key(record.product_id, _family_spec(dataset_id, record), record.unit, record.segment or "")


def write_prices(
    con: duckdb.DuckDBPyConnection,
    dataset: DatasetOut,
    records: list[tuple[PriceRecord, str]],
    *,
    write_ref: bool,
    flag_conflicts: bool = False,
) -> dict[str, int]:
    """flag_conflicts (uzex.uz monitoring, where an observation id starts with its contract):
    - a seller with two or more contracts under one product key gets one series per contract (its own key, still per
      stated unit, with a note): two contracts' prices are never merged or averaged into one day's value (lead,
      directive 11 scope: Navoiyazot);
    - one contract, day and price type with two different prices is the CSV rule's conflicting_price: those rows are
      quarantined and not eligible, never averaged."""
    labels = {p.id: (p.uz, p.ru) for p in catalog.PRODUCTS}
    entities: dict[str, PriceRecord] = {}
    obs_rows: list[list[Any]] = []
    ref_series: dict[str, PriceRecord] = {}
    ref_rows: list[list[Any]] = []
    keys: dict[str, dict[str, Any]] = {}
    evidence: list[list[Any]] = []
    contracts: dict[tuple[str, str], set[str]] = {}
    if flag_conflicts:
        for record, _ in records:
            if record.key and record.product_id is not None:
                base = record_product_key(dataset.dataset_id, record)
                contracts.setdefault((record.entity_id, base), set()).add(str(record.key[0]))
    for record, file_id in records:
        if write_ref:
            ref_series.setdefault(record.series_id, record)
            try:
                published = parse_decimal(record.raw_value).quantize(Q4)
            except ValueError:
                published = None
            period = (
                date.fromisoformat(record.notes["published_date"])
                if "published_date" in record.notes
                else (record.obs_date)
            )
            ref_rows.append([record.series_id, period, published, published is None, record.raw_value, file_id,
                             record.line])  # fmt: skip
        if record.product_id is None or record.price <= 0:
            continue  # unmapped or non-positive values stay in ref.* as published, never in obs.*
        key = record_product_key(dataset.dataset_id, record)
        contract = str(record.key[0]) if flag_conflicts and record.key else None
        if contract and len(contracts.get((record.entity_id, key), ())) > 1:
            assert record.product_id is not None
            key = product_key(
                record.product_id,
                f"{_family_spec(dataset.dataset_id, record)} contract {contract}",
                record.unit,
                record.segment or "",
            )
        else:
            contract = None
        info = keys.setdefault(
            key,
            {
                "product_id": record.product_id,
                "record": record,
                "spellings": set(),
                "entities": set(),
                "dates": [],
                "contract": contract,
            },
        )
        info["spellings"].add(record.product_name)
        info["entities"].add(record.entity_id)
        info["dates"].append(record.obs_date)
        entities[record.entity_id] = record
        observation_id = (
            ":".join([*record.key, record.price_type]) if record.key else f"{file_id}:{record.line}"
        )
        stated = [record.event_type, record.event_note, record.event_source, record.soato, record.source_column,
                  None, record.source_url]  # fmt: skip
        if any(v is not None for v in stated):  # obs.observation_evidence: only what the source states
            evidence.append([dataset.dataset_id, observation_id, *stated])
        price = record.price.quantize(Q4)
        obs_rows.append(
            [
                dataset.dataset_id, dataset.data_class, dataset.source_id, observation_id, record.obs_date, None,
                record.freq, record.entity_id, record.owner_id, None, record.product_id, key, record.spec_label,
                record.market_type, record.contract_type, None, record.segment, record.region_id, record.district,
                record.price_type, price, float(price), "UZS", record.unit, unit_label(record.unit),
                record.quantity, record.unit if record.quantity is not None else None, None, "accepted", True,
                file_id, record.line,
            ]
        )  # fmt: skip
    for entity_id, r in sorted(entities.items()):
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [dataset.dataset_id, entity_id, r.entity_type, r.entity_label, r.owner_id, r.owner_verified,
             r.region_id, r.district, r.real_identity],
        )  # fmt: skip
    conflicting = 0
    if flag_conflicts:
        # entity, key, day, price type and contract (the first part of the observation id)
        prices: dict[tuple[Any, ...], set[Decimal]] = {}
        for row in obs_rows:
            prices.setdefault((row[7], row[11], row[4], row[19], row[3].split(":")[0]), set()).add(row[20])
        for row in obs_rows:
            if len(prices[(row[7], row[11], row[4], row[19], row[3].split(":")[0])]) > 1:
                row[28], row[29] = "quarantined", False
                conflicting += 1
    if obs_rows:
        obs_rows.sort(key=lambda row: row[3])
        insert_rows(con, "obs.price_observations", obs_rows)
    evidence.sort(key=lambda row: row[1])
    insert_rows(con, "obs.observation_evidence", evidence)
    per_contract = 0
    for key, info in sorted(keys.items()):
        r = info["record"]
        uz, ru = labels[info["product_id"]]
        # The screen label in Uzbek Latin; the source's text stays verbatim beside it (sources/labels.py).
        shown = display_label(info["product_id"], r.source_text or r.spec_label)
        notes = []
        if r.unit == UNKNOWN_UNIT:
            notes.append("Manba narx birligini ko‘rsatmaydi (birlik ko‘rsatilmagan).")
        if (
            "price_basis" in r.notes
        ):  # a monitoring lot price whose lot or unit is not stated: its own contract's key
            notes.append(r.notes["price_basis"])
        if "unit_source" in r.notes:
            notes.append(f"Birlik manbasi: {r.notes['unit_source']}.")
        if info["contract"]:
            notes.append(
                f"{PER_CONTRACT_NOTE} {info['contract']}: sotuvchining shu spetsifikatsiyada bir nechta shartnomasi "
                f"bor; har bir shartnoma o‘z qatorida ({unit_label(r.unit)}), narxlari qo‘shilmaydi."
            )
            per_contract += 1
        con.execute(
            "INSERT OR IGNORE INTO norm.product_keys VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                key, dataset.dataset_id, info["product_id"],
                f"{shown.text or uz} · shartnoma {info['contract']}" if info["contract"] else shown.text or uz,
                f"{ru} · {r.spec_label}",
                json.dumps({"spec": r.spec_label, "spec_key": r.spec_key, "source_label": shown.source_text,
                            "label_basis": shown.basis}, ensure_ascii=False), r.unit,
                unit_label(r.unit), r.segment or "", "", json.dumps(sorted(info["spellings"]), ensure_ascii=False),
                len(info["dates"]), len(info["entities"]), min(info["dates"]), max(info["dates"]),
                json.dumps(notes, ensure_ascii=False),
            ],
        )  # fmt: skip
    if write_ref:
        for series_id, r in sorted(ref_series.items()):
            notes = [
                f"{k}: {v}"
                for k, v in sorted(r.notes.items())
                if k in ("contract_id", "unit_source", "name_ru")
            ]
            con.execute(
                "INSERT INTO ref.series VALUES (?, ?, ?, ?, ?, NULL, ?, 'UZS', ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    series_id, dataset.dataset_id, dataset.data_class,
                    f"{r.product_name} — {r.entity_label}", r.notes.get("name_ru"), r.published_unit or UNKNOWN_UNIT,
                    r.freq,
                    r.region_id, r.district, r.entity_label if r.entity_type == "enterprise" else None,
                    REF_PRICE_TYPE.get(r.price_type, r.price_type), r.product_id, r.source_url,
                    json.dumps(notes, ensure_ascii=False),
                ],
            )  # fmt: skip
        ref_rows.sort(key=lambda row: (row[0], row[1]))
        if ref_rows:
            latest: dict[tuple[str, date], list[Any]] = {(row[0], row[1]): row for row in ref_rows}
            insert_rows(con, "ref.observations", [latest[k] for k in sorted(latest)])
    dataset.rows = len(obs_rows)
    out = {
        "obs": len(obs_rows), "ref": len(ref_rows), "entities": len(entities), "product_keys": len(keys),
        "evidence": len(evidence),
    }  # fmt: skip
    if flag_conflicts:
        out["conflicting_price"] = conflicting
        out["per_contract_series"] = per_contract
    return out


def mixed_contract_jumps(
    con: duckdb.DuckDBPyConnection, dataset_id: str = "uzex_monitoring", ratio: float = 10.0
) -> list[tuple[Any, ...]]:
    """Consecutive eligible observations of one seller, product, stated unit and price type (across its contracts'
    series) that come from two different contracts and differ by `ratio` times or more: the signature of a contract
    whose stated unit or lot is wrong. Lot prices (unit not stated) are left out, since different lots differ by design.
    The contract is the first part of a monitoring observation id (contract:day:price type)."""
    return con.execute(
        """
        WITH s AS (
            SELECT entity_id, product_key, price_type, obs_date, price_value AS p,
                   split_part(observation_id, ':', 1) AS contract_id,
                   lag(price_value) OVER w AS prev_p, lag(split_part(observation_id, ':', 1)) OVER w AS prev_c,
                   lag(obs_date) OVER w AS prev_d
            FROM obs.price_observations
            WHERE dataset_id = ? AND eligible AND price_value > 0 AND unit <> 'unknown'
            WINDOW w AS (PARTITION BY entity_id, product_id, unit, price_type ORDER BY obs_date, observation_id)
        )
        SELECT entity_id, product_key, price_type, prev_d, obs_date, prev_c, contract_id, prev_p, p
        FROM s
        WHERE prev_c IS NOT NULL AND contract_id <> prev_c AND greatest(p / prev_p, prev_p / p) >= ?
        ORDER BY ALL
        """,
        [dataset_id, ratio],
    ).fetchall()


def write_missing(con: duckdb.DuckDBPyConnection, files: list[SourceFile]) -> int:
    """Published missing cells (SIAT zeros) as is_missing rows; a newer file's value or gap replaces an older one."""
    rows: dict[tuple[str, date], list[Any]] = {}
    for f in files:
        for series_id, period, raw, line in f.parsed.missing:
            rows[(series_id, period)] = [series_id, period, None, True, raw, f.file_id, line]
        for r in f.parsed.prices:
            rows.pop((r.series_id, r.obs_date), None)
    known = {r[0] for r in con.execute("SELECT series_id FROM ref.series").fetchall()}
    values = [v for k, v in sorted(rows.items()) if k[0] in known]
    if values:
        present = {
            (r[0], r[1]) for r in con.execute("SELECT series_id, period FROM ref.observations").fetchall()
        }
        values = [v for v in values if (v[0], v[1]) not in present]
        insert_rows(con, "ref.observations", values)
    return len(values)


def write_factors(con: duckdb.DuckDBPyConnection, dataset: DatasetOut, files: list[SourceFile]) -> int:
    chosen: dict[tuple[str, date], tuple[FactorRecord, str]] = {}
    for f in files:
        for r in f.parsed.factors:
            chosen[(r.factor_id, r.obs_date)] = (r, f.file_id)
    rows = [
        [dataset.dataset_id, dataset.data_class, r.factor_id, r.obs_date, r.freq, float(r.value), r.unit,
         r.source_url, file_id, r.line]
        for (_, _), (r, file_id) in sorted(chosen.items())
    ]  # fmt: skip
    if rows:
        insert_rows(con, "obs.factor_observations", rows)
        insert_rows(
            con,
            "ref.fx_rates",
            [[dataset.dataset_id, r[3], "USD", Decimal(str(r[5])).quantize(Decimal("0.000001")), r[7], r[8]]
             for r in rows if r[2] == "usd_uzs"],
        )  # fmt: skip
    dataset.rows = len(rows)
    return len(rows)


def write_base_rate(
    con: duckdb.DuckDBPyConnection,
    dataset: DatasetOut,
    periods: list[tuple[str, Decimal, date, date | None, str, str | None]],
    until: date,
) -> tuple[int, str | None]:
    """The CBU base rate as a daily factor from reg.reference_rates (cbu.uz workbook), up to `until`."""
    rows = []
    file_id = None
    for index, (rate_id, value, start, end, url, sha) in enumerate(periods, start=1):
        if rate_id != "cbu_base_rate":
            continue
        file_id = f"reg-{(sha or 'unknown')[:16]}"
        day, last = start, min(end or until, until)
        while day <= last:
            rows.append([dataset.dataset_id, dataset.data_class, "cbu_base_rate", day, "day", float(value),
                         "% yillik", url, file_id, index])  # fmt: skip
            day += timedelta(days=1)
    insert_rows(con, "obs.factor_observations", rows)
    dataset.rows = len(rows)
    return len(rows), file_id


def write_calendar(
    con: duckdb.DuckDBPyConnection,
    dataset: DatasetOut,
    table: str = "obs.price_observations",
    date_column: str = "obs_date",
    *,
    weekdays: bool = False,
) -> None:
    """obs.trading_calendar for one daily dataset.

    observed_activity (default): a day is a trading day when the source published any record that day; used where
    the dataset is the whole market's activity (the registry: any deal, annulled included).
    weekday_rule (weekdays=True): Monday to Friday, plus any other day with a published observation (moved working
    Saturdays). Used where a dataset covers only some sellers (uzex.uz monitoring per contract), so a weekday without a
    row is "missing", never "not a trading day". Public holidays are not marked: no verified exchange schedule is
    stored, so a holiday shows as a missing observation, which is the conservative reading.
    """
    calendar_id = f"{dataset.dataset_id}:{'weekdays' if weekdays else 'observed'}"
    basis = "weekday_rule" if weekdays else "observed_activity"
    rule = "active.d IS NOT NULL" + (" OR isodow(days.d) <= 5" if weekdays else "")
    con.execute(
        f"""
        INSERT INTO obs.trading_calendar
        WITH span AS (SELECT min({date_column}) AS a, max({date_column}) AS b FROM {table} WHERE dataset_id = ?),
             days AS (SELECT CAST(unnest(generate_series(a, b, INTERVAL 1 DAY)) AS DATE) AS d FROM span
                      WHERE a IS NOT NULL),
             active AS (SELECT DISTINCT {date_column} AS d FROM {table} WHERE dataset_id = ?)
        SELECT ?, days.d, {rule}, ?
        FROM days LEFT JOIN active ON active.d = days.d ORDER BY days.d
        """,
        [dataset.dataset_id, dataset.dataset_id, calendar_id, basis],
    )
    dataset.calendar_id = calendar_id


def dataset_for(source_id: str) -> DatasetOut:
    spec = source_catalog.SOURCES_BY_ID[source_id]
    d = spec.datasets[0]
    notes = list(d.notes)
    if spec.attribution and spec.attribution not in notes:
        notes.append(spec.attribution)
    return DatasetOut(d.id, source_id, d.label, spec.provenance, d.observation_kind, d.freq, notes)


def upload_dataset(file: SourceFile) -> DatasetOut:
    counts: dict[str, int] = {}
    for r in file.parsed.prices:
        k = KIND_BY_PRICE_TYPE.get(r.price_type, "retail_observations")
        counts[k] = counts.get(k, 0) + 1
    kind = max(sorted(counts), key=lambda k: counts[k]) if counts else "retail_observations"
    notes = [f"Narx kuzatuvlari CSV v1; fayl e’lon qilgan sinf: {file.data_class}."]
    if len(counts) > 1:
        notes.append(
            "Faylda bir nechta kuzatuv turi bor ("
            + ", ".join(f"{k}: {counts[k]}" for k in sorted(counts))
            + "); to‘plam turi eng ko‘p uchraganiga ko‘ra, har bir qator o‘z narx turini saqlaydi."
        )
    return DatasetOut(
        dataset_id=upload_dataset_id(file.sha256),
        source_id="price_observation_csv",
        label=f"Yuklangan fayl: {file.name}",
        data_class=file.data_class or "observed_authorized",
        observation_kind=kind,
        freq="day",
        notes=notes,
    )

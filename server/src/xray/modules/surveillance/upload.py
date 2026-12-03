"""POST /surveillance/verify-upload: the same engine on an uploaded price observation file, keyed exactly as ingest and
the snapshot build key it.

The file is CSV v1 (docs/data/PRICE_OBSERVATION_CSV.md: the header exactly date,entity,owner,product,spec,unit,
price_type,price,quantity,region,source_row; UTF-8, a BOM accepted) or an Excel workbook whose first worksheet holds
the same table (sources.files.xlsx_to_csv); the type is sniffed from the bytes. It is parsed by the shared parser
(sources.adapters.price_csv.parse_price_csv, the one ingest uses): the header is line 1, products come from the
catalogue, and the file carries one declared data class. Rejected rows are reported with their line and reason.

The accepted records are written into an in-memory DuckDB with the snapshot contract's tables by the build's own
writers (warehouse.build.observed: upload_dataset, write_prices, write_calendar with the weekday rule), so the dataset
id (csv_<sha256[:8]>), product keys, series, entity ids and codes are the ones the file gets once ingested and built.
One deliberate difference: an observation id here is the row's file line (`line:<n>`, the header is line 1, as in the
rejected rows), the lineage a reviewer checks in their own file; the build keys the same row by its record key and
keeps the line in _line. The calendar is Monday to Friday plus every day with a row: a weekday on which a series has no row is missing,
never a non-trading day. Registry B membership comes from the confirmed registry mappings
(regulatory.monitored_products), as the next build copies them. The benchmark is the file's other series. Supply and
auction-premium rules need data CSV v1 does not carry and are not evaluated."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb

from xray.contracts.surveillance import RejectedRow, UploadVerification
from xray.core.errors import UnprocessableData
from xray.core.schemas import DATA_CLASS_LABELS_UZ, Provenance
from xray.modules.sources import products as catalog
from xray.modules.sources.adapters.common import PriceRecord
from xray.modules.sources.adapters.price_csv import PRICE_CSV_EVENTS, parse_price_csv
from xray.modules.sources.catalog import PRICE_CSV_V1
from xray.modules.sources.files import sniff, xlsx_to_csv
from xray.modules.surveillance import data, template
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import RuleSet
from xray.modules.surveillance.service import compute_dataset, signal_model
from xray.warehouse.build.observed import (
    DatasetOut,
    SourceFile,
    record_product_key,
    upload_dataset,
    write_calendar,
    write_prices,
)
from xray.warehouse.contract import create_contract_tables

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000
MAX_REJECTED_SHOWN = 1000
MAX_SERIES = (
    1000  # series per upload: the work grows with the series, so a larger file is refused before computing
)
MAX_EPISODES_SHOWN = 1000  # the lists are capped; the *_total fields count everything
MAX_SIGNALS_SHOWN = 1000
RATE_LIMIT_PER_MINUTE = 6  # successful verifications per user (router)
UPLOAD_FILE_ID = "upload"  # the source file id of every row (the build uses the stored file's id)
UPLOAD_FILE_NAME = "tekshiruv fayli"


@dataclass
class Upload:
    """A parsed upload: what the build would store for this file."""

    sha256: str
    data_class: Provenance
    dataset: DatasetOut
    records: list[tuple[PriceRecord, str]]  # in the build's order (by record key)
    rejected: list[RejectedRow]
    rows_read: int
    conflicts: int  # rows rejected as "Zid narx" (one key, different prices)
    events_without_source: int  # v1.1 event cells dropped for lack of a note and its source (prices kept)


def _csv_bytes(raw: bytes) -> bytes:
    if len(raw) > MAX_BYTES:
        raise UnprocessableData(
            f"Fayl juda katta (ko‘pi bilan {MAX_BYTES // (1024 * 1024)} MB).", code="csv_too_large"
        )
    if not raw.strip():
        raise UnprocessableData("Fayl bo‘sh.", code="csv_empty")
    kind = sniff(raw)
    if kind == "xlsx":
        return xlsx_to_csv(raw)
    if kind == "csv":
        return raw
    if b"\x00" in raw[:65536]:
        raise UnprocessableData("Fayl matnli CSV emas.", code="csv_not_text")
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnprocessableData("Fayl UTF-8 kodlashda bo‘lishi kerak.", code="csv_encoding") from exc
    raise UnprocessableData(
        "Fayl CSV v1 jadvali yoki uning Excel (xlsx) ko‘rinishi bo‘lishi kerak.", code="upload_type"
    )


CONFLICT = "conflicting_price"


def _column(code: str) -> str | None:
    if code == CONFLICT:
        return "price"
    name = code.removeprefix("invalid_")
    return name if name in PRICE_CSV_V1 + PRICE_CSV_EVENTS else None


def parse_upload(raw: bytes, data_class: Provenance, received_on: date) -> Upload:
    """Parse as ingest does; file-level problems (encoding, header, size, row count) raise 422."""
    parsed = parse_price_csv(_csv_bytes(raw), data_class.value, received_on)
    for error in parsed.errors:
        if error.code == "encoding":
            raise UnprocessableData("Fayl UTF-8 kodlashda bo‘lishi kerak.", code="csv_encoding")
        if error.code == "header":
            raise UnprocessableData(
                "CSV v1 sarlavhasi mos emas. Sarlavha aynan shunday bo‘lishi kerak: "
                + ",".join(PRICE_CSV_V1)
                + " (v1.1: oxirida "
                + ",".join(PRICE_CSV_EVENTS)
                + ").",
                code="csv_header",
            )
    if parsed.rows > MAX_ROWS:
        raise UnprocessableData(f"Qatorlar juda ko‘p (ko‘pi bilan {MAX_ROWS}).", code="csv_too_many_rows")
    sha = hashlib.sha256(raw).hexdigest()
    file = SourceFile(UPLOAD_FILE_ID, UPLOAD_FILE_NAME, parsed, data_class.value, sha)
    return Upload(
        sha256=sha,
        data_class=data_class,
        dataset=upload_dataset(file),
        records=sorted(((r, UPLOAD_FILE_ID) for r in parsed.prices), key=lambda x: x[0].key),
        rejected=[
            RejectedRow(line=e.line or 1, reason=e.message, column=_column(e.code)) for e in parsed.errors
        ],
        rows_read=parsed.rows,
        conflicts=sum(e.code == CONFLICT for e in parsed.errors),
        events_without_source=int(parsed.meta.get("events_without_source", "0")),
    )


def load_into_duckdb(up: Upload, monitored: Iterable[Sequence[Any]] = ()) -> duckdb.DuckDBPyConnection:
    """The upload as the build stores it: obs.price_observations, obs.entities, norm.product_keys, the weekday-rule
    calendar, meta.datasets and Registry B membership (obs.monitored_products)."""
    con = duckdb.connect(":memory:")
    create_contract_tables(con)
    d = up.dataset
    write_prices(con, d, up.records, write_ref=False)
    con.execute(  # the file line as the observation id (module docstring)
        "UPDATE obs.price_observations SET observation_id = 'line:' || CAST(_line AS VARCHAR) WHERE dataset_id = ?",
        [d.dataset_id],
    )
    write_calendar(con, d, weekdays=True)
    rows = [tuple(r) for r in monitored]
    if rows:
        con.executemany(
            "INSERT INTO obs.monitored_products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(r[0], str(r[1]), str(r[2]), r[3], r[4], r[5], str(r[6]), r[7], r[8]) for r in rows],
        )
    span = con.execute(
        "SELECT min(obs_date), max(obs_date) FROM obs.price_observations WHERE dataset_id = ?", [d.dataset_id]
    ).fetchone()
    assert span is not None
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [d.dataset_id, d.source_id, d.label, d.data_class, d.observation_kind, span[0], span[1], d.rows,
         json.dumps(d.notes, ensure_ascii=False), d.calendar_id],
    )  # fmt: skip
    return con


LIMIT_DECLARED = (
    "Ma’lumot sinfini fayl yuklovchi e’lon qilgan; tizim uni tekshirmaydi. Kuzatilgan bo‘lmagan sinflarda "
    "sotuvchi va egasi nomlari kod bilan almashtiriladi."
)


def _events_dropped(up: Upload) -> str | None:
    if not up.events_without_source:
        return None
    return (
        f"{up.events_without_source} ta qatordagi omil olib tashlandi: omil izohi va manbasi birga berilmagan. "
        "Bu qatorlarning narxlari saqlandi."
    )


def _template_rows(up: Upload) -> str | None:
    """The template's test row sent back unchanged is counted like any row (verification stays equal to ingest), and
    said."""
    n = sum(1 for r, _ in up.records if r.notes.get("source_row") == template.EXAMPLE["source_row"])
    if not n:
        return None
    return (
        f"Shablondagi SINOV qatori (source_row {template.EXAMPLE['source_row']}) o‘chirilmagan va kuzatuv sifatida "
        "hisoblandi. Uni o‘chirib, faylni qayta tekshiring."
    )


LIMIT_UPLOAD_SUPPLY = (
    "Taklif hajmi qisqarishi va auksion ustamasi mezonlari baholanmadi: CSV v1 da bu ma’lumotlar yo‘q."
)


def _class_label(data_class: Provenance) -> str:
    return f"{DATA_CLASS_LABELS_UZ.get(data_class.value, data_class.value)} — yuklovchi e’lon qilgan"


def _capped(name: str, total: int, shown: int) -> str | None:
    if total <= shown:
        return None
    return f"{name}: jami {total} ta, javobda birinchi {shown} tasi ko‘rsatildi."


def series_count(up: Upload) -> int:
    """Distinct series as the build keys them (market, contract and district are fixed for an upload)."""
    ds = up.dataset.dataset_id
    return len(
        {(r.entity_id, record_product_key(ds, r), r.price_type, r.unit, r.region_id) for r, _ in up.records}
    )


def outside_basket(con: duckdb.DuckDBPyConnection, up: Upload) -> str | None:
    """'716 savati tashqarisida': the file's products that are not in Registry B (essential_goods, confirmed from the
    legal source) for observed classes. Their rows are kept and every other rule applies to them."""
    if up.data_class.value not in data.OBSERVED_FAMILY or not up.records:
        return None
    inside = set(data.load_essential_periods(con, up.dataset.dataset_id))
    ds = up.dataset.dataset_id
    outside = sorted(
        {r.product_id for r, _ in up.records if record_product_key(ds, r) not in inside and r.product_id}
    )
    if not outside:
        return None
    names = ", ".join(catalog.BY_ID[p].uz if p in catalog.BY_ID else p for p in outside)
    return (
        f"716 savati tashqarisida: {names}. Keskin narx tebranishi mezoni (716-son qaror Nizomi) faqat B reyestri "
        "tovarlariga qo‘llanadi; bu tovarlar qatorlari rad etilmadi, boshqa mezonlar baholandi."
    )


def verify_upload(
    raw: bytes,
    data_class: Provenance,
    rules: RuleSet,
    rates: RateTable,
    *,
    received_on: date,
    monitored: Iterable[Sequence[Any]] = (),
) -> UploadVerification:
    up = parse_upload(raw, data_class, received_on)
    n_series = series_count(up)
    if n_series > MAX_SERIES:
        raise UnprocessableData(
            f"Faylda {n_series} ta narx qatori bor; bir tekshiruvda ko‘pi bilan {MAX_SERIES} ta. Faylni bo‘ling.",
            code="upload_too_many_series",
            extra={"max_series": MAX_SERIES, "series": n_series},
        )
    rejected = up.rejected
    if not up.records:
        return UploadVerification(
            data_class=data_class,
            data_class_label=_class_label(data_class),
            file_sha256=up.sha256,
            rows_read=up.rows_read,
            rows_accepted=0,
            rejected=rejected[:MAX_REJECTED_SHOWN],
            rejected_total=len(rejected),
            conflicts_total=up.conflicts,
            series=0,
            episodes=[],
            episodes_total=0,
            signals=[],
            signals_total=0,
            rules=rules.as_list(),
            limitations=[
                LIMIT_DECLARED,
                LIMIT_UPLOAD_SUPPLY,
                *filter(
                    None,
                    [
                        _events_dropped(up),
                        _template_rows(up),
                        _capped("Rad etilgan qatorlar", len(rejected), MAX_REJECTED_SHOWN),
                    ],
                ),
            ],
        )
    con = load_into_duckdb(up, monitored)
    try:
        meta = data.require_dataset(con, up.dataset.dataset_id)
        comp = compute_dataset(con, meta, rules, rates, market_signals=False)
        basket = outside_basket(con, up)
    finally:
        con.close()
    episodes = comp.episodes()
    caps = [
        _capped("Rad etilgan qatorlar", len(rejected), MAX_REJECTED_SHOWN),
        _capped("Epizodlar", len(episodes), MAX_EPISODES_SHOWN),
        _capped("Signallar", len(comp.signals), MAX_SIGNALS_SHOWN),
    ]
    engine_limits = list(comp.limitations)
    if (
        basket is not None
    ):  # the upload's own wording replaces the engine's count of series outside the basket
        engine_limits = [x for x in engine_limits if "(716)" not in x]
    return UploadVerification(
        data_class=data_class,
        data_class_label=_class_label(data_class),
        file_sha256=up.sha256,
        rows_read=up.rows_read,
        rows_accepted=len(up.records),
        rejected=rejected[:MAX_REJECTED_SHOWN],
        rejected_total=len(rejected),
        conflicts_total=up.conflicts,
        series=len(comp.results),
        episodes=episodes[:MAX_EPISODES_SHOWN],
        episodes_total=len(episodes),
        signals=[
            signal_model(d) for d in comp.signals[:MAX_SIGNALS_SHOWN]
        ],  # ranked: the most relevant first
        signals_total=len(comp.signals),
        rules=rules.as_list(),
        limitations=[
            *engine_limits,
            *filter(None, [basket, _events_dropped(up), _template_rows(up)]),
            LIMIT_DECLARED,
            LIMIT_UPLOAD_SUPPLY,
            *filter(None, caps),
        ],
    )

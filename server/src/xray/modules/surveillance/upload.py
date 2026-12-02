"""POST /surveillance/verify-upload: the same engine on an uploaded price observation CSV v1, with line lineage.

CSV v1 header (exactly these columns, any order): date,entity,owner,product,spec,unit,price_type,price,quantity,region,
source_row. UTF-8 (a BOM is accepted), comma-separated, ISO dates. The file carries one declared data class.

Each accepted row becomes one observation with id `line:<n>` (n = 1-based data line, header excluded) in an in-memory
DuckDB that has the snapshot contract's tables, so the computation is exactly the one a run performs. The file has no
official schedule, so its calendar is Monday to Friday plus every day with a row (weekday_assumption): a weekday on which
a series has no row is missing for that series, never a non-trading day. The benchmark is the file's other series.
Supply and auction-premium rules need data CSV v1 does not carry and are not evaluated."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import duckdb
import pandas as pd

from xray.contracts.surveillance import RejectedRow, UploadVerification
from xray.core.errors import UnprocessableData
from xray.core.schemas import OBSERVED_FAMILY, Provenance
from xray.modules.surveillance import data
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import RuleSet
from xray.modules.surveillance.service import compute_dataset, signal_model
from xray.warehouse.contract import create_contract_tables

CSV_COLUMNS = (
    "date",
    "entity",
    "owner",
    "product",
    "spec",
    "unit",
    "price_type",
    "price",
    "quantity",
    "region",
    "source_row",
)
REQUIRED = ("date", "entity", "product", "unit", "price_type", "price")
PRICE_TYPES = frozenset(
    {
        "initial_offered",
        "listed",
        "range_min",
        "range_max",
        "avg_transaction",
        "executed",
        "weighted_avg",
        "average_market",
        "district_average",
        "retail_shelf",
        "receipt_line",
        "simulated",
    }
)
MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000
MAX_REJECTED_SHOWN = 1000
MAX_TEXT = 300
UPLOAD_DATASET = "upload"
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_PRICE = Decimal("99999999999999.9999")  # DECIMAL(18,4)


@dataclass(frozen=True)
class Row:
    line: int
    obs_date: date
    entity: str
    owner: str | None
    product: str
    spec: str | None
    unit: str
    price_type: str
    price: Decimal
    quantity: Decimal | None
    region: str | None
    source_row: str | None


def _decimal(text: str) -> Decimal | None:
    try:
        value = Decimal(text.replace(" ", ""))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _check(fields: dict[str, str], line: int) -> tuple[Row | None, RejectedRow | None]:
    def reject(reason: str, column: str | None = None) -> tuple[None, RejectedRow]:
        return None, RejectedRow(line=line, reason=reason, column=column)

    for name in REQUIRED:
        if not fields[name]:
            return reject("Majburiy qiymat bo‘sh.", name)
    for name, value in fields.items():
        if len(value) > MAX_TEXT:
            return reject(f"Qiymat juda uzun (ko‘pi bilan {MAX_TEXT} belgi).", name)
    if not _ISO_DATE.match(fields["date"]):
        return reject("Sana YYYY-MM-DD ko‘rinishida bo‘lishi kerak.", "date")
    try:
        obs_date = date.fromisoformat(fields["date"])
    except ValueError:
        return reject("Bunday sana yo‘q.", "date")
    if fields["price_type"] not in PRICE_TYPES:
        return reject(
            f"Narx turi noma’lum: {fields['price_type']}. Ruxsat etilgan: {', '.join(sorted(PRICE_TYPES))}.",
            "price_type",
        )
    price = _decimal(fields["price"])
    if price is None:
        return reject("Narx son emas.", "price")
    if price <= 0:
        return reject("Narx musbat bo‘lishi kerak.", "price")
    if price > _MAX_PRICE or -price.as_tuple().exponent > 4:  # type: ignore[operator]
        return reject("Narx ko‘pi bilan 14 butun va 4 kasr raqamli bo‘lishi kerak.", "price")
    quantity: Decimal | None = None
    if fields["quantity"]:
        quantity = _decimal(fields["quantity"])
        if quantity is None or quantity < 0:
            return reject("Miqdor manfiy bo‘lmagan son bo‘lishi kerak.", "quantity")
    return (
        Row(
            line=line,
            obs_date=obs_date,
            entity=fields["entity"],
            owner=fields["owner"] or None,
            product=fields["product"],
            spec=fields["spec"] or None,
            unit=fields["unit"],
            price_type=fields["price_type"],
            price=price,
            quantity=quantity,
            region=fields["region"] or None,
            source_row=fields["source_row"] or None,
        ),
        None,
    )


def parse_csv(raw: bytes) -> tuple[list[Row], list[RejectedRow], int]:
    """(accepted rows, rejected rows, data rows read). File-level problems raise 422."""
    if len(raw) > MAX_BYTES:
        raise UnprocessableData(
            f"Fayl juda katta (ko‘pi bilan {MAX_BYTES // (1024 * 1024)} MB).", code="csv_too_large"
        )
    if b"\x00" in raw:
        raise UnprocessableData("Fayl matnli CSV emas.", code="csv_not_text")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnprocessableData("Fayl UTF-8 kodlashda bo‘lishi kerak.", code="csv_encoding") from exc
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise UnprocessableData("Fayl bo‘sh.", code="csv_empty") from exc
    except csv.Error as exc:
        raise UnprocessableData(f"CSV o‘qib bo‘lmadi: {exc}", code="csv_malformed") from exc
    names = [h.strip().lower() for h in header]
    missing = [c for c in CSV_COLUMNS if c not in names]
    extra = [c for c in names if c not in CSV_COLUMNS]
    if missing or extra or len(set(names)) != len(names):
        raise UnprocessableData(
            "CSV v1 sarlavhasi mos emas. Kerakli ustunlar: "
            + ",".join(CSV_COLUMNS)
            + (f". Yo‘q: {', '.join(missing)}" if missing else "")
            + (f". Ortiqcha: {', '.join(extra)}" if extra else ""),
            code="csv_header",
        )
    rows: list[Row] = []
    rejected: list[RejectedRow] = []
    seen: dict[tuple[object, ...], int] = {}
    read = 0
    line = 0
    try:
        for record in reader:
            line += 1
            if not record or all(not v.strip() for v in record):
                continue
            read += 1
            if read > MAX_ROWS:
                raise UnprocessableData(
                    f"Qatorlar juda ko‘p (ko‘pi bilan {MAX_ROWS}).", code="csv_too_many_rows"
                )
            if len(record) != len(names):
                rejected.append(
                    RejectedRow(
                        line=line, reason=f"Ustunlar soni {len(record)}, {len(names)} bo‘lishi kerak."
                    )
                )
                continue
            fields = {n: v.strip() for n, v in zip(names, record, strict=True)}
            row, problem = _check(fields, line)
            if problem is not None:
                rejected.append(problem)
                continue
            assert row is not None
            identity = (
                row.obs_date,
                row.entity,
                row.owner,
                row.product,
                row.spec,
                row.unit,
                row.price_type,
                row.price,
                row.quantity,
                row.region,
            )
            if identity in seen:
                rejected.append(
                    RejectedRow(line=line, reason=f"Takroriy qator ({seen[identity]}-qator bilan bir xil).")
                )
                continue
            seen[identity] = line
            rows.append(row)
    except csv.Error as exc:
        raise UnprocessableData(
            f"CSV o‘qib bo‘lmadi ({line + 1}-qator atrofida): {exc}", code="csv_malformed"
        ) from exc
    return rows, rejected, read


def _product_key(row: Row) -> str:
    digest = hashlib.sha256(f"{row.product}\x1f{row.spec or ''}\x1f{row.unit}".encode()).hexdigest()[:8]
    return f"{row.product}~{digest}"


def entity_label(entity: str, data_class: Provenance) -> str:
    """Observed sources show the name as published; synthetic and simulated entities get codes."""
    if data_class.value in OBSERVED_FAMILY:
        return entity
    prefix = "V-" if data_class == Provenance.simulation_output else "S-"
    return prefix + hashlib.sha256(entity.encode()).hexdigest()[:6]


def load_into_duckdb(rows: list[Row], data_class: Provenance) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    create_contract_tables(con)
    start = min((r.obs_date for r in rows), default=None)
    end = max((r.obs_date for r in rows), default=None)
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'upload', 'Yuklangan fayl', ?, 'uploaded_price_observations', ?, ?, ?, ?, NULL)",
        [UPLOAD_DATASET, data_class.value, start, end, len(rows), json.dumps(["price observation CSV v1"])],
    )
    owners: dict[str, str | None] = {}
    for r in rows:
        owners.setdefault(r.entity, r.owner)
    for entity, owner in owners.items():
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, 'enterprise', ?, ?, false, NULL, NULL, false)",
            [UPLOAD_DATASET, entity, entity_label(entity, data_class), owner],
        )
    frame = pd.DataFrame(
        {
            "observation_id": [f"line:{r.line}" for r in rows],
            "obs_date": [r.obs_date for r in rows],
            "entity_id": [r.entity for r in rows],
            "owner_id": [r.owner for r in rows],
            "product_id": [r.product for r in rows],
            "product_key": [_product_key(r) for r in rows],
            "spec_label": [r.spec or r.product for r in rows],
            "region_id": [r.region for r in rows],
            "price_type": [r.price_type for r in rows],
            "price": [format(r.price, "f") for r in rows],
            "unit": [r.unit for r in rows],
            "quantity": [format(r.quantity, "f") if r.quantity is not None else None for r in rows],
            "line": [r.line for r in rows],
        }
    )
    con.register("upload_rows", frame)
    con.execute(
        f"""
        INSERT INTO obs.price_observations
        SELECT '{UPLOAD_DATASET}', ?, 'upload', observation_id, CAST(obs_date AS DATE), NULL, 'day', entity_id, owner_id,
               NULL, product_id, product_key, spec_label, 'unspecified', NULL, NULL, NULL, region_id, NULL, price_type,
               CAST(price AS DECIMAL(18,4)), CAST(price AS DOUBLE), 'unspecified', unit, unit,
               CAST(quantity AS DECIMAL(24,6)), CASE WHEN quantity IS NULL THEN NULL ELSE unit END, NULL, 'accepted',
               true, 'upload', line
        FROM upload_rows
        """,
        [data_class.value],
    )
    con.unregister("upload_rows")
    return con


def verify_upload(raw: bytes, data_class: Provenance, rules: RuleSet, rates: RateTable) -> UploadVerification:
    rows, rejected, read = parse_csv(raw)
    sha = hashlib.sha256(raw).hexdigest()
    if not rows:
        return UploadVerification(
            data_class=data_class,
            file_sha256=sha,
            rows_read=read,
            rows_accepted=0,
            rejected=rejected[:MAX_REJECTED_SHOWN],
            series=0,
            episodes=[],
            signals=[],
            rules=rules.as_list(),
        )
    con = load_into_duckdb(rows, data_class)
    try:
        meta = data.require_dataset(con, UPLOAD_DATASET)
        comp = compute_dataset(con, meta, rules, rates, market_signals=False)
    finally:
        con.close()
    return UploadVerification(
        data_class=data_class,
        file_sha256=sha,
        rows_read=read,
        rows_accepted=len(rows),
        rejected=rejected[:MAX_REJECTED_SHOWN],
        series=len(comp.results),
        episodes=comp.episodes(),
        signals=[signal_model(d) for d in comp.signals],
        rules=rules.as_list(),
    )

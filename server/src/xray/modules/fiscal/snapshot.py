"""Fiscal receipts inside an analytical snapshot (called by the snapshot builder, warehouse/build/snapshot.py).

  gather(conn)        reads the operational fiscal store once: files (id, sha256), receipts of both sources with
                      their reliability state, sale lines, merchants and branches
  write(con, inputs)  fills, per source and so per data class (never mixed):
                        meta.datasets        fiscal_receipt_check (observed_public), fiscal_authorized_export
                                             (observed_authorized); rows = projected sale lines, notes = receipt and
                                             line counts and the limitation
                        meta.source_files    every stored file of the source with its sha256
                        fiscal.line_items    every sale line with its reliability state and eligibility
                        obs.entities         one entity per branch (or per merchant without a branch); codes only
                        norm.product_keys    one key per (registry good, MXIK code, normalized unit)
                        obs.price_observations  the daily per-branch, per-SKU receipt-line prices (price_type
                                             receipt_line, market_type retail, freq day) of lines mapped to a registry
                                             good; the retail synchronization detector and surveillance read these
Promotion state (promo): `yes` when the receipt prints a discount on the line or on the receipt, otherwise `unknown`,
never `no` (promo_state; docs/data/FISCAL_RECEIPTS.md section 6). The price is the printed unit price before discounts.
Only sale (Xarid) receipts yield price observations. A line enters analytics only when its receipt is eligible; the
other lines are kept with eligible = false so the impact of exclusions can be shown. Deterministic: inputs are sorted,
nothing reads the clock, and the same stored data gives the same rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import duckdb
from sqlalchemy import Connection, func, select

from xray.core.timeutil import TASHKENT
from xray.db.schema import fiscal, ref, src
from xray.modules.fiscal.canon import PRICE_KIND, merchant_code, normalize_unit
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE, DEMO_SOURCE, MAPPING_DATASET
from xray.modules.sources import products
from xray.modules.sources.adapters.common import unit_label
from xray.warehouse.build.observed import DatasetOut, insert_rows

Q4 = Decimal("0.0001")
LABELS = {
    "soliq_receipt_check": "Ochiq chek tekshiruvi: tahlilchi yuborgan cheklar (namuna, to‘liq qamrov emas)",
    "soliq_fiscal": "Ruxsatli fiskal eksport (Soliq)",
    DEMO_SOURCE: "Namuna ma’lumot: sintetik cheklar (haqiqiy emas)",
}
NOTES = {
    "soliq_receipt_check": (
        "Tahlilchi yuborgan namuna, to‘liq qamrov emas: hudud, do‘kon yoki bozor uchun umumlashtirilmaydi.",
        "Satrlar rasmiy chek sahifasidan (ofd.soliq.uz) qo‘lda ko‘chirilgan; har bir chek o‘z QR havolasi bilan "
        "qayta tekshiriladi. Sotuvchilar kalitli kodlar (M-…), STIR saqlanmaydi.",
    ),
    "soliq_fiscal": ("Ruxsatli eksport fayllaridan (fiscal_export v1).",),
    DEMO_SOURCE: (
        "Sintetik namuna (modules/fiscal/demo.py): haqiqiy chek emas, bozor haqida hech narsa demaydi; kuzatilgan "
        "ma’lumot bilan aralashtirilmaydi.",
    ),
}
PRODUCT_LABELS = {p.id: (p.uz, p.ru) for p in products.PRODUCTS}


def promo_state(line_discount: Decimal | None, receipt_discount: Decimal | None) -> str:
    """A printed discount (on the line or on the receipt) is evidence of a promotion: `yes`. Its absence is not
    evidence of none: a promotion booked as a lowered unit price prints no discount, and a receipt has no field that
    marks a price as promotional. So an undiscounted line is `unknown`, never `no`."""
    printed = (line_discount or 0) > 0 or (receipt_discount or 0) > 0
    return "yes" if printed else "unknown"


@dataclass
class FiscalFile:
    file_id: str
    source_id: str
    name: str
    sha256: str
    bytes: int
    rows: int
    columns: list[str]
    origin_ref: str | None


@dataclass
class FiscalLine:
    source_id: str
    provenance: str
    receipt_id: str
    line_id: str
    line_no: int
    purchased_at: datetime
    merchant: str  # code
    branch_code: str | None
    region_id: str | None
    district: str | None
    product_key: str | None
    classification_code: str | None
    product_name: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    line_total: Decimal
    promo: str  # yes | unknown (promo_state); never no
    reliability_state: str
    eligible: bool
    file_id: str
    record_ref: int


@dataclass
class FiscalInputs:
    files: list[FiscalFile] = field(default_factory=list)
    lines: list[FiscalLine] = field(default_factory=list)
    receipts: dict[str, int] = field(default_factory=dict)  # source -> sale receipts
    provenance: dict[str, str] = field(default_factory=dict)
    watermark: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> dict[str, Any]:
        return {
            "files": [
                {"file_id": f.file_id, "source_id": f.source_id, "name": f.name, "sha256": f.sha256}
                for f in self.files
            ],
            "receipts": dict(sorted(self.receipts.items())),
            "lines": len(self.lines),
            "watermark": self.watermark,
        }


def gather(conn: Connection) -> FiscalInputs:
    out = FiscalInputs()
    sources = tuple(DATASET_BY_SOURCE)
    out.provenance = {
        r.id: r.provenance
        for r in conn.execute(
            select(src.sources.c.id, src.sources.c.provenance).where(src.sources.c.id.in_(sources))
        )
    }
    for r in conn.execute(
        select(src.source_files)
        .where(src.source_files.c.source_id.in_(sources), src.source_files.c.status == "ingested")
        .order_by(src.source_files.c.source_id, src.source_files.c.id)
    ):
        out.files.append(
            FiscalFile(
                str(r.id),
                r.source_id,
                r.original_name,
                r.sha256,
                r.bytes,
                r.row_count or 0,
                list(r.columns or []),
                r.origin_ref,
            )  # fmt: skip
        )
    first_obs = select(
        fiscal.receipt_observations.c.receipt_id,
        fiscal.receipt_observations.c.source_file_id,
        fiscal.receipt_observations.c.record_ref,
        fiscal.receipt_observations.c.raw,
        func.row_number()
        .over(
            partition_by=fiscal.receipt_observations.c.receipt_id, order_by=fiscal.receipt_observations.c.id
        )
        .label("rn"),
    ).subquery()
    q = (
        select(
            fiscal.receipts.c.source_id,
            fiscal.receipts.c.id.label("receipt_id"),
            fiscal.receipts.c.purchased_at,
            fiscal.receipts.c.reliability_state,
            fiscal.receipts.c.eligible_for_analytics,
            fiscal.receipts.c.discount_amount,
            fiscal.merchants.c.tin_pseudonym,
            fiscal.merchant_branches.c.branch_code,
            fiscal.merchant_branches.c.region_id.label("branch_region"),
            fiscal.merchant_branches.c.district,
            fiscal.merchants.c.region_id.label("merchant_region"),
            fiscal.receipt_lines.c.id.label("line_id"),
            fiscal.receipt_lines.c.line_no,
            fiscal.receipt_lines.c.product_key,
            fiscal.receipt_lines.c.classification_code,
            fiscal.receipt_lines.c.product_name,
            fiscal.receipt_lines.c.quantity,
            fiscal.receipt_lines.c.unit,
            fiscal.receipt_lines.c.unit_price,
            fiscal.receipt_lines.c.line_total,
            fiscal.receipt_lines.c.discount,
            first_obs.c.source_file_id,
            first_obs.c.record_ref,
            first_obs.c.raw,
        )
        .join(fiscal.receipt_lines, fiscal.receipt_lines.c.receipt_id == fiscal.receipts.c.id)
        .join(fiscal.merchants, fiscal.merchants.c.id == fiscal.receipts.c.merchant_id)
        .outerjoin(fiscal.merchant_branches, fiscal.merchant_branches.c.id == fiscal.receipts.c.branch_id)
        .join(first_obs, (first_obs.c.receipt_id == fiscal.receipts.c.id) & (first_obs.c.rn == 1))
        .where(fiscal.receipts.c.source_id.in_(sources), fiscal.receipts.c.receipt_kind == PRICE_KIND)
        .order_by(fiscal.receipts.c.source_id, fiscal.receipts.c.id, fiscal.receipt_lines.c.line_no)
    )
    receipts: dict[str, set[str]] = {}
    for r in conn.execute(q):
        receipts.setdefault(r.source_id, set()).add(str(r.receipt_id))
        raw_region = (r.raw or {}).get("region_id")
        out.lines.append(
            FiscalLine(
                source_id=r.source_id,
                provenance=out.provenance.get(r.source_id, ""),
                receipt_id=str(r.receipt_id),
                line_id=str(r.line_id),
                line_no=r.line_no,
                purchased_at=r.purchased_at,
                merchant=merchant_code(r.tin_pseudonym),
                branch_code=r.branch_code,
                region_id=r.branch_region or raw_region or r.merchant_region,
                district=r.district or (r.raw or {}).get("district"),
                product_key=r.product_key,
                classification_code=r.classification_code,
                product_name=r.product_name,
                quantity=r.quantity,
                unit=r.unit,
                unit_price=r.unit_price,
                line_total=r.line_total,
                promo=promo_state(r.discount, r.discount_amount),
                reliability_state=r.reliability_state,
                eligible=bool(r.eligible_for_analytics),
                file_id=str(r.source_file_id),
                record_ref=int(r.record_ref) if str(r.record_ref).isdigit() else 0,
            )
        )
    out.receipts = {k: len(v) for k, v in sorted(receipts.items())}
    history = conn.execute(select(func.max(fiscal.reliability_history.c.id))).scalar()
    mapped = conn.execute(
        select(func.count(), func.max(ref.product_mappings.c.reviewed_at)).where(
            ref.product_mappings.c.dataset_id == MAPPING_DATASET
        )
    ).one()
    out.watermark = {
        "reliability_history_max_id": history,
        "mxik_mappings": mapped[0],
        "mxik_mappings_at": mapped[1].isoformat() if mapped[1] else None,
    }
    return out


def _entity(line: FiscalLine) -> str:
    return f"{line.merchant}/{line.branch_code}" if line.branch_code else line.merchant


def write(
    con: duckdb.DuckDBPyConnection, inputs: FiscalInputs, datasets_by_source: dict[str, str] | None = None
) -> list[DatasetOut]:
    """Project `inputs` into `con`, one dataset per source of `datasets_by_source` (the observed paths by default;
    the synthetic sample passes its own source, into a snapshot of its own)."""
    datasets: list[DatasetOut] = []
    for source_id, dataset_id in sorted(
        (datasets_by_source or DATASET_BY_SOURCE).items(), key=lambda kv: kv[1]
    ):
        lines = [x for x in inputs.lines if x.source_id == source_id]
        if not lines:
            continue
        provenance = inputs.provenance[source_id]
        line_rows: list[list[Any]] = []
        entities: dict[str, list[Any]] = {}
        obs_rows: list[list[Any]] = []
        keys: dict[str, dict[str, Any]] = {}
        for x in sorted(lines, key=lambda x: (x.purchased_at, x.receipt_id, x.line_no)):
            local = x.purchased_at.astimezone(TASHKENT)
            entity = _entity(x)
            line_rows.append([
                x.receipt_id, x.line_id, source_id, provenance, x.purchased_at, local.date(), x.merchant, entity,
                x.region_id, x.product_key, x.classification_code, x.quantity, x.unit, x.unit_price, x.line_total,
                x.reliability_state, x.eligible,
            ])  # fmt: skip
            entities.setdefault(
                entity,
                [dataset_id, entity, "branch" if x.branch_code else "store", entity, x.merchant, False, x.region_id,
                 x.district, False],
            )  # fmt: skip
            norm = normalize_unit(x.unit)
            if x.product_key is None or norm is None:
                continue
            unit, factor = norm
            price = (x.unit_price / factor).quantize(Q4, rounding=ROUND_HALF_EVEN)
            product_id = x.product_key.split("~", 1)[0]
            spec = f"MXIK {x.classification_code}"
            obs_rows.append([
                dataset_id, provenance, source_id, x.line_id, local.date(), local.replace(tzinfo=None), "day",
                entity, x.merchant, x.branch_code, product_id, x.product_key, spec, "retail", None, None, None,
                x.region_id, x.district, "receipt_line", price, float(price), "UZS", unit, unit_label(unit),
                x.quantity * factor, unit, x.promo, x.reliability_state,
                x.eligible and price > 0, x.file_id, x.record_ref,
            ])  # fmt: skip
            k = keys.setdefault(
                x.product_key,
                {"product_id": product_id, "code": x.classification_code, "unit": unit, "names": set(),
                 "lines": 0, "sellers": set(), "first": local.date(), "last": local.date()},
            )  # fmt: skip
            k["names"].add(x.product_name)
            k["lines"] += 1
            k["sellers"].add(x.merchant)
            k["first"] = min(k["first"], local.date())
            k["last"] = max(k["last"], local.date())
        insert_rows(con, "fiscal.line_items", line_rows)
        insert_rows(con, "obs.entities", [entities[e] for e in sorted(entities)])
        insert_rows(con, "obs.price_observations", obs_rows)
        insert_rows(
            con,
            "norm.product_keys",
            [
                [
                    key, dataset_id, k["product_id"],
                    f"{PRODUCT_LABELS.get(k['product_id'], (k['product_id'], ''))[0]} · MXIK {k['code']}",
                    f"{PRODUCT_LABELS.get(k['product_id'], ('', k['product_id']))[1]} · MXIK {k['code']}",
                    json.dumps({"mxik": k["code"]}), k["unit"], unit_label(k["unit"]), "retail", "receipt",
                    json.dumps(sorted(k["names"]), ensure_ascii=False), k["lines"], len(k["sellers"]), k["first"],
                    k["last"],
                    json.dumps(["Chek satri narxi: MXIK kodi va o‘lchov birligi bir xil satrlar solishtiriladi."],
                               ensure_ascii=False),
                ]
                for key, k in sorted(keys.items())
            ],
        )  # fmt: skip
        files = [f for f in inputs.files if f.source_id == source_id]
        for f in files:
            con.execute(
                "INSERT OR IGNORE INTO meta.source_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [f.file_id, dataset_id, f.name, f.sha256, f.bytes, f.rows, json.dumps(f.columns, ensure_ascii=False),
                 "utf-8", f.origin_ref],
            )  # fmt: skip
        d = DatasetOut(
            dataset_id=dataset_id,
            source_id=source_id,
            label=LABELS[source_id],
            data_class=provenance,
            observation_kind="fiscal_line_items",
            freq="day",
            notes=[
                f"{inputs.receipts.get(source_id, 0)} chek, {len(lines)} satr (sotuv cheklari); "
                f"{len(obs_rows)} satr reyestr tovariga MXIK orqali moslashtirilgan va narx qatoriga kirgan.",
                *NOTES[source_id],
            ],
            rows=len(lines),
        )
        start: date = min(x.purchased_at.astimezone(TASHKENT).date() for x in lines)
        end: date = max(x.purchased_at.astimezone(TASHKENT).date() for x in lines)
        con.execute(
            "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [d.dataset_id, d.source_id, d.label, d.data_class, d.observation_kind, start, end, d.rows,
             json.dumps(d.notes, ensure_ascii=False), d.calendar_id],
        )  # fmt: skip
        datasets.append(d)
    return datasets

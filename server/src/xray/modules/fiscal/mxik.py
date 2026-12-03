"""MXIK-to-product mapping for the Registry A and B goods, each mapping with its evidence.

Mappings live in ref.product_mappings under dataset_id `fiscal_mxik` (raw_key = the MXIK code or code prefix; the
`product_key` column holds the registry product id, e.g. `sugar`). A mapping is created only with evidence:
  manual      an analyst mapped a code printed on a real receipt line to a registry good; the evidence is the receipt
              link, the receipt line number and the name printed on the line
  identifier  a code or code prefix looked up in the national catalogue (tasnif.soliq.uz), with its URL, the
              catalogue name and the retrieval date
A line resolves to a product by its exact code first, then by the longest confirmed prefix. Lines without a mapping
stay in the receipt record and in fiscal.line_items, but never enter the product series in obs.*.

The product key of a line is dataset-specific (contract 2.x: a key never spans two datasets):
  product_key(product_id, "<dataset_id> mxik:<code>", normalized unit)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, and_, select
from sqlalchemy.dialects.postgresql import insert

from xray.core.errors import Conflict, UnprocessableData
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import ref, reg
from xray.modules.fiscal.canon import normalize_unit
from xray.modules.sources.adapters.common import product_key

MAPPING_DATASET = "fiscal_mxik"
DATASET_BY_SOURCE = {
    "soliq_fiscal": "fiscal_authorized_export",
    "soliq_receipt_check": "fiscal_receipt_check",
}
# The synthetic sample of /cheklar (demo.py, decision 53): its own source and dataset, class synthetic_evaluation. It
# never enters the operational store or the shared snapshot, so it is not one of the observed paths above.
DEMO_SOURCE = "demo_fiscal"
DEMO_DATASET = "demo_fiscal"


@dataclass(frozen=True)
class Mapping:
    code: str
    product_id: str
    method: str
    status: str
    evidence: dict[str, Any]
    created_at: datetime


def registry_products(conn: Connection) -> dict[str, list[str]]:
    """Product id -> the registries (exchange_listed = A, essential_goods = B) whose live entries map to it."""
    rows = conn.execute(
        select(reg.entries.c.registry_id, reg.entry_products.c.product_id)
        .join(reg.entry_products, reg.entry_products.c.entry_id == reg.entries.c.id)
        .where(reg.entries.c.status != "expired", reg.entry_products.c.status != "rejected")
    ).all()
    out: dict[str, list[str]] = {}
    for registry_id, product_id in rows:
        out.setdefault(product_id, [])
        if registry_id not in out[product_id]:
            out[product_id].append(registry_id)
    return {k: sorted(v) for k, v in sorted(out.items())}


def mappings(conn: Connection, *, include_rejected: bool = False) -> list[Mapping]:
    q = select(ref.product_mappings).where(ref.product_mappings.c.dataset_id == MAPPING_DATASET)
    if not include_rejected:
        q = q.where(ref.product_mappings.c.status != "rejected")
    return [
        Mapping(r.raw_key, r.product_key, r.method, r.status, dict(r.evidence or {}), r.created_at)
        for r in conn.execute(q.order_by(ref.product_mappings.c.raw_key))
    ]


class Resolver:
    """Code -> product id from the confirmed mappings: exact code first, then the longest prefix."""

    def __init__(self, items: list[Mapping]) -> None:
        self.exact: dict[str, str] = {}
        self.prefixes: list[tuple[str, str]] = []
        for m in items:
            if m.status not in ("confirmed", "auto_accepted"):
                continue
            if m.evidence.get("match") == "prefix":
                self.prefixes.append((m.code, m.product_id))
            else:
                self.exact[m.code] = m.product_id
        self.prefixes.sort(key=lambda p: -len(p[0]))

    @classmethod
    def load(cls, conn: Connection) -> Resolver:
        return cls(mappings(conn))

    def product_id(self, code: str | None) -> str | None:
        if not code:
            return None
        if code in self.exact:
            return self.exact[code]
        return next((pid for prefix, pid in self.prefixes if code.startswith(prefix)), None)

    def key(self, dataset_id: str, code: str | None, unit: str) -> str | None:
        pid = self.product_id(code)
        norm = normalize_unit(unit)
        if pid is None or norm is None or not code:
            return None
        return product_key(pid, f"{dataset_id} mxik:{code}", norm[0])


def map_from_receipt(
    conn: Connection,
    *,
    code: str,
    product_id: str,
    receipt_url: str,
    line_no: int,
    printed_name: str,
    actor_id: UUID,
) -> bool:
    """An analyst maps a code printed on a real receipt to a registry good. Returns True when a mapping was created.
    A code already mapped to another product is a conflict, never silently overwritten."""
    if not code.isdigit():
        raise UnprocessableData("MXIK kodi faqat raqamlardan iborat bo‘lishi kerak.", code="mxik_format")
    known = registry_products(conn)
    if product_id not in known:
        raise UnprocessableData(
            "Mahsulot A yoki B reyestrida yo‘q; faqat reyestr tovarlariga moslashtiriladi.",
            code="product_unknown",
        )
    existing = conn.execute(
        select(ref.product_mappings).where(
            and_(ref.product_mappings.c.dataset_id == MAPPING_DATASET, ref.product_mappings.c.raw_key == code)
        )
    ).first()
    if existing is not None and existing.status != "rejected":
        if existing.product_key != product_id:
            raise Conflict(
                f"MXIK {code} allaqachon boshqa tovarga ({existing.product_key}) moslashtirilgan.",
                code="mxik_mapping_conflict",
            )
        return False
    evidence = {
        "match": "exact",
        "source": "receipt_line",
        "receipt_url": receipt_url,
        "line_no": line_no,
        "printed_name": printed_name[:200],
        "registries": known[product_id],
    }
    stmt = insert(ref.product_mappings).values(
        id=uuid7(),
        dataset_id=MAPPING_DATASET,
        raw_key=code,
        product_key=product_id,
        method="manual",
        confidence=Decimal(1),
        status="confirmed",
        evidence=evidence,
        reviewed_by=actor_id,
        reviewed_at=utcnow(),
        note="Tahlilchi haqiqiy chek satridagi MXIK kodini reyestr tovariga moslashtirdi.",
    )
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=["dataset_id", "raw_key"],
            set_={
                "product_key": product_id,
                "method": "manual",
                "status": "confirmed",
                "evidence": evidence,
                "reviewed_by": actor_id,
                "reviewed_at": utcnow(),
            },
        )
    )
    return True

"""Operational reads over schema retail (PostgreSQL): collection runs, source products with their links and decisions,
the identity review queue and precision on the reviewed sample. These are live (a decision shows at once); the
analytical views over the snapshot are in analytics.py."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Connection, func, select

from xray.contracts.retail import (
    IdentityLinkOut,
    LinkDecisionOut,
    MethodPrecisionOut,
    PrecisionOut,
    RetailRunOut,
    ReviewItemOut,
    ReviewQueueOut,
    RowErrorOut,
    SourceProductOut,
)
from xray.core.errors import NotFound
from xray.core.schemas import Page
from xray.core.timeutil import TASHKENT
from xray.db.schema import retail as t
from xray.modules.retail import identity
from xray.modules.retail.snapshot import load_links, load_products

PRECISION_NOTES = {
    "gtin": "GTIN tekshiruv raqami to‘g‘ri va qadoq mos: tasdiqlangan holda yaratiladi; qadoq ziddiyati ko‘rib chiqiladi.",
    "attribute_rules": "Katalog nomi, qadoq va birlik qoidasi: har biri tahlilchi tasdig‘idan o‘tadi.",
    "fuzzy_name": "Faqat o‘xshashlik: har doim ko‘rib chiqiladi.",
}
QUEUE_NOTE = (
    "Aniqlanmagan mahsulotlar narx qatoriga kirmaydi. Nomzodni tasdiqlang yoki rad eting; mos nomzod bo‘lmasa, "
    "katalog tovarini qo‘lda tanlang. Har bir qaror sababi bilan auditga yoziladi."
)


def run_out(r: Any) -> RetailRunOut:
    return RetailRunOut(
        id=str(r["id"]), source_id=r["source_id"], dataset_id=r["dataset_id"], retailer_id=r["retailer_id"],
        origin=r["origin"], file_name=r["file_name"], file_sha256=r["file_sha256"], run_date=r["run_date"],
        status=r["status"], listing_complete=r["listing_complete"], expected_items=r["expected_items"],
        collected_items=r["collected_items"], rejected_rows=r["rejected_rows"], schema_changed=r["schema_changed"],
        failure_reason=r["failure_reason"], errors=[RowErrorOut(**e) for e in r["errors"]],
        submitted_by=r["submitted_by"], created_at=r["created_at"],
    )  # fmt: skip


def runs(conn: Connection, *, retailer_id: str | None, limit: int, offset: int) -> Page[RetailRunOut]:
    where = [t.runs.c.retailer_id == retailer_id] if retailer_id else []
    total = conn.execute(select(func.count()).select_from(t.runs).where(*where)).scalar_one()
    rows = conn.execute(
        select(t.runs).where(*where).order_by(t.runs.c.created_at.desc(), t.runs.c.id.desc()).limit(limit)
        .offset(offset)
    ).mappings()  # fmt: skip
    return Page(items=[run_out(r) for r in rows], total=total, limit=limit, offset=offset)


def run(conn: Connection, run_id: UUID) -> RetailRunOut:
    row = conn.execute(select(t.runs).where(t.runs.c.id == run_id)).mappings().first()
    if row is None:
        raise NotFound("Yig‘ish urinishi topilmadi.", code="run_not_found")
    return run_out(row)


def _history(conn: Connection, link_ids: list[str]) -> dict[str, list[LinkDecisionOut]]:
    out: dict[str, list[LinkDecisionOut]] = defaultdict(list)
    if not link_ids:
        return out
    rows = conn.execute(
        select(t.link_decisions).where(t.link_decisions.c.link_id.in_([UUID(x) for x in link_ids]))
        .order_by(t.link_decisions.c.decided_at, t.link_decisions.c.id)
    ).mappings()  # fmt: skip
    for r in rows:
        out[str(r["link_id"])].append(LinkDecisionOut(decision=r["decision"], reason=r["reason"],
                                                      decided_by=r["decided_by"], decided_at=r["decided_at"]))  # fmt: skip
    return out


def _created(conn: Connection, link_ids: list[str]) -> dict[str, Any]:
    if not link_ids:
        return {}
    return {
        str(r.id): r.created_at
        for r in conn.execute(select(t.identity_links.c.id, t.identity_links.c.created_at)
                              .where(t.identity_links.c.id.in_([UUID(x) for x in link_ids])))
    }  # fmt: skip


def _seen(conn: Connection, ids: list[str]) -> dict[str, tuple[Any, Any]]:
    if not ids:
        return {}
    rows = conn.execute(
        select(t.observations.c.source_product_id, func.min(t.observations.c.observed_at),
               func.max(t.observations.c.observed_at))
        .where(t.observations.c.source_product_id.in_([UUID(x) for x in ids]))
        .group_by(t.observations.c.source_product_id)
    ).all()  # fmt: skip
    return {str(r[0]): (r[1].astimezone(TASHKENT).date(), r[2].astimezone(TASHKENT).date()) for r in rows}


class _State:
    """Products, links with their current statuses and the effective identities, loaded once per request."""

    def __init__(self, conn: Connection) -> None:
        self.products = load_products(conn)
        self.links = load_links(conn)
        self.resolved = identity.resolve(
            self.products,
            [identity.Link(x.id, x.source_product_id, x.relation, x.target_id, x.product_id, x.norm_unit, x.method,
                           x.status) for x in self.links],
        )  # fmt: skip
        self.by_product: dict[str, list[Any]] = defaultdict(list)
        for x in self.links:
            self.by_product[x.source_product_id].append(x)


def _product_out(
    conn: Connection, state: _State, sp_id: str, history: dict[str, list[LinkDecisionOut]],
    created: dict[str, Any], seen: dict[str, tuple[Any, Any]], raw: dict[str, Any],
) -> SourceProductOut:  # fmt: skip
    from xray.modules.retail.names import script_of

    p = state.products[sp_id]
    res = state.resolved[sp_id]
    first, last = seen.get(sp_id, (None, None))
    links = [
        IdentityLinkOut(
            id=x.id, source_product_id=sp_id, relation=x.relation, target_kind=x.target_kind, target_id=x.target_id,
            product_id=x.product_id, norm_unit=x.norm_unit, method=x.method, score=x.score, evidence=x.evidence,
            status=x.status, history=history.get(x.id, []), created_at=created[x.id],
        )
        for x in state.by_product.get(sp_id, [])
    ]  # fmt: skip
    return SourceProductOut(
        id=sp_id, source_id=p.source_id, retailer_id=p.retailer_id, source_sku=p.source_sku,
        gtin=raw.get("gtin_raw"), gtin_status=p.gtin.status, brand=p.brand, product_name=p.product_name,
        name_script=cast(Any, script_of(p.product_name)),
        # as stated in the export's columns, otherwise as read from the name (quantity and unit from one place)
        package_quantity=_qty(raw["package_quantity"] if raw.get("package_quantity") is not None else p.package.quantity),
        package_unit=raw["package_unit"] if raw.get("package_quantity") is not None else p.package.unit,
        norm_unit=p.package.norm_unit, relation=cast(Any, res.relation), product_id=res.product_id, identity_id=res.identity_id,
        links=links, first_seen=first, last_seen=last,
    )  # fmt: skip


def _qty(value: Any) -> str | None:
    """A package quantity without trailing zeros ("2", "0.5"), exact."""
    if value is None:
        return None
    return format(Decimal(str(value)).normalize(), "f")


def _raw(conn: Connection, ids: list[str]) -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    rows = conn.execute(
        select(t.source_products.c.id, t.source_products.c.gtin_raw, t.source_products.c.package_quantity,
               t.source_products.c.package_unit)
        .where(t.source_products.c.id.in_([UUID(x) for x in ids]))
    ).mappings()  # fmt: skip
    return {str(r["id"]): dict(r) for r in rows}


def _products_out(conn: Connection, state: _State, ids: list[str]) -> list[SourceProductOut]:
    link_ids = [x.id for sp in ids for x in state.by_product.get(sp, [])]
    history, created = _history(conn, link_ids), _created(conn, link_ids)
    seen, raw = _seen(conn, ids), _raw(conn, ids)
    return [_product_out(conn, state, sp, history, created, seen, raw.get(sp, {})) for sp in ids]


def product(conn: Connection, source_product_id: UUID) -> SourceProductOut:
    state = _State(conn)
    sp = str(source_product_id)
    if sp not in state.products:
        raise NotFound("Manba mahsuloti topilmadi.", code="source_product_not_found")
    return _products_out(conn, state, [sp])[0]


def products(
    conn: Connection, *, retailer_id: str | None, relation: str | None, limit: int, offset: int
) -> Page[SourceProductOut]:
    state = _State(conn)
    ids = sorted(
        (sp for sp, p in state.products.items()
         if (retailer_id is None or p.retailer_id == retailer_id)
         and (relation is None or state.resolved[sp].relation == relation)),
        key=lambda sp: (state.products[sp].retailer_id, state.products[sp].source_sku, sp),
    )  # fmt: skip
    return Page(items=_products_out(conn, state, ids[offset : offset + limit]), total=len(ids), limit=limit,
                offset=offset)  # fmt: skip


def review_queue(conn: Connection, *, limit: int, offset: int) -> ReviewQueueOut:
    """Unresolved source products, each with its open proposals (best first) and the reason it is unresolved."""
    state = _State(conn)
    ids = sorted(
        (sp for sp, r in state.resolved.items() if r.relation == "UNRESOLVED_MATCH"),
        key=lambda sp: (state.products[sp].retailer_id, state.products[sp].source_sku, sp),
    )
    page = _products_out(conn, state, ids[offset : offset + limit])
    order = {"gtin": 0, "attribute_rules": 1, "analyst": 2, "fuzzy_name": 3, "demo_seed": 4}
    items = []
    for p in page:
        open_links = sorted((x for x in p.links if x.status == "proposed"),
                            key=lambda x: (order.get(x.method, 9), -(x.score or 0.0)))  # fmt: skip
        why = state.resolved[p.id].note_uz
        reason = identity.why_unresolved(state.products[p.id])
        if any(
            x.relation == "EXACT_PRODUCT_MATCH" and "package_conflict_with" in x.evidence for x in open_links
        ):
            reason = (
                "Bir xil GTIN boshqa qadoq bilan ham ro‘yxatda: aniq mahsulot deb tasdiqlanmagan. " + reason
            )
        elif why and why.startswith("bir nechta"):
            reason = "Bir nechta tasdiqlangan katalog tovari: " + why
        items.append(ReviewItemOut(product=p, candidates=open_links, why_uz=reason))
    return ReviewQueueOut(items=items, total=len(ids), note_uz=QUEUE_NOTE)


def precision(conn: Connection) -> PrecisionOut:
    newest = select(
        t.link_decisions.c.link_id, t.link_decisions.c.decision,
        func.row_number().over(partition_by=t.link_decisions.c.link_id,
                               order_by=(t.link_decisions.c.decided_at.desc(), t.link_decisions.c.id.desc()))
        .label("rn"),
    ).subquery()  # fmt: skip
    rows = conn.execute(
        select(newest.c.link_id, t.identity_links.c.method, newest.c.decision)
        .join(t.identity_links, t.identity_links.c.id == newest.c.link_id).where(newest.c.rn == 1)
    ).all()  # fmt: skip
    methods = identity.precision((str(r[0]), r[1], r[2]) for r in rows)
    return PrecisionOut(
        methods=[MethodPrecisionOut(method=cast(Any, m.method), reviewed=m.reviewed, confirmed=m.confirmed, rejected=m.rejected,
                                    precision=m.precision, ci_low=m.ci_low, ci_high=m.ci_high,
                                    note_uz=PRECISION_NOTES[m.method]) for m in methods],
        note_uz="Aniqlik faqat tahlilchi ko‘rib chiqqan bog‘lanishlarda o‘lchanadi (Wilson 95% oralig‘i); "
                "ko‘rib chiqilmagan takliflar hisobga olinmaydi.",
    )  # fmt: skip

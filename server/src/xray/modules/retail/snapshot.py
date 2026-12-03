"""Builder hook: the retail layer of the analytical snapshot (schema `retail`, contracts/retail.py) and its prices in
obs.price_observations.

Session data's snapshot build calls, in this order:
  inputs.retail = gather(conn)                PostgreSQL: runs, source products, observations, links and decisions
  stats["retail"] = write(con, inputs.retail)  after the real observation stages; registers retail_authorized_export
The demo generator (xray.modules.retail.demo) calls the same write() with its own inputs, dataset demo_retail and
register=False (the demo stage writes meta.datasets for it).

write() is a pure function of its inputs (no clock, no network). Per dataset it writes:
  retail.collection_runs   one row per attempt and observation day (a multi-day export is one attempt, many days)
  retail.source_products   every source product with its effective identity (identity.resolve)
  retail.listings          the stated observations, and for every expected product a run did not list the derived
                           state (availability.derive): COLLECTION_FAILED after a failed attempt, NOT_LISTED after a
                           complete listing, UNKNOWN after a partial one
  retail.identity_links    every link with its status; retail.substitutes the derived and curated pairs
  obs.entities, obs.price_observations (retail_shelf), norm.product_keys  for listings with a resolved identity, a
                           readable package and a price the shopper could pay (UNAVAILABLE listings stay out)
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import duckdb
from sqlalchemy import Connection, func, select

from xray.contracts.retail import (
    DEMO_DATASET,
    RETAIL_DATASET,
    RETAIL_SNAPSHOT_DDL,
    RETAIL_SNAPSHOT_SCHEMA,
    RETAIL_SOURCE,
)
from xray.core.timeutil import TASHKENT
from xray.modules.retail import availability, gtin, identity, packs, substitution
from xray.modules.retail.identity import Link, ProductFacts
from xray.modules.retail.names import script_of
from xray.modules.sources.adapters.common import product_key, unit_label
from xray.modules.sources.products import BY_ID
from xray.warehouse.build.observed import DatasetOut, insert_rows

Q4 = Decimal("0.0001")
LABELS = {
    RETAIL_DATASET: "Ruxsatli chakana eksportlar: tarmoqlar yuborgan javon narxlari va mavjudlik",
    DEMO_DATASET: "Namuna ma’lumot: sintetik chakana tarmoqlar (haqiqiy emas)",
}
NOTES = {
    RETAIL_DATASET: (
        "Tahlilchi yuklagan ruxsatli eksportlar (retail_export v1). Javon narxi (e’lon qilingan narx), bajarilgan "
        "savdo narxi emas; chek narxlari alohida to‘plamda.",
        "Onlayn yoki eksportdagi mavjudlik — ro‘yxatdagi holat, ombordagi qoldiq tasdiqlanmagan.",
        "Tarix birinchi yuklangan eksportdan boshlanadi; bo‘sh kunlar to‘ldirilmaydi.",
    ),
    DEMO_DATASET: (
        "Sintetik tarmoqlar, filiallar va mahsulotlar (NAMUNA-, GS1 namoyish prefiksi 952): kuzatilgan ma’lumot bilan "
        "aralashtirilmaydi va haqiqiy deb ko‘rsatilmaydi.",
    ),
}


@dataclass(frozen=True)
class RunIn:
    run_id: str
    retailer_id: str
    origin: str  # upload | collector | demo
    file_name: str | None
    file_sha256: str | None
    status: str  # complete | partial | failed
    listing_complete: bool
    expected_items: int | None
    schema_changed: bool
    failure_reason: str | None
    received_on: date  # Tashkent date of the attempt: the day of a failed attempt


@dataclass(frozen=True)
class ObservationIn:
    id: str
    run_id: str
    source_product_id: str
    source_row: int
    owner_id: str | None
    branch_key: str
    scope: str
    region_id: str | None
    regular_price: Decimal | None
    promotional_price: Decimal | None
    promotion_status: str
    promotion_start: date | None
    promotion_end: date | None
    availability_status: str
    observed_at: datetime
    collected_at: datetime | None
    source_reference: str | None
    quality_status: str = "accepted"
    quality_note: str | None = None


@dataclass(frozen=True)
class LinkIn:
    id: str
    source_product_id: str
    relation: str
    target_kind: str
    target_id: str
    product_id: str | None
    norm_unit: str | None
    method: str
    score: float | None
    evidence: dict[str, Any]
    status: str
    decided_at: datetime | None


@dataclass
class RetailInputs:
    runs: list[RunIn] = field(default_factory=list)
    products: dict[str, ProductFacts] = field(default_factory=dict)
    observations: list[ObservationIn] = field(default_factory=list)
    links: list[LinkIn] = field(default_factory=list)

    def describe(self) -> dict[str, Any]:
        return {
            "runs": sorted(r.run_id for r in self.runs),
            "observations": len(self.observations),
            "links": sorted((link.id, link.status) for link in self.links),
        }


@dataclass
class WriteStats:
    dataset_id: str
    price_rows: int = 0
    listings: int = 0
    derived: int = 0
    products: int = 0
    period_start: date | None = None
    period_end: date | None = None
    dataset: DatasetOut | None = None


# ------------------------------------------------------------------------------------------------------- gather
def gather(conn: Connection) -> RetailInputs:
    from xray.db.schema import retail as t

    inputs = RetailInputs()
    for r in conn.execute(select(t.runs).order_by(t.runs.c.created_at, t.runs.c.id)).mappings():
        inputs.runs.append(RunIn(
            str(r["id"]), r["retailer_id"] or "", r["origin"], r["file_name"], r["file_sha256"], r["status"],
            r["listing_complete"], r["expected_items"], r["schema_changed"], r["failure_reason"],
            r["run_date"] or r["created_at"].astimezone(TASHKENT).date(),
        ))  # fmt: skip
    inputs.products = load_products(conn)
    for o in conn.execute(
        select(t.observations).order_by(t.observations.c.run_id, t.observations.c.source_row)
    ).mappings():
        inputs.observations.append(ObservationIn(
            str(o["id"]), str(o["run_id"]), str(o["source_product_id"]), o["source_row"], o["owner_id"],
            o["branch_key"], o["geographic_scope"], o["region_id"], o["regular_price"], o["promotional_price"],
            o["promotion_status"], o["promotion_start"], o["promotion_end"], o["availability_status"],
            o["observed_at"], o["collected_at"], o["source_reference"], o["quality_status"], o["quality_note"],
        ))  # fmt: skip
    inputs.links = load_links(conn)
    return inputs


def load_products(conn: Connection) -> dict[str, ProductFacts]:
    from xray.db.schema import retail as t

    return {str(p["id"]): facts_from_row(p) for p in conn.execute(select(t.source_products)).mappings()}


def load_links(conn: Connection) -> list[LinkIn]:
    """Every link with its current status: the newest decision, else the status it was created with."""
    from xray.db.schema import retail as t

    out: list[LinkIn] = []
    newest = select(
        t.link_decisions.c.link_id,
        t.link_decisions.c.decision,
        t.link_decisions.c.decided_at,
        func.row_number()
        .over(
            partition_by=t.link_decisions.c.link_id,
            order_by=(t.link_decisions.c.decided_at.desc(), t.link_decisions.c.id.desc()),
        )
        .label("rn"),
    ).subquery()  # fmt: skip
    decisions = {
        str(r.link_id): (r.decision, r.decided_at)
        for r in conn.execute(select(newest).where(newest.c.rn == 1))
    }
    for link in conn.execute(select(t.identity_links).order_by(t.identity_links.c.created_at)).mappings():
        decision = decisions.get(str(link["id"]))
        status = (
            {"confirm": "confirmed", "reject": "rejected"}[decision[0]]
            if decision
            else link["initial_status"]
        )
        out.append(LinkIn(
            str(link["id"]), str(link["source_product_id"]), link["relation"], link["target_kind"], link["target_id"],
            link["product_id"], link["norm_unit"], link["method"],
            None if link["score"] is None else float(link["score"]), dict(link["evidence"]), status,
            decision[1] if decision else None,
        ))  # fmt: skip
    return out


def facts_from_row(p: Any) -> ProductFacts:
    package = packs.read(None if p["package_quantity"] is None else str(p["package_quantity"]), p["package_unit"],
                         p["product_name"])  # fmt: skip
    return ProductFacts(str(p["id"]), p["source_id"], p["retailer_id"], p["source_sku"], gtin.parse(p["gtin_raw"]),
                        p["brand"], p["product_name"], package)  # fmt: skip


# -------------------------------------------------------------------------------------------------------- write
def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {RETAIL_SNAPSHOT_SCHEMA}")
    for ddl in RETAIL_SNAPSHOT_DDL:
        con.execute(ddl.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))


def entity_of(retailer: str, scope: str, branch_key: str, region_id: str | None) -> tuple[str, str]:
    """(entity_id, entity_type). A chain's catalogue price is the chain's; a region's catalogue price is the chain's
    in that region; only a branch price is a branch's."""
    if scope == "branch":
        return f"{retailer}:{branch_key}", "branch"
    if scope == "region":
        return f"{retailer}@{region_id}", "enterprise"
    return retailer, "enterprise"


def _local(ts: datetime) -> datetime:
    return ts.astimezone(TASHKENT)


def write(
    con: duckdb.DuckDBPyConnection,
    inputs: RetailInputs,
    *,
    dataset_id: str = RETAIL_DATASET,
    data_class: str = "observed_authorized",
    source_id: str = RETAIL_SOURCE,
    data_origin: str = "authorized_export",
    register: bool = True,
) -> WriteStats:
    ensure_tables(con)
    stats = WriteStats(dataset_id)
    if not inputs.runs:
        return stats
    links = [Link(x.id, x.source_product_id, x.relation, x.target_id, x.product_id, x.norm_unit, x.method, x.status)
             for x in inputs.links]  # fmt: skip
    resolved = identity.resolve(inputs.products, links)
    runs = {r.run_id: r for r in inputs.runs}

    # attempts by observation day
    days: dict[str, set[date]] = defaultdict(set)
    per_day: Counter[tuple[str, date]] = Counter()
    for o in inputs.observations:
        day = _local(o.observed_at).date()
        days[o.run_id].add(day)
        per_day[(o.run_id, day)] += 1
    pseudo: list[availability.RunFacts] = []
    run_rows: list[list[Any]] = []
    pseudo_of: dict[tuple[str, date], str] = {}
    for r in sorted(inputs.runs, key=lambda r: (r.received_on, r.run_id)):
        for day in sorted(days.get(r.run_id) or {r.received_on}):
            pid = f"{r.run_id}:{day.isoformat()}"
            pseudo_of[(r.run_id, day)] = pid
            pseudo.append(availability.RunFacts(pid, r.retailer_id, day, r.status, r.listing_complete))
            run_rows.append([dataset_id, pid, source_id, r.retailer_id, r.origin, day, r.status, r.listing_complete,
                             r.expected_items, per_day[(r.run_id, day)], r.schema_changed, r.failure_reason,
                             r.run_id])  # fmt: skip

    # entities
    # A branch's owner is the chain unless the export states another owner (a franchise): only a stated owner is
    # verified. Demo entities are never real identities.
    entity_info: dict[str, list[Any]] = {}
    entity_scope: dict[str, tuple[str, str | None, str | None]] = {}
    stated: list[availability.Stated] = []
    obs_entity: dict[str, str] = {}
    for o in inputs.observations:
        retailer = runs[o.run_id].retailer_id
        entity, etype = entity_of(retailer, o.scope, o.branch_key, o.region_id)
        obs_entity[o.id] = entity
        entity_scope.setdefault(entity, (o.scope, o.branch_key or None, o.region_id))
        entity_info.setdefault(entity, [dataset_id, entity, etype, entity, o.owner_id or retailer,
                                        o.owner_id is not None, o.region_id, None,
                                        data_class != "synthetic_evaluation"])  # fmt: skip
        day = _local(o.observed_at).date()
        stated.append(availability.Stated(pseudo_of[(o.run_id, day)], o.source_product_id, entity))
    derived = availability.derive(pseudo, stated)

    listing_rows: list[list[Any]] = []
    obs_rows: list[list[Any]] = []
    keys: dict[str, dict[str, Any]] = {}
    for o in sorted(inputs.observations, key=lambda o: (o.observed_at, o.id)):
        p = inputs.products[o.source_product_id]
        res = resolved[o.source_product_id]
        local = _local(o.observed_at)
        shelf = o.promotional_price if o.promotional_price is not None else o.regular_price
        norm_q = p.package.norm_quantity
        unit_price = (
            (shelf / norm_q).quantize(Q4, rounding=ROUND_HALF_EVEN) if shelf is not None and norm_q else None
        )
        payable = o.availability_status != "UNAVAILABLE"
        in_series = (
            res.relation in ("EXACT_PRODUCT_MATCH", "COMPARABLE_UNIT_PRICE") and unit_price is not None and payable
            and o.quality_status != "excluded"
        )  # fmt: skip
        entity = obs_entity[o.id]
        listing_rows.append([
            dataset_id, data_class, o.id, pseudo_of[(o.run_id, local.date())], o.source_product_id, p.retailer_id,
            o.owner_id, o.branch_key or None, entity, o.scope, o.region_id, local.date(), o.observed_at, o.collected_at,
            o.regular_price, o.promotional_price, shelf, None if unit_price is None else float(unit_price), "UZS",
            o.promotion_status, o.promotion_start, o.promotion_end, o.availability_status, "stated", o.quality_status,
            o.quality_note, o.source_reference, data_origin, in_series, o.run_id, o.source_row,
        ])  # fmt: skip
        if not in_series:
            continue
        assert res.product_id and res.norm_unit and res.identity_id and unit_price is not None
        key = product_key(res.product_id, f"{dataset_id} {res.identity_id}", res.norm_unit)
        promo = {"promotion": "yes", "regular": "no"}.get(o.promotion_status, "unknown")
        obs_rows.append([
            dataset_id, data_class, source_id, o.id, local.date(), local.replace(tzinfo=None), "day", entity,
            entity_info[entity][4], o.branch_key or None, res.product_id, key, p.product_name, "retail", None, None,
            None, o.region_id, None, "retail_shelf", unit_price, float(unit_price), "UZS", res.norm_unit,
            unit_label(res.norm_unit), None, None, promo, o.quality_status, True, o.run_id, o.source_row,
        ])  # fmt: skip
        k = keys.setdefault(key, {"product_id": res.product_id, "identity": res.identity_id, "unit": res.norm_unit,
                                  "names": set(), "rows": 0, "entities": set(), "first": local.date(),
                                  "last": local.date()})  # fmt: skip
        k["names"].add(p.product_name)
        k["rows"] += 1
        k["entities"].add(entity)
        k["first"] = min(k["first"], local.date())
        k["last"] = max(k["last"], local.date())

    for d in derived:
        day = date.fromisoformat(d.run_id.rsplit(":", 1)[1])
        retailer = inputs.products[d.source_product_id].retailer_id
        scope, branch, region = entity_scope[d.entity_id]
        listing_rows.append([
            dataset_id, data_class, f"{d.run_id}|{d.source_product_id}|{d.entity_id}", d.run_id, d.source_product_id,
            retailer, None, branch, d.entity_id, scope, region, day, None, None, None, None, None, None, "UZS",
            "unknown", None, None, d.status, d.basis, "accepted", None, None, data_origin, False,
            d.run_id.rsplit(":", 1)[0], None,
        ])  # fmt: skip

    product_rows = []
    for sp_id, p in sorted(inputs.products.items()):
        res = resolved[sp_id]
        own_key = (product_key(res.product_id, f"{dataset_id} {res.identity_id}", res.norm_unit)
                   if res.product_id and res.norm_unit and res.identity_id else None)  # fmt: skip
        product_rows.append([
            dataset_id, sp_id, p.source_id, p.retailer_id, p.source_sku, p.gtin.gtin14 or p.gtin.raw, p.gtin.status,
            p.brand,
            p.product_name, script_of(p.product_name), p.package.quantity, p.package.unit, p.package.norm_unit,
            p.package.norm_quantity, res.relation, res.identity_id, res.product_id,
            own_key if res.relation != "UNRESOLVED_MATCH" else None,
        ])  # fmt: skip
    link_rows = [
        [dataset_id, x.id, x.source_product_id, x.relation, x.target_kind, x.target_id, x.product_id, x.norm_unit,
         x.method, x.score, x.status, json.dumps(x.evidence, ensure_ascii=False, sort_keys=True), x.decided_at]
        for x in sorted(inputs.links, key=lambda x: x.id)
    ]  # fmt: skip
    in_series_ids = {(r.identity_id, r.product_id, r.norm_unit) for r in resolved.values()
                     if r.relation != "UNRESOLVED_MATCH" and r.identity_id and r.product_id and r.norm_unit}  # fmt: skip
    pairs = substitution.alternatives([(i, pid, u) for i, pid, u in in_series_ids if i and pid and u])
    pairs += substitution.substitutes({(pid, u) for _, pid, u in in_series_ids if pid and u})
    substitute_rows = [[dataset_id, s.relation, s.a_id, s.b_id, s.product_id_a, s.product_id_b, s.norm_unit,
                        s.basis_uz, s.empirical] for s in pairs]  # fmt: skip

    insert_rows(con, "retail.collection_runs", run_rows)
    insert_rows(con, "retail.source_products", product_rows)
    insert_rows(con, "retail.listings", listing_rows)
    insert_rows(con, "retail.identity_links", link_rows)
    insert_rows(con, "retail.substitutes", substitute_rows)
    used_entities = sorted({row[7] for row in obs_rows})
    insert_rows(con, "obs.entities", [entity_info[e] for e in used_entities])
    insert_rows(con, "obs.price_observations", obs_rows)
    insert_rows(con, "norm.product_keys", [
        [key, dataset_id, k["product_id"], f"{BY_ID[k['product_id']].uz} · {sorted(k['names'])[0]}",
         f"{BY_ID[k['product_id']].ru} · {sorted(k['names'])[0]}",
         json.dumps({"identity": k["identity"]}, ensure_ascii=False), k["unit"], unit_label(k["unit"]), "retail",
         "shelf", json.dumps(sorted(k["names"]), ensure_ascii=False), k["rows"], len(k["entities"]), k["first"],
         k["last"],
         json.dumps(["Chakana javon narxi: bir aniq mahsulot (GTIN) yoki tasdiqlangan tarmoq SKU si; qadoqlar o‘lchov "
                     "birligiga keltirilgan."], ensure_ascii=False)]
        for key, k in sorted(keys.items())
    ])  # fmt: skip

    stats.price_rows = len(obs_rows)
    stats.listings = len(listing_rows)
    stats.derived = len(derived)
    stats.products = len(product_rows)
    all_days = [row[11] for row in listing_rows]
    stats.period_start = min(all_days) if all_days else None
    stats.period_end = max(all_days) if all_days else None
    if register:
        files = [r for r in inputs.runs if r.file_sha256]
        for r in files:
            con.execute(
                "INSERT OR IGNORE INTO meta.source_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [r.run_id, dataset_id, r.file_name or r.run_id, r.file_sha256, 0,
                 sum(1 for o in inputs.observations if o.run_id == r.run_id), json.dumps([]), "utf-8", None],
            )  # fmt: skip
        stats.dataset = DatasetOut(dataset_id=dataset_id, source_id=source_id, label=LABELS[dataset_id],
                                   data_class=data_class, observation_kind="retail_observations", freq="day",
                                   notes=[f"{len(inputs.runs)} urinish, {len(inputs.products)} mahsulot, "
                                          f"{len(obs_rows)} narx kuzatuvi narx qatoriga kirgan.", *NOTES[dataset_id]],
                                   rows=len(obs_rows))  # fmt: skip
        con.execute(
            "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [dataset_id, source_id, LABELS[dataset_id], data_class, "retail_observations", stats.period_start,
             stats.period_end, len(obs_rows), json.dumps(stats.dataset.notes, ensure_ascii=False), None],
        )  # fmt: skip
    return stats

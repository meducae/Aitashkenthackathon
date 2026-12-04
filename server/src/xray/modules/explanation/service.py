"""Price explanation runs: compute on the current snapshot, store in ana.explanation_runs / explanation_factors
(append-only), read back exactly as computed."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

import duckdb
from sqlalchemy import Connection, func, select

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.dna import ExplanationOut, ExplanationRequest, ExplanationSummaryOut, FactorOut
from xray.core.errors import NotFound, ServiceUnavailable, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import Page
from xray.db.schema import ana
from xray.modules.explanation.engine import Explanation, explain
from xray.modules.market_dna.service import parameter_set
from xray.modules.observations.units import published_units, to_published
from xray.warehouse.access import current_snapshot, open_snapshot

R = ana.explanation_runs
F = ana.explanation_factors


def store(
    conn: Connection, e: Explanation, created_by: UUID | None = None, job_id: UUID | None = None
) -> UUID:
    out = e.out
    run_id = UUID(out.id)
    conn.execute(
        R.insert().values(
            id=run_id,
            event=e.event,
            product_key=out.product_key,
            scope=e.scope,
            model_spec=e.model_spec,
            benchmark=e.benchmark,
            results=out.model_dump(mode="json", exclude={"factors", "id"}),
            status=e.status,
            input_datasets=e.input_datasets,
            data_class=out.context.provenance.value,
            model_version=out.model_version,
            snapshot_id=out.context.snapshot_id,
            job_id=job_id,
            created_by=created_by,
        )
    )
    if out.factors:
        conn.execute(
            F.insert(),
            [
                {
                    "id": uuid7(),
                    "run_id": run_id,
                    "factor": f.factor,
                    "factor_class": f.factor_class,
                    "evidence_state": f.evidence_state,
                    # Log contributions are stored only when the decomposition is valid (contract of the table).
                    "contribution_log": f.contribution_log if out.decomposition_valid else None,
                    "contribution_pct": f.contribution_pct if out.decomposition_valid else None,
                    "interval": f.interval.model_dump(mode="json") if f.interval else None,
                    "details": f.details,
                    "position": position,
                }
                for position, f in enumerate(out.factors)
            ],
        )
    return run_id


def create(
    conn: Connection, ctx: AnalyticsContext, req: ExplanationRequest, created_by: UUID | None
) -> ExplanationOut:
    e = explain(ctx, req)
    e.out.dna_parameter_set_id = _dna_set(conn, ctx, req, e)
    store(conn, e, created_by)  # stored as computed, in the snapshot's unit
    return in_published_unit(e.out, ctx.duck())


def in_published_unit(out: ExplanationOut, con: duckdb.DuckDBPyConnection | None) -> ExplanationOut:
    """The run as screens show it: a retail series in its source's own unit (observations/units.py), the same unit as
    /monitoring and /tovarlar. Only base_price and unit_label change: the path is in log terms and every level on the
    page is base_price · e^log. The stored run, the engine and exchange series are untouched."""
    if con is None or out.base_price is None:
        return out
    dataset_id = out.context.dataset_id
    unit = published_units(con, [dataset_id]).get((dataset_id, out.product_key))
    shown = to_published(Decimal(repr(out.base_price)), unit) if unit else None
    if unit is None or shown is None:
        return out
    return out.model_copy(update={"base_price": float(shown), "unit_label": unit.label})


def _dna_set(conn: Connection, ctx: AnalyticsContext, req: ExplanationRequest, e: Explanation) -> str | None:
    """The unit's stored DNA parameter set known by the event start (decision 42), or None."""
    if req.entity_id is None:
        return None
    try:
        found = parameter_set(
            conn,
            ctx.duck(),
            dataset_id=req.dataset_id,
            entity_id=req.entity_id,
            product_key=req.product_key,
            price_type=str(e.scope["price_type"]),
            as_of=req.event_start,
        )
    except (NotFound, UnprocessableData):
        return None
    return found.id


def get(conn: Connection, run_id: UUID) -> ExplanationOut:
    row = conn.execute(select(R).where(R.c.id == run_id)).first()
    if row is None:
        raise NotFound("Narx izohi topilmadi.", code="price_explanation_not_found")
    rows = conn.execute(select(F).where(F.c.run_id == run_id)).all()
    # Order of the decomposition: `position` (migration 0005); runs stored before it kept the order in model_spec.
    legacy = {name: i for i, name in enumerate(row.model_spec.get("factor_order", []))}
    factors = sorted(
        rows,
        key=lambda f: (f.position if f.position is not None else legacy.get(f.factor, len(legacy)), f.factor),
    )
    body: dict[str, Any] = dict(row.results)
    body["id"] = str(row.id)
    body["factors"] = [
        FactorOut(
            factor=f.factor,
            factor_class=f.factor_class,
            evidence_state=f.evidence_state,
            contribution_log=f.contribution_log,
            contribution_pct=f.contribution_pct,
            interval=f.interval,
            details=f.details or {},
        )
        for f in factors
    ]
    out = ExplanationOut.model_validate(body)
    try:  # the current snapshot says which unit the series' source publishes; without one the run reads as stored
        snapshot_id, path = current_snapshot()
        con = open_snapshot(snapshot_id, path) if snapshot_id and path else None
    except ServiceUnavailable:
        con = None
    try:
        return in_published_unit(out, con)
    finally:
        if con is not None:
            con.close()


def list_runs(
    conn: Connection, dataset_id: str | None, product_key: str | None, limit: int, offset: int
) -> Page[ExplanationSummaryOut]:
    """Stored runs, newest first (the table is append-only; this only reads it)."""
    where = []
    if dataset_id is not None:
        where.append(R.c.results[("context", "dataset_id")].astext == dataset_id)
    if product_key is not None:
        where.append(R.c.product_key == product_key)
    total = conn.execute(select(func.count()).select_from(R).where(*where)).scalar_one()
    rows = conn.execute(
        select(R).where(*where).order_by(R.c.created_at.desc(), R.c.id.desc()).limit(limit).offset(offset)
    ).all()
    return Page(items=[_summary(r) for r in rows], total=int(total), limit=limit, offset=offset)


def _summary(row: Any) -> ExplanationSummaryOut:
    results: dict[str, Any] = dict(row.results)
    context: dict[str, Any] = dict(results.get("context") or {})
    scope: dict[str, Any] = dict(row.scope or {})
    return ExplanationSummaryOut(
        id=str(row.id),
        created_at=row.created_at,
        dataset_id=str(context.get("dataset_id") or ""),
        dataset_label=context.get("dataset_label"),
        data_class=row.data_class,
        demo=bool(context.get("demo")),
        product_key=row.product_key,
        entity_id=scope.get("entity_id"),
        entity_label=results.get("entity_label"),
        price_type=scope.get("price_type"),
        event_start=results["event_start"],
        event_end=results["event_end"],
        observed_change_pct=results.get("observed_change_pct"),
        expected_change_pct=results.get("expected_change_pct"),
        decomposition_valid=bool(results.get("decomposition_valid")),
        attribution_defensible=results.get("attribution_defensible"),
        snapshot_id=row.snapshot_id,
        model_version=row.model_version,
    )

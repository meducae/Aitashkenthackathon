"""Market DNA service: estimate profiles from the current snapshot, persist them, read them back.

Profiles are versioned by insertion: a new estimate never overwrites an older one (ana.dna_parameters is append-only),
and reads return the latest profile per dataset × entity × product_key × price_type unless history is requested."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import duckdb
from sqlalchemy import Connection, and_, func, or_, select

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.dna import DnaEstimateRequest, DnaParameterOut, DnaProfileOut, Uncertainty
from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import DataContext, Page, Provenance
from xray.db.schema import ana
from xray.modules.market_dna.estimate import MIN_SAMPLE, MODEL_VERSION, Estimator, ProfileDraft
from xray.modules.market_dna.labels import label_for
from xray.modules.screening.stats.common import REGISTRY_SAMPLE, REGISTRY_SAMPLE_LABEL
from xray.modules.screening.stats.obs_series import (
    AsOfCut,
    DatasetInfo,
    entities,
    publication_lags,
    require_dataset,
)
from xray.warehouse.asof import available_from, period_end

MAX_PROFILES = 2000
# GET /market-dna/{entity_id} returns a plain list; above this it refuses and /profiles pages.
MAX_ENTITY_PROFILES = 500

P = ana.dna_profiles
Q = ana.dna_parameters


def _units(con: duckdb.DuckDBPyConnection, req: DnaEstimateRequest) -> list[tuple[str, str, str]]:
    """(entity_id, product_key, price_type) with eligible observations in the request scope, most observed first."""
    clauses = ["dataset_id = ?", "eligible"]
    params: list[Any] = [req.dataset_id]
    if req.entity_id:
        clauses.append(f"entity_id IN ({', '.join('?' for _ in req.entity_id)})")
        params.extend(req.entity_id)
    if req.product_key:
        clauses.append(f"product_key IN ({', '.join('?' for _ in req.product_key)})")
        params.extend(req.product_key)
    if req.window_start:
        clauses.append("obs_date >= ?")
        params.append(req.window_start)
    if req.window_end:
        clauses.append("obs_date <= ?")
        params.append(req.window_end)
    rows = con.execute(
        "SELECT entity_id, product_key, price_type, count(*) FROM obs.price_observations"
        f" WHERE {' AND '.join(clauses)} GROUP BY 1, 2, 3 ORDER BY 4 DESC, 1, 2, 3",
        params,
    ).fetchall()
    return [(str(r[0]), str(r[1]), str(r[2])) for r in rows]


def validate_request(con: duckdb.DuckDBPyConnection, req: DnaEstimateRequest) -> DatasetInfo:
    """422 before any work: unknown dataset (unknown_dataset) or an inverted window (invalid_window)."""
    if req.window_start and req.window_end and req.window_start > req.window_end:
        raise UnprocessableData("window_start window_end dan keyin bo‘lmasligi kerak.", code="invalid_window")
    return require_dataset(con, req.dataset_id)


def estimate_profiles(
    ctx: AnalyticsContext,
    req: DnaEstimateRequest,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[list[ProfileDraft], dict[str, Any]]:
    """Estimate every profile unit in scope. Returns the drafts and a summary (counts, truncation)."""
    con = ctx.duck()
    dataset = validate_request(con, req)
    known = entities(con, req.dataset_id)
    unknown = [e for e in req.entity_id if e not in known]
    units = _units(con, req)
    truncated = max(0, len(units) - MAX_PROFILES)
    units = units[:MAX_PROFILES]
    estimator = Estimator(con, dataset, known, ctx.snapshot_id)
    drafts = []
    for i, (entity_id, product_key, price_type) in enumerate(units):
        draft = estimator.profile(entity_id, product_key, price_type, req.window_start, req.window_end)
        if draft is not None:
            drafts.append(draft)
        if progress and (i + 1) % 10 == 0:
            progress(i + 1, len(units))
    summary = {
        "units": len(units),
        "profiles": len(drafts),
        "truncated_units": truncated,
        "unknown_entities": unknown,
        "snapshot_id": ctx.snapshot_id,
    }
    return drafts, summary


def store_profiles(
    conn: Connection,
    drafts: list[ProfileDraft],
    snapshot_id: str,
    job_id: UUID | None = None,
    created_by: UUID | None = None,
) -> list[UUID]:
    ids = []
    for draft in drafts:
        profile_id = uuid7()
        ids.append(profile_id)
        conn.execute(
            P.insert().values(
                id=profile_id,
                entity_type=draft.entity.entity_type,
                entity_id=draft.entity.entity_id,
                owner_id=draft.entity.owner_id if draft.entity.owner_verified else None,
                product_key=draft.product_key,
                price_type=draft.price_type,
                dataset_id=draft.dataset.dataset_id,
                market_type=draft.market_type,
                geography={"region_id": draft.entity.region_id, "district": draft.entity.district},
                window_start=draft.window_start,
                window_end=draft.window_end,
                profile_type=draft.profile_type,
                observation_freq=draft.observation_freq,
                input_datasets=draft.input_datasets,
                data_class=draft.data_class.value,
                model_version=draft.parameters[0].model_version if draft.parameters else MODEL_VERSION,
                snapshot_id=snapshot_id,
                job_id=job_id,
                created_by=created_by,
            )
        )
        if draft.parameters:
            conn.execute(
                Q.insert(),
                [
                    {
                        "id": uuid7(),
                        "profile_id": profile_id,
                        "parameter_id": p.parameter_id,
                        "component": p.component,
                        "value": p.value,
                        "unit": p.unit,
                        "method": p.method,
                        "source_dataset": p.source_dataset,
                        "period_start": p.period_start,
                        "period_end": p.period_end,
                        "n_obs": p.n_obs,
                        "coverage": p.coverage,
                        "uncertainty": p.uncertainty,
                        "validation": p.validation,
                        "model_version": p.model_version,
                        "status": p.status,
                        "note_uz": p.note_uz,
                    }
                    for p in draft.parameters
                ],
            )
    return ids


# ------------------------------------------------------------------------------------------------ reads


def _context(row: Any) -> DataContext:
    prices = next((d for d in row.input_datasets if d.get("role") == "prices"), row.input_datasets[0])
    dataset_id = str(prices["dataset_id"])
    classes = sorted({str(d.get("data_class")) for d in row.input_datasets})
    return DataContext(
        dataset_id=dataset_id,
        dataset_label=REGISTRY_SAMPLE_LABEL
        if dataset_id == REGISTRY_SAMPLE
        else str(prices.get("label", dataset_id)),
        provenance=Provenance(row.data_class),
        snapshot_id=row.snapshot_id,
        coverage_start=_date(prices.get("coverage_start")),
        coverage_end=_date(prices.get("coverage_end")),
        as_of=row.created_at,
        notes=[f"Kirish ma’lumotlari sinfi: {', '.join(classes)}.", f"Model: {row.model_version}."],
    )


def _date(value: Any) -> date | None:
    return date.fromisoformat(value) if isinstance(value, str) else None


def _parameter(row: Any) -> DnaParameterOut:
    return DnaParameterOut(
        parameter_id=row.parameter_id,
        component=row.component,
        label_uz=label_for(row.parameter_id),
        value=row.value,
        unit=row.unit,
        method=row.method,
        source_dataset=row.source_dataset,
        period_start=row.period_start,
        period_end=row.period_end,
        n_obs=row.n_obs,
        coverage=row.coverage,
        uncertainty=Uncertainty(**row.uncertainty) if row.uncertainty else None,
        validation=row.validation,
        model_version=row.model_version,
        status=row.status,
        note_uz=row.note_uz,
        min_n=MIN_SAMPLE[row.parameter_id][0] if row.parameter_id in MIN_SAMPLE else None,
        min_n_basis=MIN_SAMPLE[row.parameter_id][1] if row.parameter_id in MIN_SAMPLE else None,
    )


COMPONENT_ORDER = (
    "price_behavior",
    "sensitivity",
    "pass_through",
    "rigidity",
    "competition",
    "chain",
    "local",
)


def _profile(row: Any, params: list[Any]) -> DnaProfileOut:
    prices = next((d for d in row.input_datasets if d.get("role") == "prices"), row.input_datasets[0])
    parameters = [_parameter(p) for p in params]
    missing = [
        c
        for c in COMPONENT_ORDER
        if not [p for p in parameters if p.component == c]
        or all(p.status == "not_identifiable" for p in parameters if p.component == c)
    ]
    return DnaProfileOut(
        id=str(row.id),
        context=_context(row),
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        entity_label=str(prices.get("entity_label") or row.entity_id),
        owner_id=row.owner_id,
        product_key=row.product_key,
        price_type=row.price_type,
        geography=dict(row.geography or {}),
        market_type=row.market_type,
        profile_type=row.profile_type,
        observation_freq=row.observation_freq,
        window_start=row.window_start,
        window_end=row.window_end,
        parameters=parameters,
        missing_components=missing,
    )


def _with_parameters(conn: Connection, rows: list[Any]) -> list[DnaProfileOut]:
    if not rows:
        return []
    params = conn.execute(
        select(Q).where(Q.c.profile_id.in_([r.id for r in rows])).order_by(Q.c.profile_id, Q.c.id)
    ).all()
    by_profile: dict[Any, list[Any]] = {}
    for p in params:
        by_profile.setdefault(p.profile_id, []).append(p)
    return [_profile(r, by_profile.get(r.id, [])) for r in rows]


def _legacy_dataset() -> Any:
    """The profiled dataset of a profile stored before migration 0005 (dataset_id NULL): its first input dataset."""
    return P.c.input_datasets[0]["dataset_id"].astext


def _dataset_of() -> Any:
    return func.coalesce(P.c.dataset_id, _legacy_dataset())


def _dataset_is(dataset_id: str) -> Any:
    """Indexed on dataset_id; the JSON path only for rows stored before migration 0005."""
    return or_(P.c.dataset_id == dataset_id, and_(P.c.dataset_id.is_(None), _legacy_dataset() == dataset_id))


def list_profiles(
    conn: Connection,
    *,
    entity_id: str | None,
    product_key: str | None,
    dataset_id: str | None,
    price_type: str | None,
    latest: bool,
    limit: int,
    offset: int,
) -> Page[DnaProfileOut]:
    conditions = []
    if entity_id:
        conditions.append(P.c.entity_id == entity_id)
    if product_key:
        conditions.append(P.c.product_key == product_key)
    if price_type:
        conditions.append(P.c.price_type == price_type)
    if dataset_id:
        conditions.append(_dataset_is(dataset_id))
    where = and_(*conditions) if conditions else None
    rank = (
        func.row_number()
        .over(
            partition_by=(_dataset_of(), P.c.entity_id, P.c.product_key, P.c.price_type),
            order_by=(P.c.created_at.desc(), P.c.id.desc()),
        )
        .label("rank")
    )
    inner = select(P, rank)
    if where is not None:
        inner = inner.where(where)
    sub = inner.subquery()
    query = select(sub)
    if latest:
        query = query.where(sub.c.rank == 1)
    total = conn.execute(select(func.count()).select_from(query.subquery())).scalar_one()
    rows = conn.execute(
        query.order_by(sub.c.entity_id, sub.c.product_key, sub.c.price_type, sub.c.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page[DnaProfileOut](
        items=_with_parameters(conn, list(rows)), total=total, limit=limit, offset=offset
    )


def set_known_from(window_end: date, freq: str, lags: dict[str, tuple[int | None, str | None]]) -> date:
    """The first day every input of a stored set was known: for each input dataset (prices, factors, wholesale), the
    window's last day plus that dataset's stated or observed lag, else the end of the window's period
    (xray.warehouse.asof). The window's last day, not its period start, is where a stated lag counts from: rows inside
    the last period carry later dates than its start."""
    last_day = period_end(window_end, freq) - timedelta(days=1)
    return max(available_from(last_day, "day", lag, kind).available_from for lag, kind in lags.values())


def select_set(rows: list[Any], price_type: str | None, known: Callable[[Any], bool] | None) -> Any:
    """The newest set (rows ordered newest first) among those known; the price type is decided on every stored set,
    so a date never picks a type for a caller who named none."""
    types = sorted({str(r.price_type) for r in rows})
    if price_type is None and len(types) > 1:
        raise UnprocessableData(
            "Bir nechta narx turining parametrlari bor: price_type ni tanlang (turlar aralashtirilmaydi).",
            code="price_type_required",
            extra={"known": ", ".join(types)},
        )
    for row in rows:
        if known is None or known(row):
            return row
    return None


def parameter_set(
    conn: Connection,
    con: duckdb.DuckDBPyConnection | None,
    *,
    dataset_id: str,
    entity_id: str,
    product_key: str,
    price_type: str | None,
    as_of: date | None,
) -> DnaProfileOut:
    """Decision 42: the stored parameter set of one unit and product that explanation, simulation and the hypothesis
    engine reuse by its id. The newest set wins; with `as_of` (which needs the snapshot `con`), only a set every input
    of which was known by then qualifies (`set_known_from`), so no reader gets parameters estimated from rows it could
    not have known. Each parameter keeps its state (observed, estimated, assumed for simulation, not identifiable)."""
    conditions = [P.c.entity_id == entity_id, P.c.product_key == product_key, _dataset_is(dataset_id)]
    if price_type:
        conditions.append(P.c.price_type == price_type)
    rows = list(
        conn.execute(select(P).where(and_(*conditions)).order_by(P.c.created_at.desc(), P.c.id.desc())).all()
    )
    known: Callable[[Any], bool] | None = None
    if as_of is not None and rows:
        if con is None:
            raise ValueError("as_of needs the snapshot connection")
        cut = AsOfCut.of(con, as_of)
        assert cut is not None  # as_of is set
        inputs = sorted({str(d["dataset_id"]) for r in rows for d in r.input_datasets} | {dataset_id})
        lags = publication_lags(con, cut, inputs)

        def known(row: Any) -> bool:
            used = {str(d["dataset_id"]) for d in row.input_datasets} | {dataset_id}
            return set_known_from(row.window_end, row.observation_freq, {d: lags[d] for d in used}) <= as_of

    found = select_set(rows, price_type, known)
    if found is None:
        when = f" {as_of:%d.%m.%Y} holatiga" if as_of else ""
        raise NotFound(
            f"Bu birlik va mahsulot uchun{when} saqlangan DNK parametrlari yo‘q (POST /market-dna/estimate).",
            code="dna_parameters_not_found",
        )
    return _with_parameters(conn, [found])[0]


def get_profile(conn: Connection, profile_id: UUID) -> DnaProfileOut:
    row = conn.execute(select(P).where(P.c.id == profile_id)).first()
    if row is None:
        raise NotFound("DNK profili topilmadi.", code="dna_profile_not_found")
    return _with_parameters(conn, [row])[0]


def entity_profiles(conn: Connection, entity_id: str, dataset_id: str | None) -> list[DnaProfileOut]:
    page = list_profiles(
        conn,
        entity_id=entity_id,
        product_key=None,
        dataset_id=dataset_id,
        price_type=None,
        latest=True,
        limit=MAX_ENTITY_PROFILES,
        offset=0,
    )
    total = page.total or 0  # list_profiles always counts
    if total > len(page.items):  # never a silently truncated list
        raise UnprocessableData(
            f"Birlikda {total} ta profil bor; ro‘yxat {MAX_ENTITY_PROFILES} tagacha. "
            "/market-dna/profiles?entity_id=… sahifalab o‘qing.",
            code="too_many_profiles",
            extra={"total": str(total)},
        )
    return page.items

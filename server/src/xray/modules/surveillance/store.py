"""Persisted surveillance runs (ana.screening_runs, method uzex_daily_surveillance), their episodes
(ana.price_episodes) and signals (ana.signals, shared with the cartel screens: every query here is restricted to this
method's runs). Lists read the newest succeeded run of a dataset on the current snapshot.

ana.signals mapping: metrics = observed, threshold, baseline, method, rule id and version, recommendation;
reliability = data quality; entities = the subject series; evidence_refs = {"observation_ids": [...]}."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Select, and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on

from xray.contracts.surveillance import (
    Episode,
    EpisodeQuery,
    SignalClassCounts,
    SignalQuery,
    SurveillanceOverview,
    SurveillanceRunOut,
    SurveillanceSignal,
)
from xray.core.ids import uuid7
from xray.core.schemas import DATA_CLASS_LABELS_UZ, Page, Provenance
from xray.core.timeutil import utcnow
from xray.db.schema import ana
from xray.modules.surveillance.rules import METHOD_ID, RuleSet
from xray.modules.surveillance.service import METHOD_VERSION, Computation, episode_model, episode_signal_ids

JOB_KIND = "surveillance.run"
ALL_DAILY = "all_daily"  # job payload scope: every daily dataset of the current snapshot

CHUNK = 1000


def create_run(
    conn: Connection,
    *,
    snapshot_id: str,
    dataset_id: str,
    rules: RuleSet,
    job_id: UUID | None,
    triggered_by: UUID | None,
) -> UUID:
    run_id = uuid7()
    conn.execute(
        ana.screening_runs.insert().values(
            id=run_id,
            snapshot_id=snapshot_id,
            method_id=METHOD_ID,
            method_version=METHOD_VERSION,
            dataset_id=dataset_id,
            params={
                "rule_versions": rules.versions(),
                "rules": {r.rule_id: r.params for r in rules.as_list()},
            },
            status="running",
            job_id=job_id,
            triggered_by=triggered_by,
            started_at=utcnow(),
        )
    )
    return run_id


def finish_run(
    conn: Connection,
    run_id: UUID,
    status: str,
    *,
    stats: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        ana.screening_runs.update()
        .where(ana.screening_runs.c.id == run_id)
        .values(status=status, stats=stats or {}, error=error, finished_at=utcnow())
    )


def save_computation(conn: Connection, run_id: UUID, comp: Computation) -> dict[str, int]:
    signal_ids = {d.signal_key: uuid7() for d in comp.signals}
    signal_ids_of = episode_signal_ids(comp.signals, {k: str(v) for k, v in signal_ids.items()})
    episodes: list[dict[str, Any]] = []
    for r in comp.results:
        s = r.series
        for span in r.episodes:
            e = episode_model(r, span, comp.params, comp.rules, freshness=comp.freshness)
            episodes.append(
                {
                    "id": uuid7(),
                    "run_id": run_id,
                    "episode_key": e.episode_key,
                    "dataset_id": e.dataset_id,
                    "data_class": e.data_class,
                    "series_key": e.series_key,
                    "entity_id": e.entity_id,
                    "owner_id": s.owner_id,
                    "product_key": e.product_key,
                    "price_type": e.price_type,
                    "mode": e.mode,
                    "before_date": e.before_date,
                    "start_date": e.start_date,
                    "end_date": e.end_date,
                    "before_price": e.before_price,
                    "end_price": e.end_price,
                    "cumulative_pct": e.cumulative_pct,
                    "increases": e.increases,
                    "observed_days": e.observed_days,
                    "calendar_days": e.calendar_days,
                    "missing_trading_days": e.missing_trading_days,
                    "status": e.status,
                    "rule_version": e.rule_version,
                    "evidence_refs": {
                        "observation_ids": e.observation_ids,
                        "entity_label": s.entity_label,
                        "spec_label": s.spec_label,
                        "price_unit_label": s.price_unit_label,
                        "last_observation_date": (
                            e.last_observation_date.isoformat() if e.last_observation_date else None
                        ),
                        "stale": e.stale,
                        "signal_ids": signal_ids_of(e),
                    },
                }
            )
    for i in range(0, len(episodes), CHUNK):
        conn.execute(ana.price_episodes.insert(), episodes[i : i + CHUNK])
    signals: list[dict[str, Any]] = []
    for rank, d in enumerate(comp.signals, start=1):
        signals.append(
            {
                "id": signal_ids[d.signal_key],
                "run_id": run_id,
                "signal_key": d.signal_key,
                "kind": d.kind,
                "dataset_id": d.dataset_id,
                "provenance": d.data_class,
                "product_key": d.product_key,
                "region_id": None,
                "direction": d.direction,
                "period_start": d.start_date,
                "period_end": d.end_date,
                "selected_date": None,
                "title": d.title,
                "metrics": {
                    "observed": d.observed,
                    "threshold": d.threshold,
                    "baseline": d.baseline,
                    "method": d.method,
                    "rule_id": d.rule_id,
                    "rule_version": d.rule_version,
                    "recommendation_uz": d.recommendation_uz,
                    "series_key": d.series_key,
                    "price_type": d.price_type,
                },
                "entities": (
                    [
                        {
                            "entity_id": d.entity_id,
                            "entity_label": d.entity_label,
                            "series_key": d.series_key,
                            "price_type": d.price_type,
                            "role": "subject",
                        }
                    ]
                    if d.entity_id
                    else []
                ),
                "priority_rank": rank,
                "priority_tier": d.priority_tier,
                "priority_components": {
                    "tier": d.priority_tier,
                    "tier_basis": f"{d.kind}: {d.rule_id} v{d.rule_version}",
                    "magnitude": d.magnitude,
                    "note": "Tartib — daraja, so‘ng kattalik; ehtimol emas.",
                },
                "reliability": d.data_quality,
                "alternatives": d.alternatives,
                "evidence_refs": {"observation_ids": d.evidence_ids},
            }
        )
    for i in range(0, len(signals), CHUNK):
        conn.execute(ana.signals.insert(), signals[i : i + CHUNK])
    return comp.counts()


def latest_run_id(conn: Connection, dataset_id: str, snapshot_id: str) -> UUID | None:
    r = ana.screening_runs.c
    return conn.execute(
        select(r.id)
        .where(
            r.method_id == METHOD_ID,
            r.dataset_id == dataset_id,
            r.snapshot_id == snapshot_id,
            r.status == "succeeded",
        )
        .order_by(r.finished_at.desc(), r.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def active_run_job(conn: Connection, dataset_id: str | None) -> Any:
    """A queued or running surveillance job covering this request, if any (a second request returns it, not a
    duplicate). dataset_id None is the all-daily-datasets scope. A dataset is also covered by a *queued* all-daily job
    (a running one has already pinned its snapshot and may be past the dataset)."""
    from xray.db.schema.ops import jobs

    all_daily = jobs.c.payload["scope"].astext == ALL_DAILY
    covers = (
        all_daily
        if dataset_id is None
        else or_(
            jobs.c.payload["dataset_id"].astext == dataset_id, and_(all_daily, jobs.c.status == "queued")
        )
    )
    return conn.execute(
        select(jobs.c.id, jobs.c.status)
        .where(jobs.c.kind == JOB_KIND, jobs.c.status.in_(("queued", "running")), covers)
        .order_by(jobs.c.created_at.desc())
        .limit(1)
    ).first()


def fail_leftover_runs(conn: Connection, job_id: UUID) -> int:
    """Runs of this job still 'running' from an earlier attempt (its worker died between transactions)."""
    r = ana.screening_runs.c
    return (
        conn.execute(
            ana.screening_runs.update()
            .where(r.method_id == METHOD_ID, r.job_id == job_id, r.status == "running")
            .values(status="failed", error={"reason": "worker_lost"}, finished_at=utcnow())
        ).rowcount
        or 0
    )


def _effective_status(run_status: str, job_status: str | None) -> str:
    """A run follows its job: a run left 'running' by a job that has failed or was cancelled reports the job's
    status (the worker died between the run's two transactions)."""
    if run_status == "running" and job_status in ("failed", "cancelled"):
        return job_status
    return run_status


def list_runs(conn: Connection, dataset_id: str, limit: int = 20) -> list[SurveillanceRunOut]:
    from xray.db.schema.ops import jobs

    r = ana.screening_runs.c
    rows = (
        conn.execute(
            select(ana.screening_runs, jobs.c.status.label("job_status"))
            .select_from(ana.screening_runs.outerjoin(jobs, jobs.c.id == r.job_id))
            .where(r.method_id == METHOD_ID, r.dataset_id == dataset_id)
            .order_by(r.created_at.desc(), r.id.desc())
            .limit(limit)
        )
        .mappings()
        .all()
    )
    return [
        SurveillanceRunOut(
            id=str(row["id"]),
            dataset_id=row["dataset_id"],
            status=_effective_status(row["status"], row["job_status"]),  # type: ignore[arg-type]
            snapshot_id=row["snapshot_id"],
            rule_versions=dict((row["params"] or {}).get("rule_versions", {})),
            counts={k: int(v) for k, v in (row["stats"] or {}).items() if isinstance(v, int)},
            started_at=row["started_at"].isoformat() if row["started_at"] else None,
            finished_at=row["finished_at"].isoformat() if row["finished_at"] else None,
        )
        for row in rows
    ]


def _episode(row: Any) -> Episode:
    refs = row["evidence_refs"] or {}
    return Episode(
        id=str(row["id"]),
        episode_key=row["episode_key"],
        dataset_id=row["dataset_id"],
        data_class=row["data_class"],
        series_key=row["series_key"],
        entity_id=row["entity_id"],
        entity_label=refs.get("entity_label", row["entity_id"]),
        product_key=row["product_key"],
        price_type=row["price_type"],
        mode=row["mode"],
        before_date=row["before_date"],
        start_date=row["start_date"],
        end_date=row["end_date"],
        before_price=row["before_price"],
        end_price=row["end_price"],
        cumulative_pct=row["cumulative_pct"],
        increases=row["increases"],
        observed_days=row["observed_days"],
        calendar_days=row["calendar_days"],
        missing_trading_days=row["missing_trading_days"],
        status=row["status"],
        rule_version=row["rule_version"],
        observation_ids=list(refs.get("observation_ids", [])),
        # runs stored before these fields existed have neither: unknown, not stale
        last_observation_date=refs.get("last_observation_date"),
        stale=bool(refs.get("stale", False)),
        signal_ids=list(refs.get("signal_ids", [])),
    )


def _page(conn: Connection, stmt: Select[Any], limit: int, offset: int) -> tuple[list[Any], int]:
    total = conn.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = conn.execute(stmt.limit(limit).offset(offset)).mappings().all()
    return list(rows), int(total)


def episodes_page(
    conn: Connection, run_id: UUID | None, q: EpisodeQuery, allowed: Sequence[str] | None = None
) -> Page[Episode]:
    """allowed: the product keys of the query's scope (scope.py); None keeps every product."""
    if run_id is None:
        return Page[Episode](items=[], total=0, limit=q.limit, offset=q.offset)
    e = ana.price_episodes.c
    cond = [e.run_id == run_id]
    if allowed is not None:
        cond.append(e.product_key.in_(allowed))
    if q.product_key:
        cond.append(e.product_key.in_(q.product_key))
    if q.entity_id:
        cond.append(e.entity_id.in_(q.entity_id))
    if q.status:
        cond.append(e.status == q.status)
    if q.min_cumulative_pct is not None:
        cond.append(e.cumulative_pct >= q.min_cumulative_pct)
    if q.date_from:
        cond.append(e.end_date >= q.date_from)
    if q.date_to:
        cond.append(e.start_date <= q.date_to)
    stmt = (
        select(ana.price_episodes)
        .where(and_(*cond))
        .order_by(e.start_date.desc(), e.cumulative_pct.desc(), e.series_key)
    )
    rows, total = _page(conn, stmt, q.limit, q.offset)
    return Page[Episode](items=[_episode(r) for r in rows], total=total, limit=q.limit, offset=q.offset)


def _signal(row: Any) -> SurveillanceSignal:
    m = row["metrics"] or {}
    entity = (row["entities"] or [{}])[0] if row["entities"] else {}
    return SurveillanceSignal(
        id=str(row["id"]),
        signal_key=row["signal_key"],
        kind=row["kind"],
        data_class=row["provenance"],
        title=row["title"],
        entity_id=entity.get("entity_id"),
        entity_label=entity.get("entity_label"),
        series_key=m.get("series_key"),
        price_type=m.get("price_type"),
        product_key=row["product_key"],
        start_date=row["period_start"],
        end_date=row["period_end"],
        observed=m.get("observed", {}),
        threshold=m.get("threshold", {}),
        baseline=m.get("baseline", {}),
        method=m.get("method", ""),
        rule_version=f"{m.get('rule_id')} v{m.get('rule_version')}",
        data_quality=row["reliability"] or {},
        alternatives=row["alternatives"] or [],
        recommendation_uz=m.get("recommendation_uz", ""),
        evidence_observation_ids=list((row["evidence_refs"] or {}).get("observation_ids", [])),
        priority_tier=row["priority_tier"],
    )


def signals_page(
    conn: Connection, run_id: UUID | None, q: SignalQuery, allowed: Sequence[str] | None = None
) -> Page[SurveillanceSignal]:
    """allowed: the product keys of the query's scope (scope.py); None keeps every product."""
    if run_id is None:
        return Page[SurveillanceSignal](items=[], total=0, limit=q.limit, offset=q.offset)
    s = ana.signals.c
    cond = [s.run_id == run_id]
    if allowed is not None:
        cond.append(s.product_key.in_(allowed))
    if q.kind:
        cond.append(s.kind.in_(q.kind))
    if q.product_key:
        cond.append(s.product_key.in_(q.product_key))
    if q.entity_id:
        cond.append(or_(*[s.entities.contains([{"entity_id": e}]) for e in q.entity_id]))
    if q.tier:
        cond.append(s.priority_tier == q.tier)
    if q.date_from:
        cond.append(s.period_end >= q.date_from)
    if q.date_to:
        cond.append(s.period_start <= q.date_to)
    stmt = select(ana.signals).where(and_(*cond)).order_by(s.priority_rank, s.id)
    rows, total = _page(conn, stmt, q.limit, q.offset)
    return Page[SurveillanceSignal](
        items=[_signal(r) for r in rows], total=total, limit=q.limit, offset=q.offset
    )


def get_signal(conn: Connection, signal_id: UUID) -> SurveillanceSignal | None:
    row = (
        conn.execute(
            select(ana.signals)
            .join(ana.screening_runs, ana.screening_runs.c.id == ana.signals.c.run_id)
            .where(ana.signals.c.id == signal_id, ana.screening_runs.c.method_id == METHOD_ID)
        )
        .mappings()
        .first()
    )
    return _signal(row) if row else None


def resolve_ids(
    conn: Connection, run_id: UUID | None, episode_keys: Sequence[str], signal_keys: Sequence[str]
) -> tuple[dict[str, str], dict[str, str]]:
    """Stored ids of live-computed episodes and signals, so the enterprise page links to the persisted records."""
    if run_id is None:
        return {}, {}
    eps = {}
    if episode_keys:
        eps = {
            k: str(i)
            for k, i in conn.execute(
                select(ana.price_episodes.c.episode_key, ana.price_episodes.c.id).where(
                    ana.price_episodes.c.run_id == run_id,
                    ana.price_episodes.c.episode_key.in_(list(episode_keys)),
                )
            ).all()
        }
    sigs = {}
    if signal_keys:
        sigs = {
            k: str(i)
            for k, i in conn.execute(
                select(ana.signals.c.signal_key, ana.signals.c.id).where(
                    ana.signals.c.run_id == run_id, ana.signals.c.signal_key.in_(list(signal_keys))
                )
            ).all()
        }
    return eps, sigs


TIERS = ("high", "medium", "low", "info")
STATES = ("new", "reviewing", "escalated", "dismissed")


def overview(conn: Connection, snapshot_id: str, datasets: Sequence[tuple[str, str]]) -> SurveillanceOverview:
    """The command center's signal counts (GET /surveillance/overview): over the latest succeeded run of each daily
    dataset of the snapshot (datasets: (dataset_id, data class) from the snapshot), by the class each signal carries.
    A class is never summed with another; a class with daily data but no signals reports zeros."""
    r = ana.screening_runs.c
    latest = conn.execute(
        select(r.dataset_id, r.id, r.finished_at)
        .where(
            r.method_id == METHOD_ID,
            r.snapshot_id == snapshot_id,
            r.status == "succeeded",
            r.dataset_id.in_([d for d, _ in datasets]),
        )
        .order_by(r.dataset_id, r.finished_at.desc(), r.id.desc())
        .ext(distinct_on(r.dataset_id))
    ).all()  # the same choice as latest_run_id, for every dataset at once
    ran = {row.dataset_id: row for row in latest}
    s, st = ana.signals.c, ana.signal_states.c
    counts: dict[tuple[str, str, str], int] = {}
    if ran:
        state = func.coalesce(st.status, "new")
        for provenance, tier, status, n in conn.execute(
            select(s.provenance, s.priority_tier, state, func.count())
            .select_from(ana.signals.outerjoin(ana.signal_states, st.signal_key == s.signal_key))
            .where(s.run_id.in_([row.id for row in latest]))
            .group_by(s.provenance, s.priority_tier, state)
        ):
            counts[(provenance, tier, status)] = n
    order = [p.value for p in Provenance]
    by_class: dict[str, list[str]] = {}
    for dataset_id, data_class in datasets:
        by_class.setdefault(data_class, []).append(dataset_id)
    for provenance, _, _ in counts:  # a signal's own class, even if no dataset of the snapshot names it
        by_class.setdefault(provenance, [])
    classes = []
    for data_class in sorted(by_class, key=lambda c: order.index(c) if c in order else len(order)):
        mine = {(t, st_): n for (p, t, st_), n in counts.items() if p == data_class}
        finished = [ran[d].finished_at for d in by_class[data_class] if d in ran and ran[d].finished_at]
        tiers = {t: sum(n for (tt, _), n in mine.items() if tt == t) for t in TIERS}
        states = {x: sum(n for (_, ss), n in mine.items() if ss == x) for x in STATES}
        classes.append(
            SignalClassCounts(
                data_class=Provenance(data_class),
                data_class_label=DATA_CLASS_LABELS_UZ.get(data_class, data_class),
                dataset_ids=sorted(by_class[data_class]),
                computed_at=max(finished) if finished else None,
                **tiers,
                untriaged=states["new"],
                reviewing=states["reviewing"],
                escalated=states["escalated"],
                dismissed=states["dismissed"],
                total=sum(mine.values()),
            )
        )
    return SurveillanceOverview(
        snapshot_id=snapshot_id,
        classes=classes,
        datasets_without_run=sorted(d for d, _ in datasets if d not in ran),
    )

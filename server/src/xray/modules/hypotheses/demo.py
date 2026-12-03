"""Decision 53: seeded demo cases show the hypotheses workspace end to end. For each demo case this creates market
events from the signals linked to it (origin `signal`, resolved from the stored rows), or, when none of them is a price
event, one analyst interval over the case's own dataset, product and period, and evaluates each event synchronously
on the current snapshot. Everything comes from stored data and the engine; nothing is invented. The demo label is the
case's and the dataset's (`demo`), so the workspace shows «Namuna ma’lumot» exactly where it applies.

Runs go straight to the engine (`service.run_evaluation`), not through the per-user interactive limits: seeding is
an operator action. Idempotent: a case that already has a market event is left alone. Called by the demo seed after xray-surveillance has
seeded its demo cases (wiring into `xray judges reset` is the lead's); it never touches a real case."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, func, select

from xray.contracts.hypotheses import EvaluationMode, MarketEventSource
from xray.core.errors import ApiError
from xray.db.schema import hyp
from xray.modules.hypotheses import service
from xray.modules.investigations import api
from xray.modules.investigations.api import Actor
from xray.warehouse.access import context_for

MAX_EVENTS_PER_CASE = 3  # the highest-priority linked signals that are price events
MODES: dict[str, EvaluationMode] = {
    "synthetic_evaluation": "synthetic_evaluation",
    "simulation_output": "simulation",
}


@dataclass
class CaseSeed:
    case_id: str
    events: list[str] = field(default_factory=list)
    runs: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # why a signal or the case produced no event


def _has_events(conn: Connection, case_id: UUID) -> bool:
    M = hyp.market_events
    return bool(conn.execute(select(func.count()).select_from(M).where(M.c.case_id == case_id)).scalar_one())


def seed_case(conn: Connection, actor: Actor, ctx: Any, case_id: UUID) -> CaseSeed:
    """Events and runs for one demo case. Refused (422 demo_event_on_real_case, from create_event) for a demo dataset
    on a case that is not a demo case; a real case is never seeded."""
    out = CaseSeed(str(case_id))
    case = api.require_case(conn, actor, case_id, "edit")
    if not case.get("demo", False):
        out.skipped.append("tekshiruv namuna (demo) tekshiruvi emas")
        return out
    if _has_events(conn, case_id):
        out.skipped.append("tekshiruvda voqealar bor")
        return out
    detail = api.get_case(conn, actor, case_id)
    mode: EvaluationMode = MODES.get(str(case["data_class"]), "observed")
    sources: list[MarketEventSource] = [
        MarketEventSource(origin="signal", signal_id=s.signal_id, mode=mode) for s in detail.signals
    ]
    if detail.dataset_id and detail.product_key and detail.period_start and detail.period_end:
        sources.append(
            MarketEventSource(
                origin="analyst_interval",
                dataset_id=detail.dataset_id,
                product_key=detail.product_key,
                entity_ids=list(detail.entity_ids),
                observation_start=detail.period_start,
                observation_end=detail.period_end,
                mode=mode,
            )
        )
    for source in sources:
        if len(out.events) >= MAX_EVENTS_PER_CASE or (source.origin == "analyst_interval" and out.events):
            break
        try:
            with conn.begin_nested():  # a refused source leaves nothing behind
                event = service.create_event(conn, actor, ctx, case_id, source)
                ev = service._event(conn, case_id, event.event_id)
                run = service.run_evaluation(
                    conn,
                    actor,
                    ev,
                    snapshot_id=ev["snapshot_id"],
                    as_of=service._as_of(ev, None),
                    hypothesis_ids=[],
                    trigger="initial",
                )
        except ApiError as exc:
            out.skipped.append(f"{source.signal_id or 'oraliq'}: {exc.code}")
            continue
        out.events.append(event.event_id)
        out.runs.append(run.run_id)
    return out


def seed_demo(engine: Engine, actor: Actor, case_ids: Iterable[UUID]) -> list[CaseSeed]:
    """Seed the given demo cases (the ids the demo case seed returns) on the current snapshot, one transaction per
    case, so one refused case never undoes another. A case that is not a demo case is reported and left alone."""
    ctx = context_for(None)
    try:
        out: list[CaseSeed] = []
        for case_id in case_ids:
            with engine.begin() as conn:
                out.append(seed_case(conn, actor, ctx, case_id))
        return out
    finally:
        ctx.close()

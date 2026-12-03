"""Event sources resolved from their owners' stored records (directive 09 "alert -> event"): a screening or
surveillance signal (ana.signals) or a surveillance price episode (ana.price_episodes). Read only; the owners' tables
are never written. The analyst may narrow what the record names (entities, period, baseline, price type); the
event's type comes from the signal kind (registry/event_types.json), never from the request.

Access: a signal is readable through the case it is linked to (investigations) or with signals.read; an episode with
market.read, the permission of its own endpoint."""

from __future__ import annotations

import json
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from xray.contracts.hypotheses import EventOriginRef, MarketEventSource
from xray.core.errors import Forbidden, NotFound, UnprocessableData
from xray.db.schema import ana
from xray.modules.hypotheses.events import ResolvedSource
from xray.modules.investigations import api
from xray.modules.investigations.api import Actor

EVENT_TYPES_PATH = Path(__file__).parent / "registry" / "event_types.json"
SUBJECT_ROLES = (
    "subject",
    "group",
    "largest_seller",
)  # control units are comparison, never the event's enterprises
EPISODE_EVENT_TYPE = "persistent_price_increase"  # an episode is a run of consecutive increases


@cache
def kind_map() -> dict[str, dict[str, Any]]:
    return dict(json.loads(EVENT_TYPES_PATH.read_text(encoding="utf-8"))["kinds"])


def event_type_for(kind: str, direction: str | None) -> str:
    entry = kind_map().get(kind)
    if entry is None:
        raise UnprocessableData(f"Signal turi {kind} uchun voqea turi yo‘q.", code="signal_kind_not_an_event")
    if "by_direction" in entry:
        mapped = entry["by_direction"].get(direction or "")
        if mapped is None:
            raise UnprocessableData(
                "Signal yo‘nalishi berilmagan: tahlilchi oralig‘ini tanlang.", code="signal_kind_not_an_event"
            )
        return str(mapped)
    if entry.get("event_type") is None:
        raise UnprocessableData(
            str(entry.get("reason_uz") or "Bu signal turi narx hodisasi emas."),
            code="signal_kind_not_an_event",
        )
    return str(entry["event_type"])


def parse_id(value: str | UUID, what: str, code: str) -> UUID:
    """An id from a request or a stored row, or 404 `code` («… topilmadi.»): the one parser of this module."""
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except ValueError:
        raise NotFound(f"{what} topilmadi.", code=code) from None


def _period(req: MarketEventSource, start: date, end: date) -> tuple[date, date]:
    """The record's period, or a narrower one inside it (review: an override may only narrow the record)."""
    a, b = req.observation_start or start, req.observation_end or end
    if a < start or b > end:
        raise UnprocessableData(
            f"Oraliq manba davri ichida bo‘lsin: {start} – {end}.",
            code="invalid_event_window",
            extra={"source_period": [start.isoformat(), end.isoformat()]},
        )
    return a, b


def _entities(req: MarketEventSource, named: list[str]) -> list[str]:
    """The record's enterprises, or a subset of them. A record that names none is about the market: any subset of
    the market narrows it."""
    if not req.entity_ids:
        return named
    outside = sorted(set(req.entity_ids) - set(named))
    if named and outside:
        raise UnprocessableData(
            f"Manba bu birliklarni nomlamaydi: {', '.join(outside[:5])}.",
            code="event_untraceable",
            extra={"entity_ids": outside},
        )
    return list(req.entity_ids)


def _price_type(req: MarketEventSource, named: set[str]) -> str | None:
    if req.price_type is None:
        return next(iter(named)) if len(named) == 1 else None
    if named and req.price_type not in named:
        raise UnprocessableData(
            f"Manbaning narx turi {', '.join(sorted(named))}; {req.price_type} boshqa qator.",
            code="event_untraceable",
        )
    return req.price_type


def from_signal(
    conn: Connection, actor: Actor, case_id: UUID | None, req: MarketEventSource
) -> ResolvedSource:
    assert req.signal_id is not None  # the contract's validator
    S = ana.signals
    row = (
        conn.execute(select(S).where(S.c.id == parse_id(req.signal_id, "Signal", "signal_not_found")))
        .mappings()
        .first()
    )
    linked = False
    if row is not None and case_id is not None and actor.can("cases.read"):
        linked = any(s.signal_id == str(row["id"]) for s in api.get_case(conn, actor, case_id).signals)
    if row is None or not (linked or actor.can("signals.read")):
        # One answer for "no such signal" and "not yours to read": existence is not disclosed.
        raise NotFound("Signal topilmadi.", code="signal_not_found")
    if not row["product_key"]:
        raise UnprocessableData("Signal mahsulotga bog‘lanmagan.", code="event_untraceable")
    run = (
        conn.execute(select(ana.screening_runs).where(ana.screening_runs.c.id == row["run_id"]))
        .mappings()
        .one()
    )
    metrics = dict(row["metrics"] or {})
    entities = [e for e in row["entities"] or [] if e.get("role") in SUBJECT_ROLES and e.get("entity_id")]
    price_types = {str(e["price_type"]) for e in entities if e.get("price_type")}
    if metrics.get("price_type"):
        price_types.add(str(metrics["price_type"]))
    start, end = _period(req, row["period_start"], row["period_end"])
    return ResolvedSource(
        origin=EventOriginRef(
            origin="signal",
            engine=str(run["method_id"]),
            signal_id=str(row["id"]),
            signal_key=row["signal_key"],
            screening_run_id=str(run["id"]),
            rule_version=str(metrics.get("rule_version") or run["method_version"]),
        ),
        event_type=event_type_for(row["kind"], row["direction"]),
        dataset_id=row["dataset_id"],
        product_key=row["product_key"],
        price_type=_price_type(req, price_types),
        entity_ids=_entities(req, sorted({str(e["entity_id"]) for e in entities})),
        observation_start=start,
        observation_end=end,
        baseline_start=req.baseline_start,
        mode=req.mode,
        market_id=req.market_id,
        detector_version=f"{run['method_id']}/{run['method_version']}",
        detection_configuration={
            "signal_kind": row["kind"],
            "direction": row["direction"],
            "priority_tier": row["priority_tier"],
            "signal_snapshot_id": run["snapshot_id"],
            "signal_period": [row["period_start"].isoformat(), row["period_end"].isoformat()],
            "rule_id": metrics.get("rule_id"),
            "threshold": metrics.get("threshold"),
        },
        note=req.note,
    )


def from_episode(conn: Connection, actor: Actor, req: MarketEventSource) -> ResolvedSource:
    assert req.episode_id is not None  # the contract's validator
    if not actor.can("market.read"):
        raise Forbidden(
            "Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": "market.read"}
        )
    P = ana.price_episodes
    row = (
        conn.execute(select(P).where(P.c.id == parse_id(req.episode_id, "Epizod", "price_episode_not_found")))
        .mappings()
        .first()
    )
    if row is None:
        raise NotFound("Narx epizodi topilmadi.", code="price_episode_not_found")
    run = (
        conn.execute(select(ana.screening_runs).where(ana.screening_runs.c.id == row["run_id"]))
        .mappings()
        .one()
    )
    start, end = _period(req, row["start_date"], row["end_date"])
    return ResolvedSource(
        origin=EventOriginRef(
            origin="surveillance_episode",
            engine=str(run["method_id"]),
            episode_id=str(row["id"]),
            episode_key=row["episode_key"],
            screening_run_id=str(run["id"]),
            rule_version=row["rule_version"],
        ),
        event_type=req.event_type or EPISODE_EVENT_TYPE,
        dataset_id=row["dataset_id"],
        product_key=row["product_key"],
        price_type=_price_type(req, {row["price_type"]}),
        entity_ids=_entities(req, [row["entity_id"]]),
        observation_start=start,
        observation_end=end,
        baseline_start=req.baseline_start or row["before_date"],
        mode=req.mode,
        market_id=req.market_id,
        detector_version=f"{run['method_id']}/{row['rule_version']}",
        detection_configuration={
            "episode_mode": row["mode"],
            "cumulative_pct": row["cumulative_pct"],
            "increases": row["increases"],
            "status": row["status"],
            "episode_snapshot_id": run["snapshot_id"],
            "episode_period": [row["start_date"].isoformat(), row["end_date"].isoformat()],
        },
        note=req.note,
    )

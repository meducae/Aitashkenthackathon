"""Events: one contract's moves over one window (directive 12 §5 item 1, audit P2 «ish navbati»).

uzex.uz publishes a daily minimum and maximum per contract, and the engine keeps them as two series (price types never
mix), so one move can give two episodes and several signals. An event gathers them:

- The items are the stored episodes and the rule signals (every kind but insufficient_data) of one run.
- Two items belong together when their series differ only by price type (dataset, seller, product key, unit, market,
  contract type and region all equal) and their windows share a day. An episode's window runs from its first rise to
  its last ([start_date, end_date]); a signal's is its period. A signal without a series key is an event of its own.
- An insufficient_data signal on a member series that overlaps the window is kept in the event too, but it never
  opens an event: data limits are counted on their own (summary `data_limits`).

Nothing is merged away: every member episode and every signal, with its rule id and version, stays in the event.
Counting events instead of rows presents the run; it is not a new finding. Priority is the highest tier among the
rule signals; an event without one has tier «none». Runs are immutable, so the built list is cached per run, scope and
the state of the signal_states table; the source pages are resolved only for the events a page returns.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import Connection, func, select

from xray.contracts.surveillance import EventMember, EventSignal, SummaryCount, SurveillanceEvent
from xray.core.ids import stable_key
from xray.db.schema import ana
from xray.modules.surveillance import sources
from xray.modules.surveillance.detectors import price_type_label
from xray.modules.surveillance.market import OPEN_SIGNAL_STATES
from xray.modules.surveillance.scope import Scoped

Tier = Literal["high", "medium", "low", "info", "none"]
DATA_LIMIT_KIND = "insufficient_data"
TIER_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3, "none": 4}
KIND_LABEL = {
    "sudden_price_increase": "Keskin narx o‘sishi",
    "persistent_price_increase": "Barqaror narx o‘sishi",
    "abnormal_market_deviation": "Bozordan og‘ish",
    "sharp_price_swing": "Narxlarning keskin o‘zgarishi",
    "structural_price_change": "Tuzilmaviy narx o‘zgarishi",
    "offered_supply_reduction": "Taklif hajmining qisqarishi",
    "unusual_auction_premium": "G‘ayrioddiy auksion ustamasi",
    DATA_LIMIT_KIND: "Ma’lumot cheklovi",
}
CACHE_SIZE = 8
_cache: OrderedDict[tuple[Any, ...], list[SurveillanceEvent]] = OrderedDict()


def clear_cache() -> None:
    _cache.clear()


def group_key(series_key: str) -> str:
    """The series key with its price type replaced: range_min and range_max of one contract share it."""
    parts = series_key.split("|")
    if len(parts) >= 4:
        parts[3] = "*"
    return "|".join(parts)


@dataclass
class _Item:
    group: str
    start: date
    end: date
    episode: Any = None
    signal: Any = None


@dataclass
class _Event:
    group: str
    start: date
    end: date
    episodes: list[Any] = field(default_factory=list)
    signals: list[Any] = field(default_factory=list)


def _episodes(conn: Connection, run_id: UUID, scoped: Scoped) -> list[Any]:
    e = ana.price_episodes.c
    cond = [e.run_id == run_id]
    if scoped.product_keys is not None:
        cond.append(e.product_key.in_(scoped.product_keys))
    stmt = select(
        e.id,
        e.episode_key,
        e.series_key,
        e.entity_id,
        e.product_key,
        e.price_type,
        e.before_date,
        e.start_date,
        e.end_date,
        e.before_price,
        e.end_price,
        e.cumulative_pct,
        e.increases,
        e.status,
        e.evidence_refs["entity_label"].astext.label("entity_label"),
    ).where(*cond)
    return list(conn.execute(stmt).mappings())


def _signals(conn: Connection, run_id: UUID, scoped: Scoped) -> list[Any]:
    s, st = ana.signals.c, ana.signal_states.c
    cond = [s.run_id == run_id]
    if scoped.product_keys is not None:
        cond.append(s.product_key.in_(scoped.product_keys))
    stmt = (
        select(
            s.id,
            s.signal_key,
            s.kind,
            s.title,
            s.product_key,
            s.period_start,
            s.period_end,
            s.priority_tier,
            s.entities,
            s.metrics["series_key"].astext.label("series_key"),
            s.metrics["rule_id"].astext.label("rule_id"),
            s.metrics["rule_version"].astext.label("rule_version"),
            s.metrics["price_type"].astext.label("price_type"),
            func.coalesce(st.status, "new").label("state"),
        )
        .select_from(ana.signals.outerjoin(ana.signal_states, st.signal_key == s.signal_key))
        .where(*cond)
    )
    return list(conn.execute(stmt).mappings())


def _group(episodes: list[Any], signals: list[Any]) -> list[_Event]:
    items: list[_Item] = [
        _Item(group_key(r["series_key"]), r["start_date"], r["end_date"], episode=r) for r in episodes
    ]
    limits: list[Any] = []
    for r in signals:
        if r["kind"] == DATA_LIMIT_KIND:
            limits.append(r)
            continue
        group = group_key(r["series_key"]) if r["series_key"] else f"signal:{r['signal_key']}"
        items.append(_Item(group, r["period_start"], r["period_end"], signal=r))
    items.sort(key=lambda i: (i.group, i.start, i.end))
    events: list[_Event] = []
    for item in items:
        last = events[-1] if events else None
        if last is not None and last.group == item.group and item.start <= last.end:
            last.end = max(last.end, item.end)
        else:
            last = _Event(item.group, item.start, item.end)
            events.append(last)
        if item.episode is not None:
            last.episodes.append(item.episode)
        else:
            last.signals.append(item.signal)
    by_group: dict[str, list[_Event]] = {}
    for ev in events:
        by_group.setdefault(ev.group, []).append(ev)
    for r in limits:
        for ev in by_group.get(group_key(r["series_key"]), []) if r["series_key"] else []:
            if r["period_start"] <= ev.end and r["period_end"] >= ev.start:
                ev.signals.append(r)
                break
    return events


def _member(r: Any) -> EventMember:
    return EventMember(
        episode_id=str(r["id"]),
        episode_key=r["episode_key"],
        series_key=r["series_key"],
        price_type=r["price_type"],
        price_type_label=price_type_label(r["price_type"]),
        before_date=r["before_date"],
        start_date=r["start_date"],
        end_date=r["end_date"],
        before_price=r["before_price"],
        end_price=r["end_price"],
        cumulative_pct=r["cumulative_pct"],
        increases=r["increases"],
        status=r["status"],
    )


def _signal(r: Any) -> EventSignal:
    return EventSignal(
        signal_id=str(r["id"]),
        signal_key=r["signal_key"],
        kind=r["kind"],
        kind_label=KIND_LABEL.get(r["kind"], r["kind"]),
        rule_id=r["rule_id"] or r["kind"],
        rule_version=r["rule_version"] or "",
        price_type=r["price_type"],
        title=r["title"],
        priority_tier=r["priority_tier"],
        state=r["state"],
        start_date=r["period_start"],
        end_date=r["period_end"],
    )


def _is_open(r: Any) -> bool:
    return bool(r["kind"] != DATA_LIMIT_KIND and r["state"] in OPEN_SIGNAL_STATES)


def _tier(ev: _Event) -> Tier:
    tiers = [str(r["priority_tier"]) for r in ev.signals if r["kind"] != DATA_LIMIT_KIND]
    return cast(Tier, min(tiers, key=lambda t: TIER_RANK.get(t, 4), default="none"))


def _unit_labels(con: Any, dataset_id: str) -> dict[tuple[str, str], str]:
    rows = con.execute(
        "SELECT DISTINCT product_key, unit, price_unit_label FROM obs.price_observations "
        "WHERE dataset_id = ? AND freq = 'day'",
        [dataset_id],
    ).fetchall()
    return {(str(r[0]), str(r[1])): str(r[2]) for r in rows}


def _entity(ev: _Event) -> tuple[str, str]:
    for r in ev.episodes:
        return str(r["entity_id"]), str(r["entity_label"] or r["entity_id"])
    for r in ev.signals:
        entity = (r["entities"] or [{}])[0]
        if entity.get("entity_id"):
            return str(entity["entity_id"]), str(entity.get("entity_label") or entity["entity_id"])
    return "", ""


def _states_version(conn: Connection) -> tuple[Any, ...]:
    st = ana.signal_states.c
    return tuple(conn.execute(select(func.count(), func.max(st.updated_at))).one())


def build(
    con: Any, conn: Connection, dataset_id: str, data_class: str, run_id: UUID, scoped: Scoped
) -> list[SurveillanceEvent]:
    """Every event of the run in scope, ranked: priority tier, then the largest member R, then the latest end. The
    source pages are empty here; with_pages() fills them for the events a page returns."""
    key = (run_id, scoped.product_keys, _states_version(conn))
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    units = _unit_labels(con, dataset_id)
    out: list[SurveillanceEvent] = []
    for ev in _group(_episodes(conn, run_id, scoped), _signals(conn, run_id, scoped)):
        parts = ev.group.split("|")
        first = (ev.episodes or ev.signals)[0]
        product_key = parts[2] if len(parts) > 2 else str(first["product_key"] or "")
        entity_id, entity_label = _entity(ev)
        members = sorted((_member(r) for r in ev.episodes), key=lambda m: (m.price_type, m.start_date))
        signals = sorted(
            (_signal(r) for r in ev.signals), key=lambda s: (TIER_RANK.get(s.priority_tier, 4), s.start_date)
        )
        out.append(
            SurveillanceEvent(
                event_key=stable_key("surveillance_event", dataset_id, ev.group, ev.start.isoformat()),
                dataset_id=dataset_id,
                data_class=data_class,
                entity_id=entity_id,
                entity_label=entity_label,
                product_key=product_key,
                product_label=scoped.product_labels.get(product_key, product_key),
                unit_label=units.get((product_key, parts[4])) if len(parts) > 4 else None,
                contract_ids=[],
                start_date=ev.start,
                end_date=ev.end,
                status="ongoing" if any(m.status == "ongoing" for m in members) else "closed",
                open=any(_is_open(r) for r in ev.signals),
                priority_tier=_tier(ev),
                members=members,
                signals=signals,
                source_pages=[],
            )
        )
    out.sort(
        key=lambda e: (
            TIER_RANK.get(e.priority_tier, 4),
            -max((abs(m.cumulative_pct) for m in e.members), default=0.0),
            -e.end_date.toordinal(),
            e.event_key,
        )
    )
    _cache[key] = out
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
    return out


def with_pages(
    con: Any, conn: Connection, dataset_id: str, items: list[SurveillanceEvent]
) -> list[SurveillanceEvent]:
    """The events with their source pages and contract ids: the stored pages of the members' and signals' own rows,
    from the earliest before_date (or signal start) to the latest end."""
    if not items or not sources.has_pages(con, dataset_id):
        return items
    e, s = ana.price_episodes.c, ana.signals.c
    episode_ids = [UUID(m.episode_id) for ev in items for m in ev.members]
    signal_ids = [UUID(x.signal_id) for ev in items for x in ev.signals]
    refs: dict[str, list[str]] = {}
    if episode_ids:
        for row in conn.execute(
            select(e.id, e.evidence_refs["observation_ids"]).where(e.id.in_(episode_ids))
        ).all():
            refs[str(row[0])] = list(row[1] or [])
    if signal_ids:
        for row in conn.execute(
            select(s.id, s.evidence_refs["observation_ids"]).where(s.id.in_(signal_ids))
        ).all():
            refs[str(row[0])] = list(row[1] or [])
    urls = sources.stored_urls(con, dataset_id, (i for ids in refs.values() for i in ids))
    out = []
    for ev in items:
        ids = [i for m in ev.members for i in refs.get(m.episode_id, [])]
        ids += [i for x in ev.signals for i in refs.get(x.signal_id, [])]
        first = min([m.before_date for m in ev.members] + [x.start_date for x in ev.signals])
        last = max([ev.end_date, *(m.end_date for m in ev.members)])
        pages = sources.pages_for((urls[i] for i in ids if i in urls), first, last)
        out.append(
            ev.model_copy(update={"source_pages": pages, "contract_ids": [p.contract_id for p in pages]})
        )
    return out


def filtered(events: list[SurveillanceEvent], status: str | None) -> list[SurveillanceEvent]:
    if status == "open":
        return [e for e in events if e.open]
    if status == "ongoing":
        return [e for e in events if e.status == "ongoing"]
    return events


def counts(
    conn: Connection, run_id: UUID | None, scoped: Scoped, events: list[SurveillanceEvent]
) -> list[SummaryCount]:
    """The summary's counts, each with its unit: rows are stored signals or episodes, events are build()'s."""
    signals_open = limits = ongoing = 0
    if run_id is not None:
        s, st, e = ana.signals.c, ana.signal_states.c, ana.price_episodes.c
        open_state = func.coalesce(st.status, "new").in_(OPEN_SIGNAL_STATES)
        base = select(func.count()).select_from(
            ana.signals.outerjoin(ana.signal_states, st.signal_key == s.signal_key)
        )
        cond = [s.run_id == run_id, open_state]
        ep = [e.run_id == run_id, e.status == "ongoing"]
        if scoped.product_keys is not None:
            cond.append(s.product_key.in_(scoped.product_keys))
            ep.append(e.product_key.in_(scoped.product_keys))
        signals_open = conn.execute(base.where(*cond, s.kind != DATA_LIMIT_KIND)).scalar_one()
        limits = conn.execute(base.where(*cond, s.kind == DATA_LIMIT_KIND)).scalar_one()
        ongoing = conn.execute(select(func.count()).select_from(ana.price_episodes).where(*ep)).scalar_one()
    return [
        SummaryCount(
            key="events_open", label="Ochiq hodisalar", unit="event", value=sum(1 for x in events if x.open)
        ),
        SummaryCount(
            key="signals_open", label="Ochiq signallar (qoida bo‘yicha)", unit="row", value=int(signals_open)
        ),
        SummaryCount(
            key="events_ongoing",
            label="Davom etayotgan hodisalar",
            unit="event",
            value=sum(1 for x in events if x.status == "ongoing"),
        ),
        SummaryCount(
            key="episodes_ongoing", label="Davom etayotgan epizodlar", unit="row", value=int(ongoing)
        ),
        SummaryCount(key="data_limits", label="Ma’lumot cheklovlari", unit="row", value=int(limits)),
    ]

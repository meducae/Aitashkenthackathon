"""Contextual access to the analyst (directive 11 §17): a view hands over its selection as an AnalystContext, named
with the terminal state keys (decision 62), and the server resolves it before any model sees it.

Resolution reads the run's snapshot (labels, coverage, data class, demo flag) and, for a simulation run, the
simulation module's own run lookup. Anything that does not resolve is refused with the reason: the analyst never
guesses a product, region or unit, and a view's text never reaches the model, only resolved identifiers and labels.

The terminal names regions and districts by SOATO code; the snapshot names them by slug and name, and links district
observations to their SOATO code through obs.observation_evidence. A code is resolved through that link only; a code
the snapshot has no observation for is refused, never mapped by its prefix alone."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

import duckdb
from sqlalchemy import Connection, or_, select

from xray.contracts.analyst import AnalystContext, ContextItem, ResolvedContext
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import DATA_CLASS_LABELS_UZ
from xray.db.schema import ana, hyp

KIND_LABELS_UZ = {
    "price_movement": "Narx harakati",
    "product": "Mahsulot",
    "region": "Hudud",
    "increase_episode": "Narx ko‘tarilish epizodi",
    "dna_profile": "Market DNA profili",
    "simulation_run": "Simulyatsiya hisobi",
}

# directive 11 §17's examples, one line each; the view's selection is what they refer to
QUESTIONS_UZ = {
    "price_movement": [
        "Bu narx harakatini izohlang: qaysi omillar ta’sir qildi?",
        "Shu davrni oldingi davr bilan solishtiring.",
    ],
    "product": [
        "Bu mahsulot narxi so‘nggi davrda qanday o‘zgardi?",
        "Qaysi manbalar bu mahsulot bo‘yicha kuzatuv beradi?",
    ],
    "region": [
        "Bu hududni o‘xshash bozorlar bilan solishtiring.",
        "Tumanlar bo‘yicha narx farqi qanday?",
    ],
    "increase_episode": [
        "Bu ko‘tarilish epizodini tekshiring: umumiy bozor harakati bilan izohlanadimi?",
        "Epizod davomida boshqa sotuvchilar narxi qanday o‘zgardi?",
    ],
    "dna_profile": [
        "Bu birlikning narx qarorlari tarixini tushuntiring.",
        "Narx xulqi o‘xshash birliklardan farq qiladimi?",
    ],
    "simulation_run": [
        "Muqobil ulgurji narx stsenariysini sinab ko‘ring.",
        "Bu hisob natijalarini iste’molchiga ta’siri bilan tushuntiring.",
    ],
}

REQUIRED = {
    "price_movement": ("product_key",),
    "product": ("product_key",),
    "increase_episode": ("event", "entity", "product_key"),
    "dna_profile": ("entity",),
    "simulation_run": ("run",),
}
_MONTHS = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12}


def _months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    for d in (day.day, 30, 29, 28):  # the same day of month, or the month's last day
        try:
            return date(year, month, d)
        except ValueError:
            continue
    raise AssertionError("unreachable")


def _period(
    ctx: AnalystContext, first: date | None, last: date | None, own: tuple[date, date] | None = None
) -> tuple[date | None, date | None]:
    """Explicit dates override range; a range ends at the selection's last observation, never at today. Without
    either, a selected event's own period is the selection's period."""
    if ctx.date_from or ctx.date_to:
        return ctx.date_from, ctx.date_to
    if not ctx.range:
        return own if own else (None, None)
    if last is None:
        return None, None
    if ctx.range == "ALL":
        return first, last
    if ctx.range == "1W":
        return last - timedelta(days=7), last
    return _months_before(last, _MONTHS[ctx.range]), last


def _one(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any]) -> tuple[Any, ...] | None:
    return con.execute(sql, params).fetchone()


def _stored_event(pg: Connection, event: str) -> dict[str, Any] | None:
    """The stored record an event key names: an increase episode by id or stable key, a surveillance signal by key,
    a market event by id."""
    kind, _, key = event.partition(":")
    uid: UUID | None
    try:
        uid = UUID(key)
    except ValueError:
        uid = None
    if kind == "episode":
        e = ana.price_episodes.c
        # a stable key is 32 hex digits, which also parses as a UUID: either column may hold it
        where = or_(e.id == uid, e.episode_key == key) if uid else e.episode_key == key
        row = (
            pg.execute(
                select(e.dataset_id, e.data_class, e.entity_id, e.product_key, e.before_date, e.end_date)
                .where(where)
                .order_by(e.end_date.desc())
                .limit(1)
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        label = f"{row['before_date'].isoformat()} – {row['end_date'].isoformat()}"
        return {**row, "label": label, "period": (row["before_date"], row["end_date"])}
    if kind == "signal":
        g = ana.signals.c
        row = (
            pg.execute(
                select(
                    g.dataset_id,
                    g.provenance.label("data_class"),
                    g.product_key,
                    g.title,
                    g.period_start,
                    g.period_end,
                )
                .where(g.signal_key == key)
                .order_by(g.period_end.desc())
                .limit(1)
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        return {
            **row,
            "entity_id": None,
            "label": row["title"],
            "period": (row["period_start"], row["period_end"]),
        }
    if uid is None:
        return None
    m = hyp.market_events.c
    row = (
        pg.execute(select(m.dataset_id, m.data_class, m.product_key, m.event_type).where(m.id == uid))
        .mappings()
        .first()
    )
    if row is None:
        return None
    return {**row, "entity_id": None, "label": row["event_type"], "period": None}


def _demo(con: duckdb.DuckDBPyConnection, dataset_id: str) -> bool:
    try:
        return _one(con, "SELECT 1 FROM meta.dataset_demo WHERE dataset_id = ?", [dataset_id]) is not None
    except duckdb.CatalogException:  # a snapshot built before the table existed has no demo datasets
        return False


def resolve(
    ctx: AnalystContext, *, con: duckdb.DuckDBPyConnection | None, pg: Connection | None
) -> ResolvedContext:
    """Resolve a view's selection against the snapshot. Raises UnprocessableData when a required key is missing and
    NotFound when a key names nothing in the current data."""
    missing = [k for k in REQUIRED.get(ctx.kind, ()) if getattr(ctx, k) is None]
    if ctx.kind == "region" and not (ctx.region or ctx.district):
        missing.append("region")
    if ctx.kind == "increase_episode" and ctx.event and not ctx.event.startswith("episode:"):
        raise UnprocessableData(
            "Epizod konteksti episode:<kalit> hodisasini talab qiladi.", code="context_invalid"
        )
    if missing:
        raise UnprocessableData(
            f"{KIND_LABELS_UZ[ctx.kind]} konteksti uchun kerak: {', '.join(missing)}.",
            code="context_incomplete",
            extra={"missing": missing},
        )
    values = ctx.model_dump(exclude_none=True)
    items: list[ContextItem] = []
    data_class: str | None = None
    demo = False
    first: date | None = None
    last: date | None = None
    region_slug: str | None = None
    run_role: str | None = None
    needs_snapshot = any(values.get(k) for k in ("dataset_id", "product_key", "entity", "region", "district"))
    if needs_snapshot and con is None:
        raise NotFound("Tahliliy snapshot yo‘q: kontekstni tekshirib bo‘lmaydi.", code="snapshot_missing")

    if con is not None and ctx.dataset_id:
        row = _one(con, "SELECT label, provenance FROM meta.datasets WHERE dataset_id = ?", [ctx.dataset_id])
        if row is None:
            raise NotFound(f"Ma’lumot to‘plami topilmadi: {ctx.dataset_id}.", code="context_not_found")
        items.append(ContextItem(key="dataset_id", label_uz="Manba", value=str(row[0])))
        data_class, demo = str(row[1]), _demo(con, ctx.dataset_id)

    if con is not None and ctx.product_key:
        where, params = "product_key = ?", [ctx.product_key]
        if ctx.dataset_id:
            where, params = where + " AND dataset_id = ?", [*params, ctx.dataset_id]
        rows = con.execute(
            f"SELECT dataset_id, any_value(data_class), any_value(spec_label), any_value(price_unit_label), "
            f"min(obs_date), max(obs_date), count(*), list(DISTINCT price_type ORDER BY price_type) "
            f"FROM obs.price_observations WHERE {where} AND eligible GROUP BY 1 ORDER BY 7 DESC",
            params,
        ).fetchall()
        if not rows:
            raise NotFound(
                f"Mahsulot kaliti joriy ma’lumotda topilmadi: {ctx.product_key}.", code="context_not_found"
            )
        dataset_id, klass, spec_label, unit, _first, _last, _count, price_types = rows[0]
        first, last = min(r[4] for r in rows), max(r[5] for r in rows)  # every source the selection covers
        items.append(ContextItem(key="product_key", label_uz="Mahsulot", value=str(spec_label)))
        items.append(ContextItem(key="unit", label_uz="O‘lchov", value=str(unit)))
        if not ctx.dataset_id:
            if len(rows) > 1:  # several sources observe it: the view did not say which, so none is chosen
                values.pop("dataset_id", None)
                items.append(
                    ContextItem(
                        key="dataset_id", label_uz="Manbalar", value=", ".join(str(r[0]) for r in rows)
                    )
                )
            else:
                values["dataset_id"] = dataset_id
                label = _one(con, "SELECT label FROM meta.datasets WHERE dataset_id = ?", [dataset_id])
                items.append(
                    ContextItem(key="dataset_id", label_uz="Manba", value=str(label[0] if label else ""))
                )
                data_class, demo = str(klass), _demo(con, str(dataset_id))
        if ctx.price_type and ctx.price_type not in price_types:
            raise NotFound(
                f"Bu mahsulot uchun «{ctx.price_type}» narx turi yo‘q (bor: {', '.join(price_types)}).",
                code="context_not_found",
            )

    if con is not None and ctx.entity:
        where, params = "entity_id = ?", [ctx.entity]
        if values.get("dataset_id"):
            where, params = where + " AND dataset_id = ?", [*params, values["dataset_id"]]
        found = con.execute(
            f"SELECT dataset_id, display_label FROM obs.entities WHERE {where}", params
        ).fetchall()
        if not found:
            raise NotFound(f"Birlik joriy ma’lumotda topilmadi: {ctx.entity}.", code="context_not_found")
        items.append(ContextItem(key="entity", label_uz="Birlik", value=str(found[0][1])))

    if con is not None and (ctx.district or ctx.region):
        code = ctx.district or ctx.region
        column = "e.soato" if ctx.district else "left(e.soato, 4)"
        found = con.execute(
            "SELECT o.region_id, any_value(r.name_uz), any_value(o.district) FROM obs.observation_evidence e "
            "JOIN obs.price_observations o USING (dataset_id, observation_id) "
            f"LEFT JOIN norm.regions r ON r.region_id = o.region_id WHERE {column} = ? GROUP BY 1",
            [code],
        ).fetchall()
        if len(found) != 1:  # none, or a code the data links to more than one region: never guessed
            raise NotFound(f"SOATO kodi joriy kuzatuvlarda topilmadi: {code}.", code="context_not_found")
        region_slug, region_name, district_name = found[0]
        region_slug = str(region_slug)
        if ctx.district:
            values["region"] = ctx.district[:4]  # a district sets its region (decision 62)
        items.append(ContextItem(key="region", label_uz="Hudud", value=str(region_name or region_slug)))
        if ctx.district:
            items.append(ContextItem(key="district", label_uz="Tuman", value=str(district_name)))

    own_period: tuple[date, date] | None = None
    if ctx.event:
        kind = ctx.event.partition(":")[0]
        stored = _stored_event(pg, ctx.event) if pg is not None else None
        if stored is None:
            raise NotFound(f"Tanlangan hodisa topilmadi: {ctx.event}.", code="context_not_found")
        for key, value in (
            ("product_key", ctx.product_key),
            ("entity_id", ctx.entity),
            ("dataset_id", values.get("dataset_id")),
        ):
            if value and stored[key] and stored[key] != value:  # the event belongs to another selection
                raise UnprocessableData(
                    f"Tanlangan hodisa boshqa tanlovga tegishli ({key}: {stored[key]}).",
                    code="context_invalid",
                )
        if not values.get("dataset_id") and stored["dataset_id"]:
            values["dataset_id"] = stored["dataset_id"]
            data_class = str(stored["data_class"])
            demo = con is not None and _demo(con, str(stored["dataset_id"]))
        event_label = {"episode": "Epizod", "signal": "Signal", "event": "Hodisa"}[kind]
        items.append(ContextItem(key="event", label_uz=event_label, value=str(stored["label"])))
        own_period = stored["period"]

    if ctx.run:
        if pg is None:
            raise NotFound("Simulyatsiya hisobi topilmadi.", code="context_not_found")
        from xray.modules.simulation import runs

        try:
            run_id = UUID(ctx.run)
        except ValueError:
            raise NotFound("Simulyatsiya hisobi topilmadi.", code="context_not_found") from None
        run_row = runs.get_run_row(pg, run_id)
        run_role = str(run_row["role"])
        items.append(
            ContextItem(
                key="run",
                label_uz="Simulyatsiya",
                value=f"{run_row['role']} · {run_row['status']} · {run_row['horizon_days']} kun",
            )
        )
        data_class = data_class or "simulation_output"

    date_from, date_to = _period(ctx, first, last, own_period)
    if date_from or date_to:
        values["date_from"], values["date_to"] = date_from, date_to
        values.pop("range", None)
        items.append(
            ContextItem(
                key="period",
                label_uz="Davr",
                value=f"{date_from.isoformat() if date_from else '…'} – {date_to.isoformat() if date_to else '…'}",
            )
        )
    title = " · ".join(
        [KIND_LABELS_UZ[ctx.kind], *(i.value for i in items if i.key in ("product_key", "entity"))]
    )
    if ctx.kind == "region":
        title = " · ".join(
            [KIND_LABELS_UZ["region"], *(i.value for i in items if i.key in ("region", "district"))]
        )
    tool_args = {k: str(values[k]) for k in ("dataset_id", "product_key", "price_type") if values.get(k)}
    if ctx.entity:
        tool_args["entity_id"] = ctx.entity
    if region_slug:
        tool_args["region_id"] = region_slug
    if date_from:
        tool_args["date_from"] = date_from.isoformat()
    if date_to:
        tool_args["date_to"] = date_to.isoformat()
    if ctx.run and run_role in ("baseline", "scenario"):
        tool_args[f"{run_role}_run_id"] = ctx.run
    return ResolvedContext(
        context=AnalystContext.model_validate(values),
        title_uz=title,
        items=items,
        data_class=data_class,
        data_class_label_uz=DATA_CLASS_LABELS_UZ.get(data_class or ""),
        demo=demo,
        questions=QUESTIONS_UZ[ctx.kind],
        tool_args=tool_args,
    )


def prompt_view(resolved: ResolvedContext) -> dict[str, Any]:
    """What the model is told about the selection: its tool arguments, the view's keys and their labels."""
    return {
        "kind": resolved.context.kind,
        "tool_args": resolved.tool_args,
        "keys": resolved.context.model_dump(mode="json", exclude_none=True, exclude={"kind"}),
        "labels": {item.key: item.value for item in resolved.items},
        "data_class": resolved.data_class,
        "demo": resolved.demo,
    }

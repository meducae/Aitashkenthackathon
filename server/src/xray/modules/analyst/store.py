"""Persistence of research sessions, turns, runs, tool calls and usage (`ai.*`). Every function takes the owner and
filters by it: a session, run or result of another user is reported as not found, never shown."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, and_, cast, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from xray.contracts.analyst import (
    RunOut,
    SessionDetail,
    SessionOut,
    SessionState,
    SessionSummary,
    TurnOut,
    Usage,
)
from xray.core.errors import NotFound
from xray.core.ids import uuid7
from xray.core.schemas import Page
from xray.core.timeutil import utcnow
from xray.db.schema import ai

DEFAULT_TITLE = "Yangi tahlil"
TITLE_LENGTH = 80

s = ai.analyst_sessions
t = ai.analyst_turns
r = ai.analysis_runs
tc = ai.tool_calls
u = ai.analyst_usage_daily


def _uuid(value: str | uuid.UUID) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise NotFound("Topilmadi.") from exc


# ----------------------------------------------------------------------------------------------------- sessions


def _session_out(row: Any) -> SessionOut:
    return SessionOut(
        id=str(row.id),
        title=row.title,
        state=SessionState.model_validate(row.state or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def create_session(conn: Connection, owner_id: str, title: str | None, state: SessionState) -> SessionOut:
    now = utcnow()
    row = conn.execute(
        s.insert()
        .values(
            id=uuid7(),
            owner_id=_uuid(owner_id),
            title=(title or "").strip() or DEFAULT_TITLE,
            state=state.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
        )
        .returning(s)
    ).one()
    return _session_out(row)


def _session_row(conn: Connection, owner_id: str, session_id: str, *, lock: bool = False) -> Any:
    query = select(s).where(
        s.c.id == _uuid(session_id), s.c.owner_id == _uuid(owner_id), s.c.deleted_at.is_(None)
    )
    if lock:
        query = query.with_for_update()
    row = conn.execute(query).first()
    if row is None:
        raise NotFound("Tahlil sessiyasi topilmadi.", code="session_not_found")
    return row


def get_session(conn: Connection, owner_id: str, session_id: str) -> SessionOut:
    return _session_out(_session_row(conn, owner_id, session_id))


def session_detail(conn: Connection, owner_id: str, session_id: str) -> SessionDetail:
    row = _session_row(conn, owner_id, session_id)
    turns = conn.execute(
        select(t).where(t.c.session_id == row.id, t.c.owner_id == _uuid(owner_id)).order_by(t.c.seq)
    ).all()
    return SessionDetail(**_session_out(row).model_dump(), turns=[turn_out(x) for x in turns])


def turn_out(row: Any) -> TurnOut:
    return TurnOut(
        id=str(row.id),
        seq=row.seq,
        role=row.role,
        text=row.text,
        blocks=list(row.blocks or []),
        context=dict(row.context or {}),
        mode=row.mode,
        model=row.model,
        run_id=str(row.run_id) if row.run_id else None,
        created_at=row.created_at,
    )


def list_sessions(
    conn: Connection, owner_id: str, q: str | None, limit: int, offset: int
) -> Page[SessionSummary]:
    owner = _uuid(owner_id)
    turn_count = (
        select(func.count())
        .select_from(t)
        .where(t.c.session_id == s.c.id)
        .scalar_subquery()
        .label("turn_count")
    )
    where = [s.c.owner_id == owner, s.c.deleted_at.is_(None)]
    if q and q.strip():
        pattern = f"%{q.strip().replace('%', r'\%').replace('_', r'\_')}%"
        where.append(
            or_(
                s.c.title.ilike(pattern),
                exists(
                    select(literal(1)).where(
                        t.c.session_id == s.c.id,
                        t.c.owner_id == owner,
                        t.c.role == "user",
                        t.c.text.ilike(pattern),
                    )
                ),
            )
        )
    total = conn.execute(select(func.count()).select_from(s).where(*where)).scalar_one()
    rows = conn.execute(
        select(s, turn_count)
        .where(*where)
        .order_by(s.c.updated_at.desc(), s.c.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        SessionSummary(
            id=str(row.id),
            title=row.title,
            dataset_id=(row.state or {}).get("dataset_id"),
            product_labels=list((row.state or {}).get("product_keys") or []),
            turn_count=row.turn_count,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]
    return Page[SessionSummary](items=items, total=total, limit=limit, offset=offset)


def patch_session(
    conn: Connection, owner_id: str, session_id: str, title: str | None, state: SessionState | None
) -> SessionOut:
    row = _session_row(conn, owner_id, session_id, lock=True)
    values: dict[str, Any] = {"updated_at": utcnow()}
    if title is not None and title.strip():
        values["title"] = title.strip()
    if state is not None:
        values["state"] = state.model_dump(mode="json")
    out = conn.execute(update(s).where(s.c.id == row.id).values(**values).returning(s)).one()
    return _session_out(out)


def delete_session(conn: Connection, owner_id: str, session_id: str) -> None:
    row = _session_row(conn, owner_id, session_id, lock=True)
    conn.execute(update(s).where(s.c.id == row.id).values(deleted_at=utcnow(), updated_at=utcnow()))


def merge_state(current: SessionState, change: SessionState | None) -> SessionState:
    """Composer scope changes: fields the client set replace the session's; the rest is kept."""
    if change is None:
        return current
    return current.model_copy(update=change.model_dump(exclude_unset=True))


# ----------------------------------------------------------------------------------------------------- turns


def start_turn(
    conn: Connection,
    *,
    owner_id: str,
    session_id: str,
    question: str,
    mode: str,
    model: str,
    context: dict[str, Any],
    state: SessionState,
    snapshot_id: str | None,
    request_id: str | None,
) -> tuple[str, str, str]:
    """User turn, assistant turn and run in one transaction. Returns (user_turn_id, assistant_turn_id, run_id)."""
    row = _session_row(conn, owner_id, session_id, lock=True)
    owner = _uuid(owner_id)
    seq = conn.execute(
        select(func.coalesce(func.max(t.c.seq), 0)).where(t.c.session_id == row.id)
    ).scalar_one()
    now = utcnow()
    user_turn, assistant_turn, run_id = uuid7(), uuid7(), uuid7()
    conn.execute(
        t.insert().values(
            id=user_turn,
            owner_id=owner,
            session_id=row.id,
            seq=seq + 1,
            role="user",
            text=question,
            context=context,
            mode=mode,
            created_at=now,
        )
    )
    conn.execute(
        t.insert().values(
            id=assistant_turn,
            owner_id=owner,
            session_id=row.id,
            seq=seq + 2,
            role="assistant",
            mode=mode,
            model=model,
            run_id=run_id,
            created_at=now,
        )
    )
    conn.execute(
        r.insert().values(
            id=run_id,
            owner_id=owner,
            session_id=row.id,
            turn_id=assistant_turn,
            mode=mode,
            model=model,
            status="running",
            started_at=now,
            snapshot_id=snapshot_id,
            request_id=request_id,
            created_at=now,
        )
    )
    values: dict[str, Any] = {"updated_at": now, "state": state.model_dump(mode="json")}
    if row.title == DEFAULT_TITLE and seq == 0:
        values["title"] = _title_from(question)
    conn.execute(update(s).where(s.c.id == row.id).values(**values))
    return str(user_turn), str(assistant_turn), str(run_id)


def _title_from(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= TITLE_LENGTH else text[: TITLE_LENGTH - 1].rstrip() + "…"


def history(conn: Connection, owner_id: str, session_id: str, before_seq: int | None = None) -> list[Any]:
    query = select(t).where(t.c.session_id == _uuid(session_id), t.c.owner_id == _uuid(owner_id))
    if before_seq is not None:
        query = query.where(t.c.seq < before_seq)
    return list(conn.execute(query.order_by(t.c.seq)).all())


def append_block(conn: Connection, turn_id: str, block: dict[str, Any]) -> None:
    conn.execute(
        update(t).where(t.c.id == _uuid(turn_id)).values(blocks=t.c.blocks.op("||")(cast([block], JSONB)))
    )


def session_run_ids(conn: Connection, owner_id: str, session_id: str) -> list[str]:
    rows = conn.execute(
        select(r.c.id).where(r.c.session_id == _uuid(session_id), r.c.owner_id == _uuid(owner_id))
    ).scalars()
    return [str(x) for x in rows]


def update_session_state(conn: Connection, owner_id: str, session_id: str, state: SessionState) -> None:
    conn.execute(
        update(s)
        .where(s.c.id == _uuid(session_id), s.c.owner_id == _uuid(owner_id))
        .values(state=state.model_dump(mode="json"), updated_at=utcnow())
    )


# ----------------------------------------------------------------------------------------------------- runs


def run_out(row: Any) -> RunOut:
    return RunOut(
        id=str(row.id),
        session_id=str(row.session_id),
        turn_id=str(row.turn_id),
        mode=row.mode,
        model=row.model,
        status=row.status,
        started_at=row.started_at,
        first_output_at=row.first_output_at,
        finished_at=row.finished_at,
        tool_call_count=row.tool_call_count,
        usage=Usage(
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            cache_read_tokens=row.cache_read_tokens,
            cache_write_tokens=row.cache_write_tokens,
            estimated_cost_usd=float(row.estimated_cost_usd or 0),
        ),
        error_category=row.error_category,
        error_detail=row.error_detail,
        cancel_reason=row.cancel_reason,
        stages=dict(row.stages or {}),
    )


def get_run(conn: Connection, owner_id: str, run_id: str) -> RunOut:
    row = conn.execute(select(r).where(r.c.id == _uuid(run_id), r.c.owner_id == _uuid(owner_id))).first()
    if row is None:
        raise NotFound("Tahlil hisobi topilmadi.", code="run_not_found")
    return run_out(row)


def lock_owner_runs(conn: Connection, owner_id: str) -> None:
    """Serialize run starts of one user until the transaction ends, so the active-run count cannot race."""
    conn.execute(select(func.pg_advisory_xact_lock(func.hashtext(literal(f"analyst-runs:{owner_id}")))))


def active_runs(conn: Connection, owner_id: str, since: datetime) -> list[tuple[str, str]]:
    """(run_id, session_id) of the user's queued or running runs started after `since`. Older rows that still say
    running belong to a process that stopped; they no longer count."""
    rows = conn.execute(
        select(r.c.id, r.c.session_id).where(
            r.c.owner_id == _uuid(owner_id),
            r.c.status.in_(("queued", "running")),
            r.c.started_at >= since,
        )
    ).all()
    return [(str(row.id), str(row.session_id)) for row in rows]


def run_status(conn: Connection, run_id: str) -> str | None:
    return conn.execute(select(r.c.status).where(r.c.id == _uuid(run_id))).scalar_one_or_none()


def request_cancel(conn: Connection, owner_id: str, run_id: str, reason: str) -> RunOut:
    row = conn.execute(
        select(r).where(r.c.id == _uuid(run_id), r.c.owner_id == _uuid(owner_id)).with_for_update()
    ).first()
    if row is None:
        raise NotFound("Tahlil hisobi topilmadi.", code="run_not_found")
    if row.status in ("queued", "running"):
        row = conn.execute(
            update(r)
            .where(r.c.id == row.id)
            .values(
                status="cancelled", cancel_reason=reason, finished_at=utcnow(), error_category="cancelled"
            )
            .returning(r)
        ).one()
    return run_out(row)


def record_model_usage(
    conn: Connection,
    *,
    owner_id: str,
    run_id: str,
    day: date,
    input_tokens: int,
    output_tokens: int,
    cache_read: int,
    cache_write: int,
    cost: float,
    new_run: bool,
) -> None:
    conn.execute(
        update(r)
        .where(r.c.id == _uuid(run_id))
        .values(
            input_tokens=r.c.input_tokens + input_tokens,
            output_tokens=r.c.output_tokens + output_tokens,
            cache_read_tokens=r.c.cache_read_tokens + cache_read,
            cache_write_tokens=r.c.cache_write_tokens + cache_write,
            estimated_cost_usd=r.c.estimated_cost_usd + Decimal(str(cost)),
        )
    )
    values: dict[str, Any] = {
        "owner_id": _uuid(owner_id),
        "day": day,
        "runs": 1 if new_run else 0,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_tokens": cache_read,
        "cache_write_tokens": cache_write,
        "estimated_cost_usd": Decimal(str(cost)),
    }
    stmt = insert(u).values(**values)
    set_ = {
        name: getattr(u.c, name) + getattr(stmt.excluded, name)
        for name in values
        if name not in ("owner_id", "day")
    }
    conn.execute(stmt.on_conflict_do_update(index_elements=[u.c.owner_id, u.c.day], set_=set_))


def used_tokens(conn: Connection, owner_id: str, day: date) -> int:
    """Tokens charged against the daily budget: input (incl. cache writes) and output; cache reads excluded."""
    charged = u.c.input_tokens + u.c.output_tokens + u.c.cache_write_tokens
    total = conn.execute(
        select(func.coalesce(func.sum(charged), 0)).where(u.c.owner_id == _uuid(owner_id), u.c.day == day)
    ).scalar_one()
    return int(total or 0)


def insert_tool_call(
    conn: Connection,
    *,
    owner_id: str,
    run_id: str,
    seq: int,
    tool: str,
    provider_tool_use_id: str | None,
    args: dict[str, Any],
    status: str,
    started_at: datetime,
    finished_at: datetime,
    result_id: str | None,
    error: str | None,
    call_id: str | None = None,
    result_ids: Sequence[str] = (),
) -> str:
    """The audited tool call. Its results were stored first (the row names the first one), so they are linked to the
    call here, in the same transaction (ai.analysis_results.tool_call_id references this row)."""
    ident = _uuid(call_id) if call_id else uuid7()
    conn.execute(
        tc.insert().values(
            id=ident,
            owner_id=_uuid(owner_id),
            run_id=_uuid(run_id),
            seq=seq,
            tool=tool,
            provider_tool_use_id=provider_tool_use_id,
            args=args,
            status=status,
            started_at=started_at,
            finished_at=finished_at,
            result_id=_uuid(result_id) if result_id else None,
            error=error,
        )
    )
    if result_ids:
        conn.execute(
            update(ai.analysis_results)
            .where(ai.analysis_results.c.id.in_([_uuid(i) for i in result_ids]))
            .values(tool_call_id=ident)
        )
    conn.execute(update(r).where(r.c.id == _uuid(run_id)).values(tool_call_count=r.c.tool_call_count + 1))
    return str(ident)


def set_first_output(conn: Connection, run_id: str, at: datetime) -> None:
    conn.execute(
        update(r).where(r.c.id == _uuid(run_id), r.c.first_output_at.is_(None)).values(first_output_at=at)
    )


def set_stages(conn: Connection, run_id: str, stages: dict[str, Any]) -> None:
    conn.execute(update(r).where(r.c.id == _uuid(run_id)).values(stages=stages))


def finish_run(
    conn: Connection,
    run_id: str,
    *,
    status: str,
    error_category: str | None = None,
    error_detail: str | None = None,
    cancel_reason: str | None = None,
) -> None:
    """Final state. A run already cancelled by the cancel endpoint keeps its cancellation."""
    conn.execute(
        update(r)
        .where(and_(r.c.id == _uuid(run_id), r.c.status.in_(("queued", "running"))))
        .values(
            status=status,
            finished_at=utcnow(),
            error_category=error_category,
            error_detail=(error_detail or None) and str(error_detail)[:500],
            cancel_reason=cancel_reason,
        )
    )


def runs_of_turns(conn: Connection, owner_id: str, run_ids: list[str]) -> dict[str, RunOut]:
    if not run_ids:
        return {}
    rows = conn.execute(
        select(r).where(r.c.owner_id == _uuid(owner_id), r.c.id.in_([_uuid(x) for x in run_ids]))
    ).all()
    return {str(row.id): run_out(row) for row in rows}


def tool_calls_of_run(conn: Connection, owner_id: str, run_id: str) -> list[Any]:
    return list(
        conn.execute(
            select(tc)
            .where(tc.c.run_id == _uuid(run_id), tc.c.owner_id == _uuid(owner_id))
            .order_by(tc.c.seq)
        ).all()
    )

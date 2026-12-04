"""Session activity is recorded outside the request's transaction: a slow request never makes its session's other
requests wait on the session row, a held row is skipped rather than waited for, and a failed touch never fails the
request."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, update

from xray.core.timeutil import utcnow
from xray.db.schema import iam
from xray.modules.iam import service
from xray.settings import get_settings

PASSWORD = "correct-horse-battery-9"


def _session(engine: Any, users: Any) -> tuple[str, str]:
    username = users.create(["analyst"], password=PASSWORD)
    with engine.begin() as conn:
        outcome = service.login(
            conn, get_settings(), username=username, password=PASSWORD, ip=None, user_agent=None
        )
    assert outcome.session is not None
    token = outcome.session.token
    return token, outcome.session.principal.session_id


def _set_last_seen(engine: Any, session_id: str, when: datetime) -> None:
    with engine.begin() as conn:
        conn.execute(update(iam.sessions).where(iam.sessions.c.id == session_id).values(last_seen_at=when))


def _last_seen(engine: Any, session_id: str) -> datetime:
    with engine.connect() as conn:
        value = conn.execute(
            select(iam.sessions.c.last_seen_at).where(iam.sessions.c.id == session_id)
        ).scalar_one()
    assert isinstance(value, datetime)
    return value


def test_a_held_session_row_is_skipped_not_waited_for(engine: Any, users: Any) -> None:
    token, session_id = _session(engine, users)
    stale = utcnow() - timedelta(minutes=5)
    _set_last_seen(engine, session_id, stale)
    holder = engine.connect()
    held = holder.begin()
    try:  # another request's transaction holds the session row, uncommitted
        holder.execute(select(iam.sessions.c.id).where(iam.sessions.c.id == session_id).with_for_update())
        started = time.monotonic()
        with engine.begin() as conn:
            principal = service.resolve_session(conn, get_settings(), token)
        assert time.monotonic() - started < 5  # a wait would last until the 30 s statement timeout
        assert principal.session_id == session_id
        assert _last_seen(engine, session_id) == stale  # skipped while held
    finally:
        held.rollback()
        holder.close()
    service._touch_attempts.pop(session_id)  # a minute later: this process tries again
    with engine.begin() as conn:
        service.resolve_session(conn, get_settings(), token)
    assert _last_seen(engine, session_id) > stale  # recorded by the next request once the row is free


def test_the_requests_transaction_never_holds_the_session_row(engine: Any, users: Any) -> None:
    token, session_id = _session(engine, users)
    stale = utcnow() - timedelta(minutes=5)
    _set_last_seen(engine, session_id, stale)
    with engine.begin() as request:
        service.resolve_session(request, get_settings(), token)  # touches
        with engine.connect() as other:  # while the request's transaction is still open
            seen = other.execute(
                select(iam.sessions.c.last_seen_at)
                .where(iam.sessions.c.id == session_id)
                .with_for_update(nowait=True)  # raises if the request's transaction held the row
            ).scalar_one()
            other.rollback()
    assert seen > stale  # committed at once, visible to another connection


def test_a_failed_touch_never_fails_the_request(
    engine: Any, users: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, session_id = _session(engine, users)
    stale = utcnow() - timedelta(minutes=5)
    _set_last_seen(engine, session_id, stale)

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(service, "update", broken)
    with engine.begin() as conn:
        principal = service.resolve_session(conn, get_settings(), token)
    assert principal.session_id == session_id
    assert _last_seen(engine, session_id) == stale


def test_idle_expiry_is_unchanged(engine: Any, users: Any) -> None:
    token, session_id = _session(engine, users)
    idle = timedelta(minutes=get_settings().session_idle_minutes)
    _set_last_seen(engine, session_id, utcnow() - idle - timedelta(seconds=5))
    with engine.begin() as conn, pytest.raises(service.Unauthorized):
        service.resolve_session(conn, get_settings(), token)


def test_a_page_loads_concurrent_requests_touch_once(
    engine: Any, users: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, session_id = _session(engine, users)
    stale = utcnow() - timedelta(minutes=5)
    _set_last_seen(engine, session_id, stale)
    touches: list[object] = []
    real = service._touch_engine

    def counting(main: Any) -> Any:
        touches.append(main)
        return real(main)

    monkeypatch.setattr(service, "_touch_engine", counting)
    start = threading.Barrier(10)
    resolved: list[str] = []

    def request() -> None:
        start.wait()
        with engine.begin() as conn:
            resolved.append(service.resolve_session(conn, get_settings(), token).session_id)

    threads = [threading.Thread(target=request) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert resolved == [session_id] * 10
    assert len(touches) == 1  # one touch for the ten requests of one stale session
    assert _last_seen(engine, session_id) > stale


def test_a_busy_touch_pool_is_skipped_not_waited_for(engine: Any, users: Any) -> None:
    token, session_id = _session(engine, users)
    stale = utcnow() - timedelta(minutes=5)
    _set_last_seen(engine, session_id, stale)
    pool = service._touch_engine(engine)
    taken = [pool.connect() for _ in range(2)]  # the touches' whole pool, in use
    try:
        started = time.monotonic()
        with engine.begin() as conn:
            principal = service.resolve_session(conn, get_settings(), token)
        # skipped after the 0.5 s checkout timeout, not after the 30 s pool wait
        assert time.monotonic() - started < 5
        assert principal.session_id == session_id
        assert _last_seen(engine, session_id) == stale
    finally:
        for c in taken:
            c.close()

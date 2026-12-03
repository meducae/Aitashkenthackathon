"""Users, roles and server-side sessions.

Sessions: the cookie holds a 256-bit random token; the database stores its SHA-256. Each session has its own CSRF
token (returned once at login and on /auth/session, stored hashed) that every unsafe request must echo in the
X-CSRF-Token header. Sessions expire absolutely (session_ttl_hours) and on inactivity (session_idle_minutes).

Login: constant-time verification (a dummy hash for unknown users), per-account lockout after repeated failures and a
per-IP failure budget; every attempt is recorded and audited.

Judge personas (decision 51, judges.py) have no password: they sign in only through the judge sign-in, and their
principals refuse shared-state writes (judge_mode.py)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, create_engine, delete, event, func, insert, select, update
from sqlalchemy.exc import TimeoutError as PoolTimeout

from xray.core.errors import Conflict, NotFound, TooManyRequests, Unauthorized, UnprocessableData
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import iam
from xray.modules.audit import service as audit
from xray.modules.iam.judge_mode import JUDGE_PREFIX, READ_ONLY_FOR_JUDGES, JudgeModeRefused, is_judge
from xray.modules.iam.passwords import (
    WeakPassword,
    check_policy,
    hash_password,
    needs_rehash,
    verify_password,
)
from xray.modules.iam.permissions import PERMISSIONS, ROLES, permissions_for
from xray.settings import Settings

IP_FAILURE_WINDOW = timedelta(minutes=15)
IP_FAILURE_LIMIT = 30


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    username: str
    display_name: str
    roles: tuple[str, ...]
    permissions: frozenset[str]
    session_id: str
    csrf_token: str
    must_change_password: bool
    judge: bool = False  # a decision-51 persona
    writing: bool = False  # set per request for a judge: the request's method is unsafe

    def holds(self, permission: str) -> bool:
        """The role grants it (no judge-mode rule): for modules that turn a judge's write into a dry run."""
        return permission in self.permissions

    def can(self, permission: str) -> bool:
        if permission not in self.permissions:
            return False
        if self.judge and self.writing and permission in READ_ONLY_FOR_JUDGES:
            raise JudgeModeRefused(permission)
        return True


@dataclass(frozen=True)
class NewSession:
    token: str
    csrf_token: str
    expires_at: datetime
    principal: Principal


@dataclass(frozen=True)
class LoginOutcome:
    """Login never raises inside the caller's transaction: failed attempts, lockout counters and their audit rows
    must commit even though the response is an error. The router commits, then raises `error` if set."""

    session: NewSession | None = None
    error: Unauthorized | TooManyRequests | None = None


def sync_roles(conn: Connection) -> None:
    """Mirror the code-defined roles and permission matrix into iam.roles / iam.role_permissions."""
    for role in ROLES.values():
        stmt = select(iam.roles.c.code).where(iam.roles.c.code == role.code)
        if conn.execute(stmt).first() is None:
            conn.execute(
                insert(iam.roles).values(code=role.code, name=role.name, description=role.description)
            )
        else:
            conn.execute(
                update(iam.roles)
                .where(iam.roles.c.code == role.code)
                .values(name=role.name, description=role.description)
            )
        conn.execute(delete(iam.role_permissions).where(iam.role_permissions.c.role_code == role.code))
        for perm in sorted(role.permissions):
            conn.execute(insert(iam.role_permissions).values(role_code=role.code, permission=perm))


def user_roles(conn: Connection, user_id: UUID) -> tuple[str, ...]:
    rows = conn.execute(
        select(iam.user_roles.c.role_code).where(iam.user_roles.c.user_id == user_id)
    ).scalars()
    return tuple(sorted(rows))


def create_user(
    conn: Connection,
    *,
    username: str,
    display_name: str,
    password: str,
    roles: list[str],
    email: str | None = None,
    created_by: UUID | None = None,
    must_change_password: bool = True,
) -> UUID:
    username = username.strip().lower()
    if is_judge(username):
        raise UnprocessableData(
            f"“{JUDGE_PREFIX}” bilan boshlanadigan nomlar hakam hisoblari uchun band.",
            code="username_reserved",
        )
    unknown = [r for r in roles if r not in ROLES]
    if unknown:
        raise UnprocessableData(f"Noma’lum rol: {', '.join(unknown)}", code="unknown_role")
    try:
        check_policy(password, username)
    except WeakPassword as exc:
        raise UnprocessableData(str(exc), code="weak_password") from exc
    if conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).first():
        raise Conflict("Bu foydalanuvchi nomi band.", code="username_taken")
    user_id = uuid7()
    conn.execute(
        insert(iam.users).values(
            id=user_id,
            username=username,
            display_name=display_name.strip(),
            email=email,
            password_hash=hash_password(password),
            must_change_password=must_change_password,
            created_by=created_by,
        )
    )
    for role in sorted(set(roles)):
        conn.execute(insert(iam.user_roles).values(user_id=user_id, role_code=role, granted_by=created_by))
    audit.record(
        conn,
        action="iam.user_created",
        actor_id=str(created_by) if created_by else None,
        resource_type="user",
        resource_id=str(user_id),
        details={
            "username": username,
            "roles": sorted(roles),
            "actor_username": conn.execute(
                select(iam.users.c.username).where(iam.users.c.id == created_by)
            ).scalar()
            if created_by
            else None,
        },
    )
    return user_id


def set_roles(conn: Connection, *, user_id: UUID, roles: list[str], actor: Principal) -> None:
    unknown = [r for r in roles if r not in ROLES]
    if unknown:
        raise UnprocessableData(f"Noma’lum rol: {', '.join(unknown)}", code="unknown_role")
    if user_id == actor.user_id and "admin" in actor.roles and "admin" not in roles:
        raise UnprocessableData("O‘zingizdan administrator rolini olib bo‘lmaydi.", code="self_demotion")
    before = user_roles(conn, user_id)
    conn.execute(delete(iam.user_roles).where(iam.user_roles.c.user_id == user_id))
    for role in sorted(set(roles)):
        conn.execute(insert(iam.user_roles).values(user_id=user_id, role_code=role, granted_by=actor.user_id))
    revoke_user_sessions(conn, user_id, reason="roles_changed")
    audit.record(
        conn,
        action="iam.roles_changed",
        actor_id=str(actor.user_id),
        actor_username=actor.username,
        resource_type="user",
        resource_id=str(user_id),
        details={"before": list(before), "after": sorted(roles)},
    )


def set_active(conn: Connection, *, user_id: UUID, active: bool, actor: Principal) -> None:
    if user_id == actor.user_id and not active:
        raise UnprocessableData("O‘z hisobingizni o‘chirib bo‘lmaydi.", code="self_deactivation")
    result = conn.execute(
        update(iam.users).where(iam.users.c.id == user_id).values(is_active=active, updated_at=func.now())
    )
    if result.rowcount == 0:
        raise NotFound("Foydalanuvchi topilmadi.")
    if not active:
        revoke_user_sessions(conn, user_id, reason="deactivated")
    audit.record(
        conn,
        action="iam.user_activation",
        actor_id=str(actor.user_id),
        actor_username=actor.username,
        resource_type="user",
        resource_id=str(user_id),
        details={"active": active},
    )


def reset_password(conn: Connection, *, user_id: UUID, new_password: str, actor: Principal) -> None:
    row = conn.execute(select(iam.users.c.username).where(iam.users.c.id == user_id)).first()
    if row is None:
        raise NotFound("Foydalanuvchi topilmadi.")
    if is_judge(row.username):
        raise Conflict("Hakam hisobining paroli yo‘q va unga parol berilmaydi.", code="persona_no_password")
    try:
        check_policy(new_password, row.username)
    except WeakPassword as exc:
        raise UnprocessableData(str(exc), code="weak_password") from exc
    conn.execute(
        update(iam.users)
        .where(iam.users.c.id == user_id)
        .values(
            password_hash=hash_password(new_password),
            must_change_password=True,
            failed_login_count=0,
            locked_until=None,
            password_changed_at=func.now(),
            updated_at=func.now(),
        )
    )
    revoke_user_sessions(conn, user_id, reason="password_reset")
    audit.record(
        conn,
        action="iam.password_reset",
        actor_id=str(actor.user_id),
        actor_username=actor.username,
        resource_type="user",
        resource_id=str(user_id),
    )


def change_own_password(conn: Connection, *, principal: Principal, current: str, new: str) -> None:
    if principal.judge:
        raise JudgeModeRefused()
    row = conn.execute(select(iam.users.c.password_hash).where(iam.users.c.id == principal.user_id)).first()
    if row is None or not verify_password(row.password_hash, current):
        raise UnprocessableData("Joriy parol noto‘g‘ri.", code="wrong_password")
    if current == new:
        raise UnprocessableData("Yangi parol avvalgisidan farq qilishi kerak.", code="password_reused")
    try:
        check_policy(new, principal.username)
    except WeakPassword as exc:
        raise UnprocessableData(str(exc), code="weak_password") from exc
    conn.execute(
        update(iam.users)
        .where(iam.users.c.id == principal.user_id)
        .values(
            password_hash=hash_password(new),
            must_change_password=False,
            password_changed_at=func.now(),
            updated_at=func.now(),
        )
    )
    # Other sessions end; the current one stays valid.
    conn.execute(
        update(iam.sessions)
        .where(
            iam.sessions.c.user_id == principal.user_id,
            iam.sessions.c.id != principal.session_id,
            iam.sessions.c.revoked_at.is_(None),
        )
        .values(revoked_at=func.now(), revoke_reason="password_changed")
    )
    audit.record(
        conn,
        action="iam.password_changed",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        resource_type="user",
        resource_id=str(principal.user_id),
    )


def login(
    conn: Connection,
    settings: Settings,
    *,
    username: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
) -> LoginOutcome:
    username = username.strip().lower()
    now = utcnow()
    recent_ip_failures = (
        conn.execute(
            select(func.count())
            .select_from(iam.login_attempts)
            .where(
                iam.login_attempts.c.ip == ip,
                iam.login_attempts.c.success.is_(False),
                iam.login_attempts.c.at > now - IP_FAILURE_WINDOW,
            )
        ).scalar_one()
        if ip
        else 0
    )
    if recent_ip_failures >= IP_FAILURE_LIMIT:
        audit.record(
            conn,
            action="auth.login",
            outcome="denied",
            actor_username=username,
            ip=ip,
            details={"reason": "ip_rate_limited"},
        )
        return LoginOutcome(error=TooManyRequests("Juda ko‘p urinish. Birozdan keyin qayta urinib ko‘ring."))

    user = conn.execute(select(iam.users).where(iam.users.c.username == username)).mappings().first()
    password_ok = verify_password(user["password_hash"] if user else None, password)

    def fail(reason: str) -> LoginOutcome:
        conn.execute(insert(iam.login_attempts).values(username=username, ip=ip, success=False))
        audit.record(
            conn,
            action="auth.login",
            outcome="denied",
            actor_username=username,
            ip=ip,
            details={"reason": reason},
        )
        return LoginOutcome(
            error=Unauthorized("Foydalanuvchi nomi yoki parol noto‘g‘ri.", code="invalid_credentials")
        )

    if user is None:
        return fail("unknown_user")
    if is_judge(username):  # no password exists; the lockout counter of a persona is never touched
        return fail("judge_password_login")
    if not user["is_active"]:
        return fail("inactive")
    if user["locked_until"] is not None and user["locked_until"] > now:
        return fail("locked")
    if not password_ok:
        failures = user["failed_login_count"] + 1
        values: dict[str, object] = {"failed_login_count": failures}
        if failures >= settings.login_max_failures:
            values["locked_until"] = now + timedelta(minutes=settings.login_lockout_minutes)
            values["failed_login_count"] = 0
        conn.execute(update(iam.users).where(iam.users.c.id == user["id"]).values(**values))
        return fail("bad_password")

    if needs_rehash(user["password_hash"]):
        conn.execute(
            update(iam.users)
            .where(iam.users.c.id == user["id"])
            .values(password_hash=hash_password(password))
        )
    conn.execute(
        update(iam.users)
        .where(iam.users.c.id == user["id"])
        .values(failed_login_count=0, locked_until=None, last_login_at=now)
    )
    conn.execute(insert(iam.login_attempts).values(username=username, ip=ip, success=True))
    new = open_session(conn, settings, user, ip=ip, user_agent=user_agent)
    audit.record(conn, action="auth.login", actor_id=str(user["id"]), actor_username=username, ip=ip)
    return LoginOutcome(session=new)


def open_session(
    conn: Connection, settings: Settings, user: Any, *, ip: str | None, user_agent: str | None
) -> NewSession:
    """A new server-side session for `user` (a users row): the cookie token is returned once, its hash is stored."""
    now = utcnow()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    expires = now + timedelta(hours=settings.session_ttl_hours)
    session_id = _sha(token)
    conn.execute(
        insert(iam.sessions).values(
            id=session_id,
            user_id=user["id"],
            csrf_token=csrf,
            expires_at=expires,
            ip=ip,
            user_agent=(user_agent or "")[:300],
        )
    )
    roles = user_roles(conn, user["id"])
    principal = Principal(
        user_id=user["id"],
        username=user["username"],
        display_name=user["display_name"],
        roles=roles,
        permissions=permissions_for(roles),
        session_id=session_id,
        csrf_token=csrf,
        must_change_password=user["must_change_password"],
        judge=is_judge(user["username"]),
    )
    return NewSession(token=token, csrf_token=csrf, expires_at=expires, principal=principal)


log = logging.getLogger("xray.iam.sessions")
TOUCH_AFTER = timedelta(minutes=1)  # last_seen_at is written at most this often per session
TOUCH_CHECKOUT_SECONDS = 0.5  # a touch never waits longer for a connection: it skips
TOUCH_STATEMENT_MS = 2_000
_TOUCH_KEYS = 4_096  # touch attempts remembered before the old ones are pruned
_touch_lock = threading.Lock()
_touch_attempts: dict[str, float] = {}  # session id -> monotonic time of this process's last touch attempt


def _claim_touch(session_id: str) -> bool:
    """One touch attempt per session and TOUCH_AFTER in this process. A page load after an idle minute fires its
    requests at once, and each would otherwise try the same touch."""
    now = time.monotonic()
    window = TOUCH_AFTER.total_seconds()
    with _touch_lock:
        last = _touch_attempts.get(session_id)
        if last is not None and now - last < window:
            return False
        _touch_attempts[session_id] = now
        if len(_touch_attempts) > _TOUCH_KEYS:
            for key in [k for k, t in _touch_attempts.items() if now - t >= window]:
                del _touch_attempts[key]
        return True


@lru_cache(maxsize=4)
def _touch_engine(main: Engine) -> Engine:
    """The touches' own small pool: a touch never takes a connection a request needs, and never waits for one
    longer than TOUCH_CHECKOUT_SECONDS."""
    engine = create_engine(
        main.url,
        pool_size=2,
        max_overflow=0,
        pool_timeout=TOUCH_CHECKOUT_SECONDS,
        pool_pre_ping=True,
        pool_recycle=1800,
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn: Any, _record: Any) -> None:
        with dbapi_conn.cursor() as cur:
            cur.execute(f"SET statement_timeout = {TOUCH_STATEMENT_MS}")
            cur.execute("SET TIME ZONE 'UTC'")
        dbapi_conn.commit()

    return engine


def _touch(conn: Connection, session_id: str, now: datetime) -> None:
    """Record the session's activity outside the request's transaction, committed at once.

    The request's transaction lasts until its endpoint returns. A touch there held the session row for the whole
    request, so one slow request made its session's concurrent requests wait at the same UPDATE until the statement
    timeout (a 500). Here one request per session and minute tries (_claim_touch), on a pool of its own; the row is
    held for one statement, a row another transaction holds is skipped (SKIP LOCKED), and a busy pool or any failure
    is logged, never raised. A skipped touch is recorded by a later request; idle expiry reads last_seen_at as
    before."""
    if not _claim_touch(session_id):
        return
    try:
        stale = (
            select(iam.sessions.c.id)
            .where(iam.sessions.c.id == session_id, iam.sessions.c.last_seen_at < now - TOUCH_AFTER)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        with _touch_engine(conn.engine).begin() as own:
            own.execute(update(iam.sessions).where(iam.sessions.c.id == stale).values(last_seen_at=now))
    except PoolTimeout:
        log.warning("session activity not recorded: no connection within %.1f s", TOUCH_CHECKOUT_SECONDS)
    except Exception:
        log.exception("session activity not recorded")


def resolve_session(conn: Connection, settings: Settings, token: str | None) -> Principal:
    if not token or len(token) > 200:
        raise Unauthorized()
    session_id = _sha(token)
    row = (
        conn.execute(
            select(
                iam.sessions,
                iam.users.c.username,
                iam.users.c.display_name,
                iam.users.c.is_active,
                iam.users.c.must_change_password,
            )
            .join(iam.users, iam.users.c.id == iam.sessions.c.user_id)
            .where(iam.sessions.c.id == session_id)
        )
        .mappings()
        .first()
    )
    now = utcnow()
    if (
        row is None
        or row["revoked_at"] is not None
        or row["expires_at"] <= now
        or not row["is_active"]
        or row["last_seen_at"] + timedelta(minutes=settings.session_idle_minutes) <= now
    ):
        raise Unauthorized("Sessiya tugagan. Qayta kiring.", code="session_expired")
    if now - row["last_seen_at"] > TOUCH_AFTER:
        _touch(conn, session_id, now)
    roles = user_roles(conn, row["user_id"])
    return Principal(
        user_id=row["user_id"],
        username=row["username"],
        display_name=row["display_name"],
        roles=roles,
        permissions=permissions_for(roles),
        session_id=session_id,
        csrf_token=row["csrf_token"],
        must_change_password=row["must_change_password"],
        judge=is_judge(row["username"]),
    )


def csrf_valid(principal: Principal, presented: str | None) -> bool:
    if not presented or len(presented) > 200:
        return False
    return hmac.compare_digest(principal.csrf_token.encode(), presented.encode())


def logout(conn: Connection, principal: Principal) -> None:
    conn.execute(
        update(iam.sessions)
        .where(iam.sessions.c.id == principal.session_id)
        .values(revoked_at=func.now(), revoke_reason="logout")
    )
    audit.record(
        conn, action="auth.logout", actor_id=str(principal.user_id), actor_username=principal.username
    )


def revoke_user_sessions(conn: Connection, user_id: UUID, reason: str) -> None:
    conn.execute(
        update(iam.sessions)
        .where(iam.sessions.c.user_id == user_id, iam.sessions.c.revoked_at.is_(None))
        .values(revoked_at=func.now(), revoke_reason=reason)
    )


def known_permission(permission: str) -> bool:
    return permission in PERMISSIONS

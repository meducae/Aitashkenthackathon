"""Judge personas (README decision 51).

One fictional account per IAM role, labelled fictional, with one-click sign-in and no password: the stored hash is an
unusable marker, so no password is ever stored, committed or shown, and a password login as a persona always fails
(without touching its lockout counter). GET /auth/judges and POST /auth/judge-sign-in answer 404 unless the deployment
sets XRAY_JUDGE_SIGNIN=true (off by default). Every sign-in is audited and rate limited per IP.

A persona uses every feature of its role; it changes no shared state (judge_mode.py) and its uploads into the shared
evidence stores are dry runs. Its own writes (cases, runs, analyst sessions) stay its own. `xray judges reset` revokes
the personas' sessions, deletes their data through the owners' cleaners (CLEANERS, one entry per owner request, the
same pattern as the market-watch providers; none is registered yet, so reset deletes nothing beyond the sessions),
re-seeds the personas, and reports every row that still refers to a persona, so nothing is reported as deleted that
was not. The audit log is permanent: reset never touches it.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from xray.core.errors import TooManyRequests, Unauthorized
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import iam
from xray.modules.audit import service as audit
from xray.modules.iam import service
from xray.modules.iam.judge_mode import JUDGE_PREFIX
from xray.modules.iam.permissions import ROLES
from xray.settings import Settings

log = logging.getLogger("xray.iam.judges")

# A marker, not a hash: argon2 rejects it as an invalid hash, so no password can ever match.
UNUSABLE_HASH = "!hakam:parolsiz"
SIGNIN_WINDOW = timedelta(minutes=15)
SIGNIN_LIMIT = 60  # judge sign-ins per IP in the window (judges in one venue may share a NAT address)
FICTIONAL_NOTE = "Hakamlar uchun namoyish hisobi, haqiqiy xodim emas."


@dataclass(frozen=True)
class Persona:
    role: str
    username: str
    display_name: str
    description: str


PERSONAS: tuple[Persona, ...] = tuple(
    Persona(
        role=r.code,
        username=f"{JUDGE_PREFIX}{r.code.replace('_', '-')}",
        display_name=f"{r.name} (hakam)",
        description=r.description,
    )
    for r in ROLES.values()
)
BY_ROLE = {p.role: p for p in PERSONAS}


# --------------------------------------------------------------------------------------------------- personas
def _ensure_role_rows(conn: Connection) -> None:
    present = set(conn.execute(select(iam.roles.c.code)).scalars())
    if not set(BY_ROLE) <= present:
        service.sync_roles(conn)


def ensure_personas(conn: Connection, *, reactivate: bool = False) -> dict[str, UUID]:
    """Create missing personas; hold every persona to its definition (one role, no password, no forced change).
    An administrator's deactivation is kept unless `reactivate` (the reset)."""
    _ensure_role_rows(conn)
    out: dict[str, UUID] = {}
    for p in PERSONAS:
        created = conn.execute(
            pg_insert(iam.users)
            .values(
                id=uuid7(),
                username=p.username,
                display_name=p.display_name,
                password_hash=UNUSABLE_HASH,
                must_change_password=False,
            )
            .on_conflict_do_nothing(index_elements=[iam.users.c.username])
            .returning(iam.users.c.id)
        ).scalar()
        user_id = conn.execute(select(iam.users.c.id).where(iam.users.c.username == p.username)).scalar_one()
        values: dict[str, Any] = {
            "display_name": p.display_name,
            "password_hash": UNUSABLE_HASH,
            "must_change_password": False,
            "failed_login_count": 0,
            "locked_until": None,
        }
        if reactivate:
            values["is_active"] = True
        conn.execute(update(iam.users).where(iam.users.c.id == user_id).values(**values))
        conn.execute(
            iam.user_roles.delete().where(
                iam.user_roles.c.user_id == user_id, iam.user_roles.c.role_code != p.role
            )
        )
        conn.execute(
            pg_insert(iam.user_roles).values(user_id=user_id, role_code=p.role).on_conflict_do_nothing()
        )
        if created is not None:
            audit.record(
                conn,
                action="iam.user_created",
                resource_type="user",
                resource_id=str(user_id),
                details={"username": p.username, "roles": [p.role], "persona": True},
            )
        out[p.role] = user_id
    return out


# --------------------------------------------------------------------------------------------------- sign-in
def sign_in(
    conn: Connection, settings: Settings, *, role: str, ip: str | None, user_agent: str | None
) -> service.LoginOutcome:
    """One-click sign-in as the persona of `role`. Never raises inside the caller's transaction (as service.login)."""
    persona = BY_ROLE[role]
    now = utcnow()
    recent = conn.execute(
        select(func.count())
        .select_from(iam.login_attempts)
        .where(
            iam.login_attempts.c.ip.is_(None) if ip is None else iam.login_attempts.c.ip == ip,
            iam.login_attempts.c.username.startswith(JUDGE_PREFIX),
            iam.login_attempts.c.at > now - SIGNIN_WINDOW,
        )
    ).scalar_one()
    if recent >= SIGNIN_LIMIT:
        audit.record(
            conn,
            action="auth.judge_sign_in",
            outcome="denied",
            actor_username=persona.username,
            ip=ip,
            details={"reason": "ip_rate_limited", "role": role},
        )
        return service.LoginOutcome(
            error=TooManyRequests("Juda ko‘p kirish. Birozdan keyin qayta urinib ko‘ring.")
        )
    ensure_personas(conn)
    user = conn.execute(select(iam.users).where(iam.users.c.username == persona.username)).mappings().one()
    if not user["is_active"]:
        audit.record(
            conn,
            action="auth.judge_sign_in",
            outcome="denied",
            actor_username=persona.username,
            ip=ip,
            details={"reason": "persona_inactive", "role": role},
        )
        return service.LoginOutcome(
            error=Unauthorized(
                "Bu hakam hisobi administrator tomonidan o‘chirilgan.", code="persona_inactive"
            )
        )
    conn.execute(update(iam.users).where(iam.users.c.id == user["id"]).values(last_login_at=now))
    conn.execute(iam.login_attempts.insert().values(username=persona.username, ip=ip, success=True))
    new = service.open_session(conn, settings, user, ip=ip, user_agent=user_agent)
    audit.record(
        conn,
        action="auth.judge_sign_in",
        actor_id=str(user["id"]),
        actor_username=persona.username,
        ip=ip,
        details={"role": role, "fictional": True},
    )
    return service.LoginOutcome(session=new)


# --------------------------------------------------------------------------------------------------- reset
@dataclass(frozen=True)
class Cleaner:
    owner: str  # the session owning `entry`
    entry: (
        str  # "module:function": fn(conn, user_ids: list[UUID], usernames: list[str]) -> int (rows deleted)
    )
    covers: str  # what it deletes, said in the report


# One entry per owner request; the owner writes `entry` in its own module.
CLEANERS: tuple[Cleaner, ...] = ()

# Columns that name the user who wrote a row (uuid: the user id; text: the id or the username).
USER_COLUMNS = (
    "created_by",
    "submitted_by",
    "uploaded_by",
    "user_id",
    "owner_user_id",
    "decided_by",
    "reviewed_by",
    "requested_by",
    "started_by",
    "assigned_to",
    "author_id",
    "entered_by",
    "actor_id",
)
SKIP_SCHEMAS = ("iam", "audit")  # accounts and sessions are re-seeded; the audit log is permanent


@dataclass
class ResetReport:
    personas: dict[str, str] = field(default_factory=dict)  # role -> username
    sessions_revoked: int = 0
    cleaned: list[tuple[str, str, int]] = field(default_factory=list)  # owner, covers, rows
    failed: list[tuple[str, str]] = field(default_factory=list)  # owner, error
    remaining: list[tuple[str, int]] = field(
        default_factory=list
    )  # "schema.table.column", rows still referring


def _remaining(conn: Connection, user_ids: list[UUID], usernames: list[str]) -> list[tuple[str, int]]:
    from xray.db.metadata import SCHEMAS

    schemas = [s for s in SCHEMAS if s not in SKIP_SCHEMAS]
    cols = conn.execute(
        text(
            "SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = ANY(:schemas) AND column_name = ANY(:cols) AND data_type IN ('uuid', 'text') "
            "ORDER BY 1, 2, 3"
        ),
        {"schemas": schemas, "cols": list(USER_COLUMNS)},
    ).all()
    ids_text = [str(u) for u in user_ids]
    out = []
    for schema, table, column, dtype in cols:
        values = user_ids if dtype == "uuid" else [*ids_text, *usernames]
        n = conn.execute(
            text(f'SELECT count(*) FROM "{schema}"."{table}" WHERE "{column}" = ANY(:v)'), {"v": values}
        ).scalar_one()
        if n:
            out.append((f"{schema}.{table}.{column}", int(n)))
    return out


def reset(conn: Connection, cleaners: tuple[Cleaner, ...] | None = None) -> ResetReport:
    """Revoke the personas' sessions, delete their data through the owners' cleaners, re-seed the personas, and report
    what still refers to them. Each cleaner runs in its own savepoint: a failing owner is reported, never hidden."""
    report = ResetReport()
    _ensure_role_rows(conn)
    existing = dict(
        conn.execute(
            select(iam.users.c.username, iam.users.c.id).where(
                iam.users.c.username.in_([p.username for p in PERSONAS])
            )
        ).all()
    )
    user_ids = list(existing.values())
    usernames = list(existing.keys())
    if user_ids:
        report.sessions_revoked = int(
            conn.execute(
                update(iam.sessions)
                .where(iam.sessions.c.user_id.in_(user_ids), iam.sessions.c.revoked_at.is_(None))
                .values(revoked_at=func.now(), revoke_reason="judges_reset")
            ).rowcount
            or 0
        )
    for c in CLEANERS if cleaners is None else cleaners:
        try:
            module, func_name = c.entry.split(":")
            fn: Callable[..., int] = getattr(importlib.import_module(module), func_name)
            with conn.begin_nested():
                rows = int(fn(conn, user_ids, usernames) or 0)
            report.cleaned.append((c.owner, c.covers, rows))
        except Exception as exc:  # reported, never hidden
            log.exception("judge data cleaner of %s failed", c.owner)
            report.failed.append((c.owner, str(exc)[:200]))
    seeded = ensure_personas(conn, reactivate=True)
    report.personas = {role: BY_ROLE[role].username for role in seeded}
    report.remaining = _remaining(
        conn, [*user_ids, *(i for i in seeded.values() if i not in user_ids)], usernames
    )
    audit.record(
        conn,
        action="iam.judges_reset",
        resource_type="judges",
        resource_id="personas",
        details={
            "sessions_revoked": report.sessions_revoked,
            "cleaned": [{"owner": o, "rows": n} for o, _, n in report.cleaned],
            "failed": [o for o, _ in report.failed],
            "remaining": dict(report.remaining),
        },
    )
    return report

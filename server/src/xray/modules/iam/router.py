from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import Connection, func, select

from xray.core.db import DB, get_engine
from xray.core.errors import NotFound, Unauthorized, UnprocessableData
from xray.core.logging import user_id_var
from xray.core.schemas import Page
from xray.db.schema import audit as audit_schema
from xray.db.schema import iam
from xray.modules.audit import service as audit
from xray.modules.iam import judges, service
from xray.modules.iam.deps import client_ip, current_principal, require
from xray.modules.iam.permissions import PERMISSIONS, ROLES
from xray.modules.iam.schemas import (
    AdminPasswordReset,
    AdminUserCreate,
    AdminUserOut,
    AdminUserPatch,
    AuditEventOut,
    AuditVerifyOut,
    JudgePersonaOut,
    JudgeSignInIn,
    LoginIn,
    PasswordChangeIn,
    PermissionOut,
    RoleOut,
    RolesMatrix,
    SessionInfo,
    UserOut,
)
from xray.modules.iam.service import Principal
from xray.settings import get_settings

router = APIRouter(tags=["auth"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


def _user_out(p: Principal) -> UserOut:
    return UserOut(
        id=str(p.user_id),
        username=p.username,
        display_name=p.display_name,
        roles=list(p.roles),
        permissions=sorted(p.permissions),
        must_change_password=p.must_change_password,
        judge=p.judge,
    )


@router.post("/auth/login", response_model=SessionInfo)
def login(body: LoginIn, request: Request, response: Response) -> SessionInfo:
    settings = get_settings()
    # Own transaction: failed attempts must be recorded even though the response is an error.
    with get_engine().begin() as conn:
        outcome = service.login(
            conn,
            settings,
            username=body.username,
            password=body.password,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    if outcome.error is not None:
        raise outcome.error
    assert outcome.session is not None
    return _start_session(response, outcome.session)


def _start_session(response: Response, new: service.NewSession) -> SessionInfo:
    settings = get_settings()
    response.set_cookie(
        settings.cookie_name,
        new.token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return SessionInfo(user=_user_out(new.principal), csrf_token=new.csrf_token, expires_at=new.expires_at)


def _judges_enabled() -> None:
    """Decision 51: the judge sign-in exists only where the deployment turns it on; elsewhere it is not there."""
    if not get_settings().judge_signin:
        raise NotFound()


@router.get(
    "/auth/judges",
    response_model=list[JudgePersonaOut],
    summary="Hakam hisoblari (to‘qima shaxslar, faqat yoqilgan joylashuvda)",
    responses={404: {"description": "XRAY_JUDGE_SIGNIN is off (the default)."}},
)
def list_judges() -> list[JudgePersonaOut]:
    _judges_enabled()
    return [
        JudgePersonaOut(
            role=p.role,
            role_name=ROLES[p.role].name,
            username=p.username,
            display_name=p.display_name,
            description=p.description,
            note_uz=judges.FICTIONAL_NOTE,
        )
        for p in judges.PERSONAS
    ]


@router.post(
    "/auth/judge-sign-in",
    response_model=SessionInfo,
    summary="Hakam sifatida bir bosishda kirish (parolsiz, audit va cheklov bilan)",
    responses={404: {"description": "XRAY_JUDGE_SIGNIN is off (the default)."}},
)
def judge_sign_in(body: JudgeSignInIn, request: Request, response: Response) -> SessionInfo:
    _judges_enabled()
    if body.role not in judges.BY_ROLE:
        raise UnprocessableData("Bunday rol uchun hakam hisobi yo‘q.", code="unknown_persona")
    # Own transaction, as the password login: a refusal and its audit row commit even though the response is an error.
    with get_engine().begin() as conn:
        outcome = judges.sign_in(
            conn,
            get_settings(),
            role=body.role,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    if outcome.error is not None:
        raise outcome.error
    assert outcome.session is not None
    return _start_session(response, outcome.session)


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    principal: Principal = Depends(current_principal),
    conn: Connection = DB,
) -> Response:
    service.logout(conn, principal)
    settings = get_settings()
    response.delete_cookie(settings.cookie_name, path="/")
    response.status_code = 204
    return response


@router.get(
    "/auth/session",
    response_model=SessionInfo,
    responses={
        204: {"description": "No active session (anonymous visitor). Protected routes still answer 401."}
    },
)
def session(request: Request, conn: Connection = DB) -> SessionInfo | Response:
    """The signed-in session, or 204 No Content for an anonymous visitor. Public pages ask on every visit, and having
    no session is an answer here, not an error. A stale or revoked cookie is cleared."""
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)
    try:
        principal = service.resolve_session(conn, settings, token)
    except Unauthorized:
        empty = Response(status_code=204)
        if token:
            empty.delete_cookie(settings.cookie_name, path="/")
        return empty
    user_id_var.set(str(principal.user_id))
    return SessionInfo(user=_user_out(principal), csrf_token=principal.csrf_token)


@router.post("/auth/password", status_code=204)
def change_password(
    body: PasswordChangeIn,
    principal: Principal = Depends(current_principal),
    conn: Connection = DB,
) -> Response:
    service.change_own_password(
        conn, principal=principal, current=body.current_password, new=body.new_password
    )
    return Response(status_code=204)


# ----------------------------------------------------------------------------------------------------- admin


def _admin_user(conn: Connection, user_id: UUID) -> AdminUserOut:
    row = conn.execute(select(iam.users).where(iam.users.c.id == user_id)).mappings().first()
    if row is None:
        raise NotFound("Foydalanuvchi topilmadi.")
    return AdminUserOut(
        id=str(row["id"]),
        username=row["username"],
        display_name=row["display_name"],
        email=row["email"],
        roles=list(service.user_roles(conn, row["id"])),
        is_active=row["is_active"],
        must_change_password=row["must_change_password"],
        locked_until=row["locked_until"],
        last_login_at=row["last_login_at"],
        created_at=row["created_at"],
    )


@admin_router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    q: str = Query(default="", max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require("admin.users")),
    conn: Connection = DB,
) -> Page[AdminUserOut]:
    conds = [iam.users.c.username.ilike(f"%{q.strip().lower()}%")] if q.strip() else []
    total = conn.execute(select(func.count()).select_from(iam.users).where(*conds)).scalar_one()
    ids = (
        conn.execute(
            select(iam.users.c.id).where(*conds).order_by(iam.users.c.username).limit(limit).offset(offset)
        )
        .scalars()
        .all()
    )
    return Page(items=[_admin_user(conn, i) for i in ids], total=total, limit=limit, offset=offset)


@admin_router.post("/users", response_model=AdminUserOut, status_code=201)
def create_user(
    body: AdminUserCreate,
    actor: Principal = Depends(require("admin.users")),
    conn: Connection = DB,
) -> AdminUserOut:
    user_id = service.create_user(
        conn,
        username=body.username,
        display_name=body.display_name,
        password=body.password,
        roles=body.roles,
        email=body.email,
        created_by=actor.user_id,
        must_change_password=True,
    )
    return _admin_user(conn, user_id)


@admin_router.patch("/users/{user_id}", response_model=AdminUserOut)
def patch_user(
    user_id: UUID,
    body: AdminUserPatch,
    actor: Principal = Depends(require("admin.users")),
    conn: Connection = DB,
) -> AdminUserOut:
    _admin_user(conn, user_id)
    if body.roles is not None:
        service.set_roles(conn, user_id=user_id, roles=body.roles, actor=actor)
    if body.is_active is not None:
        service.set_active(conn, user_id=user_id, active=body.is_active, actor=actor)
    return _admin_user(conn, user_id)


@admin_router.post("/users/{user_id}/password", status_code=204)
def reset_password(
    user_id: UUID,
    body: AdminPasswordReset,
    actor: Principal = Depends(require("admin.users")),
    conn: Connection = DB,
) -> Response:
    service.reset_password(conn, user_id=user_id, new_password=body.new_password, actor=actor)
    return Response(status_code=204)


@admin_router.get("/roles", response_model=RolesMatrix)
def roles_matrix(_: Principal = Depends(require("admin.users"))) -> RolesMatrix:
    return RolesMatrix(
        roles=[
            RoleOut(code=r.code, name=r.name, description=r.description, permissions=sorted(r.permissions))
            for r in ROLES.values()
        ],
        permissions=[PermissionOut(code=k, description=v) for k, v in PERMISSIONS.items()],
    )


@admin_router.get("/audit", response_model=Page[AuditEventOut])
def audit_events(
    action: str | None = Query(default=None, max_length=80),
    actor: str | None = Query(default=None, max_length=64),
    outcome: str | None = Query(default=None, pattern="^(success|denied|error)$"),
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require("admin.audit")),
    conn: Connection = DB,
) -> Page[AuditEventOut]:
    e = audit_schema.events
    conds = []
    if action:
        conds.append(e.c.action.startswith(action))
    if actor:
        conds.append(e.c.actor_username == actor.lower())
    if outcome:
        conds.append(e.c.outcome == outcome)
    if since:
        conds.append(e.c.at >= since)
    if until:
        conds.append(e.c.at < until)
    total = conn.execute(select(func.count()).select_from(e).where(*conds)).scalar_one()
    rows = conn.execute(
        select(e).where(*conds).order_by(e.c.id.desc()).limit(limit).offset(offset)
    ).mappings()
    items = [
        AuditEventOut(
            id=r["id"],
            at=r["at"],
            actor_id=str(r["actor_id"]) if r["actor_id"] else None,
            actor_username=r["actor_username"],
            ip=r["ip"],
            request_id=r["request_id"],
            action=r["action"],
            resource_type=r["resource_type"],
            resource_id=r["resource_id"],
            outcome=r["outcome"],
            details=r["details"],
        )
        for r in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


@admin_router.get("/audit/verify", response_model=AuditVerifyOut)
def audit_verify(_: Principal = Depends(require("admin.audit")), conn: Connection = DB) -> AuditVerifyOut:
    result = audit.verify(conn)
    broken = result.get("broken_at")
    return AuditVerifyOut(
        ok=bool(result["ok"]),
        checked=int(result["checked"]),
        broken_at=None if broken is None else str(broken),
    )

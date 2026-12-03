"""FastAPI dependencies for authentication, CSRF and permissions. Permission checks happen on the server for every
route; hiding navigation in the web client is only a convenience. A judge persona's unsafe request that needs a
shared-state permission is refused with `judge_mode` (decision 51, judge_mode.py) and audited like any denial."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace

from fastapi import Depends, Request
from sqlalchemy import Connection

from xray.core.db import DB, get_engine
from xray.core.errors import Forbidden
from xray.core.logging import log_event, user_id_var
from xray.modules.audit import service as audit
from xray.modules.iam.judge_mode import JudgeModeRefused
from xray.modules.iam.service import Principal, csrf_valid, known_permission, resolve_session
from xray.settings import get_settings

log = logging.getLogger("xray.authz")
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def client_ip(request: Request) -> str | None:
    # Behind the bundled reverse proxy uvicorn runs with --proxy-headers, so request.client is the real client.
    return request.client.host if request.client else None


def record_denial(
    *,
    actor_id: str | None,
    actor_username: str | None,
    resource_type: str,
    resource_id: str,
    reason: str = "missing_permission",
    permission: str | None = None,
    ip: str | None = None,
) -> None:
    """Record an authorization denial as `authz.denied` in the audit trail.

    For permission checks made inside a handler or a service function (the route dependencies below record their own):
    call it right before raising the 403. Denials are audited in their own transaction, because the request's
    transaction rolls back with the 403; a failure to audit is logged and never masks the denial itself."""
    try:
        with get_engine().begin() as conn:
            audit.record(
                conn,
                action="authz.denied",
                outcome="denied",
                actor_id=actor_id,
                actor_username=actor_username,
                ip=ip,
                resource_type=resource_type,
                resource_id=resource_id,
                details={"reason": reason, "permission": permission},
            )
    except Exception:  # pragma: no cover - auditing must not mask the denial itself
        log.exception("could not audit a denial")


def _record_denial(
    principal: Principal | None, request: Request, reason: str, permission: str | None = None
) -> None:
    record_denial(
        actor_id=str(principal.user_id) if principal else None,
        actor_username=principal.username if principal else None,
        resource_type="route",
        resource_id=f"{request.method} {request.url.path}",
        reason=reason,
        permission=permission,
        ip=client_ip(request),
    )


def current_principal(request: Request, conn: Connection = DB) -> Principal:
    settings = get_settings()
    principal = resolve_session(conn, settings, request.cookies.get(settings.cookie_name))
    if principal.judge:
        principal = replace(principal, writing=request.method in UNSAFE_METHODS)
    user_id_var.set(str(principal.user_id))
    if request.method in UNSAFE_METHODS and not csrf_valid(principal, request.headers.get("x-csrf-token")):
        log_event(log, logging.WARNING, "csrf.rejected", path=request.url.path)
        _record_denial(principal, request, "csrf")
        raise Forbidden("So‘rov tasdiqlanmadi (CSRF). Sahifani yangilang.", code="csrf_failed")
    return principal


def require(permission: str) -> Callable[..., Principal]:
    if not known_permission(permission):
        raise RuntimeError(f"unknown permission {permission!r}")

    def dependency(request: Request, principal: Principal = Depends(current_principal)) -> Principal:
        try:
            allowed = principal.can(permission)
        except JudgeModeRefused:
            _record_denial(principal, request, "judge_mode", permission)
            raise
        if not allowed:
            _record_denial(principal, request, "missing_permission", permission)
            raise Forbidden(
                "Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": permission}
            )
        if principal.must_change_password and permission != "ai.use" and request.method in UNSAFE_METHODS:
            raise Forbidden("Avval parolni almashtiring.", code="password_change_required")
        return principal

    dependency.__name__ = f"require_{permission.replace('.', '_')}"
    return dependency


def require_any(*permissions: str) -> Callable[..., Principal]:
    for permission in permissions:
        if not known_permission(permission):
            raise RuntimeError(f"unknown permission {permission!r}")

    def dependency(request: Request, principal: Principal = Depends(current_principal)) -> Principal:
        refused: JudgeModeRefused | None = None
        allowed = False
        for p in permissions:  # an allowed alternative wins over a judge-mode refusal of another
            try:
                if principal.can(p):
                    allowed = True
                    break
            except JudgeModeRefused as exc:
                refused = exc
        if not allowed and refused is not None:
            _record_denial(principal, request, "judge_mode", "|".join(permissions))
            raise refused
        if not allowed:
            _record_denial(principal, request, "missing_permission", "|".join(permissions))
            raise Forbidden("Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied")
        return principal

    return dependency

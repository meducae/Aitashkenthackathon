from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from xray.core.schemas import ApiModel

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
]


class LoginIn(ApiModel):
    username: Username
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class UserOut(ApiModel):
    id: str
    username: str
    display_name: str
    roles: list[str]
    permissions: list[str]
    must_change_password: bool
    judge: bool = False  # a fictional judge persona (decision 51): shared-state writes are refused


class SessionInfo(ApiModel):
    user: UserOut
    csrf_token: str
    expires_at: datetime | None = None


class JudgePersonaOut(ApiModel):
    """A fictional judge persona (decision 51): one per IAM role, one-click sign-in, no password."""

    role: str
    role_name: str
    username: str
    display_name: str
    description: str
    fictional: bool = True
    note_uz: str


class JudgeSignInIn(ApiModel):
    role: str = Field(min_length=3, max_length=40, pattern=r"^[a-z_]+$")


class PasswordChangeIn(ApiModel):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    new_password: Annotated[str, StringConstraints(min_length=12, max_length=256)]


class AdminUserOut(ApiModel):
    id: str
    username: str
    display_name: str
    email: str | None
    roles: list[str]
    is_active: bool
    must_change_password: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class AdminUserCreate(ApiModel):
    username: Username
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: Annotated[str, StringConstraints(max_length=200)] | None = None
    password: Annotated[str, StringConstraints(min_length=12, max_length=256)]
    roles: list[str] = Field(min_length=1, max_length=6)


class AdminUserPatch(ApiModel):
    roles: list[str] | None = Field(default=None, max_length=6)
    is_active: bool | None = None


class AdminPasswordReset(ApiModel):
    new_password: Annotated[str, StringConstraints(min_length=12, max_length=256)]


class RoleOut(ApiModel):
    code: str
    name: str
    description: str
    permissions: list[str]


class PermissionOut(ApiModel):
    code: str
    description: str


class RolesMatrix(ApiModel):
    roles: list[RoleOut]
    permissions: list[PermissionOut]


class AuditEventOut(ApiModel):
    id: int
    at: datetime
    actor_id: str | None
    actor_username: str | None
    ip: str | None
    request_id: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    details: dict


class AuditVerifyOut(ApiModel):
    ok: bool  # the hash chain is intact up to `checked` events
    checked: int
    broken_at: str | None = None  # the first event whose hash does not follow from its predecessor

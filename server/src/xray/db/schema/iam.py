"""Identity and access. Permissions are defined in code (xray.modules.iam.permissions) and mirrored into
`role_permissions` at startup so the matrix is queryable and auditable; roles are assigned to users here."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID

from xray.db.metadata import metadata
from xray.db.types import created_at, updated_at

users = Table(
    "users",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("username", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("email", Text),
    Column("password_hash", Text, nullable=False),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("must_change_password", Boolean, nullable=False, server_default=text("false")),
    Column("failed_login_count", Integer, nullable=False, server_default=text("0")),
    Column("locked_until", DateTime(timezone=True)),
    Column("last_login_at", DateTime(timezone=True)),
    Column("password_changed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("created_by", UUID(as_uuid=True)),
    created_at(),
    updated_at(),
    CheckConstraint(
        "username = lower(username) AND length(username) BETWEEN 3 AND 64", name="username_format"
    ),
    Index("uq_users_username", "username", unique=True),
    schema="iam",
)

roles = Table(
    "roles",
    metadata,
    Column("code", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False),
    schema="iam",
)

role_permissions = Table(
    "role_permissions",
    metadata,
    Column("role_code", Text, ForeignKey("iam.roles.code", ondelete="CASCADE"), primary_key=True),
    Column("permission", Text, primary_key=True),
    schema="iam",
)

user_roles = Table(
    "user_roles",
    metadata,
    Column("user_id", UUID(as_uuid=True), ForeignKey("iam.users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_code", Text, ForeignKey("iam.roles.code"), primary_key=True),
    Column("granted_by", UUID(as_uuid=True)),
    Column("granted_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="iam",
)

sessions = Table(
    "sessions",
    metadata,
    # The cookie carries a random token; only its SHA-256 is stored, so a database leak does not leak sessions.
    Column("id", Text, primary_key=True),
    Column("user_id", UUID(as_uuid=True), ForeignKey("iam.users.id", ondelete="CASCADE"), nullable=False),
    # Per-session CSRF token for the double-submit header. Not a credential on its own (useless without the
    # session cookie), so it is stored as issued and can be returned again on /auth/session after a page reload.
    Column("csrf_token", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("ip", Text),
    Column("user_agent", Text),
    Column("revoked_at", DateTime(timezone=True)),
    Column("revoke_reason", Text),
    Index("ix_sessions_user_id", "user_id"),
    schema="iam",
)

login_attempts = Table(
    "login_attempts",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", Text, nullable=False),
    Column("ip", Text),
    Column("success", Boolean, nullable=False),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_login_attempts_ip_at", "ip", "at"),
    Index("ix_login_attempts_username_at", "username", "at"),
    schema="iam",
)

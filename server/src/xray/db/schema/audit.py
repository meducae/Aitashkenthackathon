"""Append-only audit trail. Each row stores the hash of the previous row, so editing or deleting history breaks the
chain (verified by `xray audit verify`). A trigger created in the migration rejects UPDATE and DELETE."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, DateTime, Index, Table, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.db.metadata import metadata

events = Table(
    "events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("actor_id", UUID(as_uuid=True)),
    Column("actor_username", Text),
    Column("ip", Text),
    Column("request_id", Text),
    Column("action", Text, nullable=False),  # e.g. auth.login, case.status_changed, fiscal.review
    Column("resource_type", Text),
    Column("resource_id", Text),
    Column("outcome", Text, nullable=False),  # success | denied | error
    Column("details", JSONB, nullable=False),
    Column("prev_hash", Text, nullable=False),
    Column("hash", Text, nullable=False),
    Index("ix_events_at", "at"),
    Index("ix_events_actor_id_at", "actor_id", "at"),
    Index("ix_events_resource", "resource_type", "resource_id"),
    Index("ix_events_action", "action"),
    schema="audit",
)

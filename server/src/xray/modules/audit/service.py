"""Append-only, hash-chained audit trail.

`record()` runs inside the caller's transaction, so an audited action and its audit row commit or roll back together.
A transaction-scoped advisory lock serialises appends so each row's prev_hash is the true predecessor. `verify()`
recomputes the chain and reports the first broken link."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, select, text

from xray.core.logging import redact, request_id_var
from xray.core.timeutil import utcnow
from xray.db.schema.audit import events

GENESIS = "0" * 64
_LOCK_KEY = 0x5852_4159_4155_4454  # "XRAYAUDT"


def _digest(
    prev_hash: str,
    at: datetime,
    actor_id: str | None,
    action: str,
    resource_type: str | None,
    resource_id: str | None,
    outcome: str,
    details: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "prev": prev_hash,
            "at": at.isoformat(),
            "actor": actor_id,
            "action": action,
            "rtype": resource_type,
            "rid": resource_id,
            "outcome": outcome,
            "details": details,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record(
    conn: Connection,
    *,
    action: str,
    outcome: str = "success",
    actor_id: str | None = None,
    actor_username: str | None = None,
    ip: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> int:
    safe_details = redact(details or {})
    conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    prev = (
        conn.execute(select(events.c.hash).order_by(events.c.id.desc()).limit(1)).scalar_one_or_none()
        or GENESIS
    )
    at = utcnow()
    digest = _digest(prev, at, actor_id, action, resource_type, resource_id, outcome, safe_details)
    return int(
        conn.execute(
            events.insert()
            .values(
                at=at,
                actor_id=actor_id,
                actor_username=actor_username,
                ip=ip,
                request_id=request_id_var.get(),
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                details=safe_details,
                prev_hash=prev,
                hash=digest,
            )
            .returning(events.c.id)
        ).scalar_one()
    )


def verify(conn: Connection, batch: int = 5000) -> dict[str, Any]:
    prev = GENESIS
    checked = 0
    last_id = 0
    while True:
        rows = (
            conn.execute(select(events).where(events.c.id > last_id).order_by(events.c.id).limit(batch))
            .mappings()
            .all()
        )
        if not rows:
            return {"ok": True, "checked": checked}
        for row in rows:
            actor = str(row["actor_id"]) if row["actor_id"] else None
            expected = _digest(
                prev,
                row["at"],
                actor,
                row["action"],
                row["resource_type"],
                row["resource_id"],
                row["outcome"],
                row["details"],
            )
            if row["prev_hash"] != prev or row["hash"] != expected:
                return {"ok": False, "checked": checked, "broken_at": row["id"]}
            prev = row["hash"]
            checked += 1
            last_id = row["id"]

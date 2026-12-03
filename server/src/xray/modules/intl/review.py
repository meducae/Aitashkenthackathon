"""Match review: the list of match definitions with their decision history, and an analyst's decision.

A decision is a new row in intl.match_decisions (append-only); the newest decision is the match's status. It enters
the benchmark at the next snapshot build, which reads matches as of the build (stated in the response's history and in
the panel). Every decision is audited."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from xray.contracts.intl import IntlMatchListRequest, MatchDecisionIn, MatchDecisionOut, ProductMatchOut
from xray.core.errors import NotFound
from xray.db.schema import intl as t
from xray.modules.audit import service as audit


def _out(m: Any, history: list[Any]) -> ProductMatchOut:
    decisions = [
        MatchDecisionOut(
            decision=h["decision"],
            reason_uz=h["reason_uz"],
            origin=h["origin"],
            decided_by=h["decided_by"],
            at=h["at"],
        )
        for h in history
    ]
    return ProductMatchOut(
        match_id=m["id"],
        source_id=m["source_id"],
        country=m["country"],
        foreign_item=m["foreign_item"],
        foreign_unit=m["foreign_unit"],
        product_id=m["product_id"],
        domestic_dataset_id=m["domestic_dataset_id"],
        domestic_spec_label=m["domestic_spec_label"],
        domestic_price_type=m["domestic_price_type"],
        comparison_unit=m["comparison_unit"],
        basis_uz=m["basis_uz"],
        spec_notes=list(m["spec_notes"]),
        origin=m["origin"],
        definition_sha256=m["definition_sha256"],
        status=decisions[-1].decision,
        history=decisions,
        created_at=m["created_at"],
    )


def _history(conn: Connection, ids: list[UUID]) -> dict[UUID, list[Any]]:
    out: dict[UUID, list[Any]] = {i: [] for i in ids}
    if not ids:
        return out
    rows = conn.execute(
        select(t.match_decisions)
        .where(t.match_decisions.c.match_id.in_(ids))
        .order_by(t.match_decisions.c.at, t.match_decisions.c.id)
    ).mappings()
    for r in rows:
        out[r["match_id"]].append(r)
    return out


def list_matches(conn: Connection, req: IntlMatchListRequest) -> list[ProductMatchOut]:
    q = select(t.product_matches).order_by(t.product_matches.c.product_id, t.product_matches.c.foreign_item)
    if req.product_id:
        q = q.where(t.product_matches.c.product_id == req.product_id)
    if req.source_id:
        q = q.where(t.product_matches.c.source_id == req.source_id)
    rows = list(conn.execute(q).mappings())
    history = _history(conn, [r["id"] for r in rows])
    out = [_out(r, history[r["id"]]) for r in rows if history[r["id"]]]
    return [o for o in out if req.status is None or o.status == req.status]


def get_match(conn: Connection, match_id: UUID) -> ProductMatchOut:
    row = conn.execute(select(t.product_matches).where(t.product_matches.c.id == match_id)).mappings().first()
    history = _history(conn, [match_id])[match_id] if row is not None else []
    if row is None or not history:  # a definition is always stored with its first decision
        raise NotFound("Moslashtirish topilmadi.")
    return _out(row, history)


def decide(
    conn: Connection, match_id: UUID, body: MatchDecisionIn, *, actor_id: UUID, username: str, ip: str | None
) -> ProductMatchOut:
    before = get_match(conn, match_id)
    conn.execute(
        t.match_decisions.insert().values(
            match_id=match_id,
            decision=body.decision,
            reason_uz=body.reason_uz,
            origin="analyst",
            decided_by=actor_id,
        )
    )
    audit.record(
        conn,
        action="intl.match_decision",
        actor_id=str(actor_id),
        actor_username=username,
        ip=ip,
        resource_type="intl_product_match",
        resource_id=str(match_id),
        details={"from": before.status, "to": body.decision, "reason": body.reason_uz},
    )
    return get_match(conn, match_id)

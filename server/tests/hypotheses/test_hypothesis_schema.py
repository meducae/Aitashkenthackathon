"""Schema hyp (migration 0009): every table is append-only except evidence_requests, whose review status changes with
its history in evidence_request_events."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text

from xray.db.schema import hyp


def _triggers(engine: Any) -> dict[str, str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT c.relname, t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid"
                " WHERE c.relnamespace = 'hyp'::regnamespace AND NOT t.tgisinternal"
            )
        ).all()
    return {str(r[0]): str(r[1]) for r in rows}


def test_every_hyp_table_but_requests_is_append_only(engine: Any) -> None:
    triggers = _triggers(engine)
    expected = {t.split(".")[1]: f"hyp_{t.split('.')[1]}_append_only" for t in hyp.APPEND_ONLY}
    assert triggers == expected
    assert "evidence_requests" not in triggers
    assert len(expected) == 16


def test_an_update_or_delete_is_rejected(engine: Any) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO hyp.hypothesis_definitions (hypothesis_id, family) VALUES ('H99', 'schema-test')"
            )
        )
    with pytest.raises(Exception, match="append-only"), engine.begin() as conn:
        conn.execute(text("UPDATE hyp.hypothesis_definitions SET family = 'x' WHERE hypothesis_id = 'H99'"))
    with pytest.raises(Exception, match="append-only"), engine.begin() as conn:
        conn.execute(text("DELETE FROM hyp.hypothesis_definitions WHERE hypothesis_id = 'H99'"))


def test_identifiers_are_checked(engine: Any) -> None:
    with pytest.raises(Exception, match="ck_hypothesis_definitions_hypothesis_id"), engine.begin() as conn:
        conn.execute(
            text("INSERT INTO hyp.hypothesis_definitions (hypothesis_id, family) VALUES ('X1', 'f')")
        )

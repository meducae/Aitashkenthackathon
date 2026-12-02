"""Registry seeding (insert-only, refused on drift) and the ownership links a run freezes (known by the end of the
as-of day in Tashkent, not retracted by then, valid in the event's period)."""

from __future__ import annotations

import secrets
from datetime import date, datetime
from typing import Any

import pytest
from sqlalchemy import func, insert, select

from xray.core.ids import uuid7
from xray.core.timeutil import TASHKENT
from xray.db.schema import hyp, iam, ref
from xray.modules.hypotheses import service, store
from xray.modules.hypotheses.registry import Registry, load_registry


def _with_version(registry: Registry, hypothesis_id: str, **update: Any) -> Registry:
    d = registry.definitions[hypothesis_id]
    versions = [v.model_copy(update=update) for v in d.versions]
    return Registry(
        definitions={**registry.definitions, hypothesis_id: d.model_copy(update={"versions": versions})}
    )


def test_seeding_is_idempotent_and_refuses_drift(engine: Any) -> None:
    registry = load_registry()
    with engine.begin() as conn:
        store.seed_registry(conn, registry)
        store.seed_registry(conn, registry)
        count = conn.execute(select(func.count()).select_from(hyp.hypothesis_versions)).scalar_one()
    assert count >= sum(len(d.versions) for d in registry.definitions.values())
    with pytest.raises(store.RegistryMismatch, match="H08 1.0.0"), engine.begin() as conn:
        store.seed_registry(conn, _with_version(registry, "H08", content_sha256="0" * 64))
    with pytest.raises(store.RegistryMismatch, match="code 1.0.0"), engine.begin() as conn:
        store.seed_registry(conn, _with_version(registry, "H08", method_version="9.9.9"))


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2025, 1, day, hour, minute, tzinfo=TASHKENT)


def test_frozen_links_are_those_known_by_the_end_of_the_as_of_day(engine: Any, users: Any) -> None:
    username = users.create(["data_operator"])
    tag = secrets.token_hex(3)
    with engine.begin() as conn:
        user_id = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one()

        def entity(n: int) -> Any:
            return conn.execute(
                insert(ref.legal_entities)
                .values(id=uuid7(), tin=f"9{tag}{n:02d}", name=f"E{n}", source_dataset="test")
                .returning(ref.legal_entities.c.id)
            ).scalar_one()

        def link(n: int, created: datetime, retracted: datetime | None = None, **valid: date) -> None:
            conn.execute(
                insert(ref.ownership_links).values(
                    id=uuid7(),
                    parent_entity_id=entity(2 * n),
                    child_entity_id=entity(2 * n + 1),
                    kind="branch_of",
                    evidence="test",
                    source="analyst_documented",
                    created_by=user_id,
                    created_at=created,
                    retracted_at=retracted,
                    retracted_by=user_id if retracted else None,
                    **valid,
                )
            )

        link(1, _at(10, 23, 59))  # known by the end of 10 January
        link(2, _at(11, 0, 1))  # entered after it
        link(3, _at(1, 9), retracted=_at(10, 23))  # retracted by then
        link(4, _at(1, 9), retracted=_at(11, 1))  # retracted later: still known on the 10th
        link(5, _at(1, 9), valid_to=date(2024, 12, 31))  # ended before the period
        found = service.frozen_links(conn, date(2025, 1, 10), date(2025, 1, 1), date(2025, 1, 31))
    mine = sorted(p for p, _, _ in found if p.startswith(f"9{tag}"))
    assert mine == [f"9{tag}02", f"9{tag}08"]

"""Decision 53: sample cases on the synthetic registry sample, marked demo, set only by the seed."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from xray.contracts.investigations import CaseCreate
from xray.core.errors import Forbidden, NotFound
from xray.core.ids import uuid7
from xray.db.schema import ana, iam, inv
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations import api, service
from xray.modules.investigations.service import DEMO_DATASET
from xray.modules.surveillance.rules import METHOD_ID

BASE = "/api/v1"


def _actor(engine, users, roles: list[str]) -> api.Actor:  # type: ignore[no-untyped-def]
    username = users.create(roles)
    with engine.connect() as conn:
        uid = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one()
    return api.Actor(user_id=uid, username=username, permissions=permissions_for(roles))


OLD_SNAPSHOT = "snp_demo_test_old"


def _run(  # type: ignore[no-untyped-def]
    engine,
    snapshot: str,
    signals: list[dict[str, Any]],
    *,
    status: str = "succeeded",
    method_id: str = METHOD_ID,
) -> list[str]:
    """One stored run of the registry sample with these signals, in rank order (test data); their ids."""
    ids: list[str] = []
    with engine.begin() as conn:
        run_id = uuid7()
        conn.execute(
            ana.screening_runs.insert().values(
                id=run_id,
                snapshot_id=snapshot,
                method_id=method_id,
                method_version="test",
                dataset_id=DEMO_DATASET,
                params={},
                status=status,
            )
        )
        for rank, s in enumerate(signals):
            sid = uuid7()
            ids.append(str(sid))
            conn.execute(
                ana.signals.insert().values(
                    id=sid,
                    run_id=run_id,
                    signal_key=f"demo-test|{sid}",
                    kind=s.get("kind", "sudden_price_increase"),
                    dataset_id=DEMO_DATASET,
                    provenance=s.get("provenance", "synthetic_evaluation"),
                    product_key=s["product"],
                    region_id=None,
                    period_start=date(2024, 3, 4),
                    period_end=date(2024, 3, 8),
                    title=f"{s['entity']} {s.get('kind', 'sudden_price_increase')}",
                    metrics={"observed": {}, "threshold": {}},
                    entities=[{"entity_id": s["entity"], "entity_label": s["entity"], "role": "subject"}],
                    priority_tier="medium",
                    priority_rank=rank + 1,
                    priority_components={},
                    reliability={},
                    alternatives=[],
                    evidence_refs={"observation_ids": []},
                )
            )
    return ids


@pytest.fixture()
def clean_demo(engine):  # type: ignore[no-untyped-def]
    """The seed is idempotent per dataset, so each test starts without demo cases of the registry sample."""
    with engine.begin() as conn:
        conn.execute(update(inv.cases).where(inv.cases.c.demo).values(demo=False))
    yield


def test_the_seed_makes_one_case_per_subject_marked_demo_and_only_once(  # type: ignore[no-untyped-def]
    engine, users, client, inv_snapshot, clean_demo
) -> None:
    good = _run(
        engine,
        inv_snapshot,
        [
            {
                "product": "sugar~t",
                "entity": "S-000",
                "provenance": "observed_public",
            },  # another class: never
            {"product": "sugar~t", "entity": "S-009"},  # already in an open case (below): left out
            {"product": "sugar~t", "entity": "S-001"},
            {"product": "sugar~t", "entity": "S-002"},
            {
                "product": "sugar~t",
                "entity": "S-001",
                "kind": "insufficient_data",
            },  # a data issue: never in a case
            {"product": "sugar~t", "entity": "S-001", "kind": "persistent_price_increase"},
            {"product": "flour~t", "entity": "S-003"},  # a third subject: count is 2
        ],
    )
    analyst = _actor(engine, users, ["analyst"])
    with engine.begin() as conn:
        api.create_case(
            conn, analyst, CaseCreate(title="Oddiy tekshiruv", summary="Sinov.", signal_ids=[good[1]])
        )
    # later runs the seed must not take: a failed one, another method's, one on a snapshot that is not current
    _run(engine, inv_snapshot, [{"product": "sugar~t", "entity": "DECOY-FAILED"}], status="failed")
    _run(engine, inv_snapshot, [{"product": "sugar~t", "entity": "DECOY-METHOD"}], method_id="another_method")
    with engine.begin() as conn:
        conn.execute(
            insert(ana.snapshots)
            .values(id=OLD_SNAPSHOT, status="ready", code_version="test", inputs={}, is_current=False)
            .on_conflict_do_nothing()
        )
    _run(engine, OLD_SNAPSHOT, [{"product": "sugar~t", "entity": "DECOY-OLD"}])
    with engine.begin() as conn:
        made = api.seed_demo_cases(conn, analyst)
    assert [(c.demo, c.title, sorted(s.title for s in c.signals)) for c in made] == [
        (
            True,
            "Namuna: S-001 sudden_price_increase",
            ["S-001 persistent_price_increase", "S-001 sudden_price_increase"],
        ),
        (True, "Namuna: S-002 sudden_price_increase", ["S-002 sudden_price_increase"]),
    ]
    assert {tuple(c.data_classes) for c in made} == {("synthetic_evaluation",)}
    with engine.connect() as conn:  # the class is fixed on the case itself, not only taken from its signals
        assert {api.require_case(conn, analyst, UUID(c.id), "read")["data_class"] for c in made} == {
            "synthetic_evaluation"
        }
    assert all("chakana narx emas" in c.summary for c in made)
    with engine.begin() as conn:
        assert api.seed_demo_cases(conn, analyst) == []  # idempotent
    # the flag reaches the queue and the case file
    users.login(client, ["reviewer"])  # reads every case
    listed = {c["id"]: c["demo"] for c in client.get(f"{BASE}/cases", params={"q": "Namuna"}).json()["items"]}
    assert {i for i, demo in listed.items() if demo} == {c.id for c in made}
    assert client.get(f"{BASE}/cases/{made[0].id}").json()["demo"] is True
    # and the row other modules read through require_case
    with engine.connect() as conn:
        assert api.require_case(conn, analyst, UUID(made[0].id), "read")["demo"] is True


def test_no_request_can_mark_a_case_demo(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.post(
        f"{BASE}/cases",
        json={"title": "Oddiy tekshiruv", "summary": "Sinov.", "signal_ids": [make_signal()], "demo": True},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["demo"] is False


def test_the_seed_needs_create_rights_and_a_run(engine, users, inv_snapshot, clean_demo) -> None:  # type: ignore[no-untyped-def]
    with engine.begin() as conn, pytest.raises(Forbidden):
        api.seed_demo_cases(conn, _actor(engine, users, ["data_operator"]))  # no cases.create
    with engine.begin() as conn, pytest.raises(NotFound) as e:
        service.seed_demo_cases(conn, _actor(engine, users, ["analyst"]), dataset_id="no_run_dataset")
    assert e.value.code == "no_surveillance_run"

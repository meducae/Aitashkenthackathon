"""GET /analysis/synchronization against PostgreSQL: current-snapshot resolution, permissions and validation."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from xray.db.schema import ana
from xray.warehouse.access import invalidate_cache
from xray.warehouse.testing import CEMENT, DATASET, TRUTH, build_fixture_snapshot

SNAPSHOT_ID = "snp_signals_fixture"
URL = "/api/v1/analysis/synchronization"


@pytest.fixture(scope="module")
def current_fixture_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    """Registers a fixture snapshot as the current ready snapshot (ana.snapshots) for this module.

    It is its own file: the API opens snapshots with the server's DuckDB configuration, and DuckDB refuses a second
    connection to the same file with another configuration in one process."""
    signals_snapshot = tmp_path_factory.mktemp("signals_api") / "fixture.duckdb"
    build_fixture_snapshot(signals_snapshot)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(signals_snapshot),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(signals_snapshot), "is_current": True},
            )
        )
    invalidate_cache()
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


def test_analyst_gets_the_sync_events(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(URL, params={"dataset_id": DATASET, "product_key": [CEMENT]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_fixture_snapshot
    assert body["context"]["dataset_label"] == "Sun’iy sinov ma’lumoti"
    table = body["tables"][0]
    names = [c["name"] for c in table["columns"]]
    events = [dict(zip(names, r, strict=True)) for r in table["rows"]]
    week40 = [e for e in events if e["week"] == TRUTH.group_weeks[0].isoformat()]
    assert len(week40) == 1 and week40[0]["classification"] == "group_specific"
    assert week40[0]["group_members"] == ",".join(TRUTH.group_sellers)
    facts = {f["name"]: f["value"] for f in body["facts"]}
    assert facts["independence_status"] == "not_verified"  # ref.ownership_links is empty
    assert body["quality"]["warnings"] == []


def test_without_signals_read_is_forbidden(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["admin"])  # market.read but not signals.read
    resp = client.get(URL, params={"dataset_id": DATASET})
    assert resp.status_code == 403 and resp.json()["code"] == "permission_denied"


def test_invalid_and_unknown_input_is_422(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    assert client.get(URL, params={"dataset_id": DATASET, "min_group": 1}).status_code == 422
    assert client.get(URL, params={"dataset_id": DATASET, "unexpected": "x"}).status_code == 422
    unknown = client.get(URL, params={"dataset_id": "no_such_dataset"})
    assert unknown.status_code == 422 and unknown.json()["code"] == "unknown_dataset"


@pytest.mark.parametrize(
    ("path", "params", "table_name"),
    [
        ("/api/v1/analysis/residual-correlation", {"permutations": 99}, "pairs"),
        ("/api/v1/analysis/parallel-movements", {"repeat_window_weeks": 8}, "episodes"),
    ],
)
def test_residual_and_parallel_routes(
    client, users, current_fixture_snapshot: str, path, params, table_name
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params={"dataset_id": DATASET, "product_key": [CEMENT], **params})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_fixture_snapshot
    assert body["context"]["provenance"] == "synthetic_evaluation"
    assert body["tables"][0]["name"] == table_name and body["tables"][0]["rows"]
    assert not any(c["name"].startswith("_") for t in body["tables"] for c in t["columns"])
    assert client.get(path, params={"dataset_id": DATASET, "unexpected": "x"}).status_code == 422
    users.login(client, ["admin"])  # market.read but not signals.read
    assert client.get(path, params={"dataset_id": DATASET}).status_code == 403


def _drain(engine, kind: str) -> list[str]:  # type: ignore[no-untyped-def]
    from xray.modules.ops import jobs

    outcomes = []
    while (row := jobs.claim(engine, [kind])) is not None:
        outcomes.append(jobs.run_one(engine, row))
    return outcomes


def test_screening_run_signals_and_triage(client, users, engine, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])  # signals.read and signals.triage, not screening.run
    assert client.post("/api/v1/screening/runs", json={"dataset_id": DATASET}).status_code == 403
    users.login(client, ["data_operator"])
    resp = client.post("/api/v1/screening/runs", json={"dataset_id": DATASET})
    assert resp.status_code == 202, resp.text
    ref = resp.json()
    assert _drain(engine, "screening.run") == ["succeeded"]
    run = client.get(f"/api/v1/screening/runs/{ref['run_id']}").json()
    assert run["status"] == "succeeded" and run["snapshot_id"] == current_fixture_snapshot
    assert run["stats"]["by_kind"]["group_sync"] == 2 and run["params"]["versions"]["group_sync"]

    users.login(client, ["analyst"])
    page = client.get("/api/v1/signals", params={"dataset_id": DATASET}).json()
    assert page["total"] == run["stats"]["signals"] and page["items"]
    first = page["items"][0]
    assert (
        first["priority_rank"] == 1
        and first["provenance"] == "synthetic_evaluation"
        and first["status"] == "new"
    )
    assert first["note_uz"] and "ehtimol emas" in first["priority_components"]["note_uz"]
    jumps = client.get("/api/v1/signals", params={"dataset_id": DATASET, "kind": ["single_jump"]}).json()[
        "items"
    ]
    assert [j["selected_date"] for j in jumps] == [TRUTH.single_jump_week.isoformat()]

    detail = client.get(f"/api/v1/signals/{first['id']}").json()
    assert detail["evidence_refs"]["observation_count"] >= len(detail["evidence_refs"]["observation_ids"])
    bad = client.post(f"/api/v1/signals/{first['id']}/triage", json={"status": "dismissed"})
    assert bad.status_code == 422  # a reason is required to dismiss
    ok = client.post(
        f"/api/v1/signals/{first['id']}/triage", json={"status": "dismissed", "reason": "Mavsumiy"}
    )
    assert ok.status_code == 200 and ok.json()["status"] == "dismissed"
    dismissed = client.get("/api/v1/signals", params={"dataset_id": DATASET, "status": ["dismissed"]}).json()
    assert [s["id"] for s in dismissed["items"]] == [first["id"]]

    # a later run keeps the triage state through the stable signal key
    users.login(client, ["data_operator"])
    client.post("/api/v1/screening/runs", json={"dataset_id": DATASET, "screens": ["group_sync"]})
    assert _drain(engine, "screening.run") == ["succeeded"]
    users.login(client, ["analyst"])
    latest = client.get("/api/v1/signals", params={"dataset_id": DATASET}).json()["items"]
    assert {s["kind"] for s in latest} == {"group_sync"}
    if first["kind"] == "group_sync":
        assert next(s for s in latest if s["signal_key"] == first["signal_key"])["status"] == "dismissed"

    users.login(client, ["auditor"])
    assert client.get("/api/v1/signals", params={"dataset_id": DATASET}).status_code == 200
    assert (
        client.post(f"/api/v1/signals/{first['id']}/triage", json={"status": "reviewing"}).status_code == 403
    )
    users.login(client, ["admin"])
    assert client.get("/api/v1/signals").status_code == 403


def test_case_state_writer_and_the_open_case_guard(
    client, users, engine, current_fixture_snapshot: str
) -> None:  # type: ignore[no-untyped-def]
    from uuid import uuid4

    from sqlalchemy import select

    from xray.db.schema import iam, inv
    from xray.modules.screening.signals.store import set_case_state

    users.login(client, ["data_operator"])
    client.post("/api/v1/screening/runs", json={"dataset_id": DATASET, "screens": ["group_sync"]})
    assert _drain(engine, "screening.run") == ["succeeded"]
    name = users.create(["investigator"])
    users.login(client, ["analyst"])
    first = client.get("/api/v1/signals", params={"dataset_id": DATASET}).json()["items"][0]
    case_id = uuid4()
    with engine.begin() as conn:
        uid = conn.execute(select(iam.users.c.id).where(iam.users.c.username == name)).scalar_one()
        conn.execute(
            inv.cases.insert().values(
                id=case_id,
                number=f"TK-T-{case_id.hex[:6]}",
                title="t",
                summary="s",
                status="open",
                priority="medium",
                created_by=uid,
            )
        )
        set_case_state(
            conn,
            [first["signal_key"], first["signal_key"]],
            status="reviewing",
            case_id=case_id,
            user_id=uid,
            reason=None,
        )
    got = client.get(f"/api/v1/signals/{first['id']}").json()
    assert got["status"] == "reviewing" and got["case_id"] == str(case_id)
    blocked = client.post(
        f"/api/v1/signals/{first['id']}/triage", json={"status": "dismissed", "reason": "x"}
    )
    assert blocked.status_code == 409 and "signal_under_open_case" in blocked.text

    with engine.begin() as conn:
        with pytest.raises(ValueError):  # dismissing through a case also needs a reason
            set_case_state(
                conn, [first["signal_key"]], status="dismissed", case_id=case_id, user_id=uid, reason=" "
            )
        conn.execute(inv.cases.update().where(inv.cases.c.id == case_id).values(status="closed_no_action"))
        set_case_state(
            conn,
            [first["signal_key"]],
            status="dismissed",
            case_id=case_id,
            user_id=uid,
            reason="Ish yopildi: chora ko‘rilmadi",
        )
    closed = client.get(f"/api/v1/signals/{first['id']}").json()
    assert closed["status"] == "dismissed" and closed["case_id"] == str(case_id)  # the deciding case stays
    reopened = client.post(f"/api/v1/signals/{first['id']}/triage", json={"status": "reviewing"})
    assert reopened.status_code == 200 and reopened.json()["case_id"] == str(case_id)


def test_triage_and_case_state_take_the_signal_lock(
    client, users, engine, current_fixture_snapshot: str
) -> None:  # type: ignore[no-untyped-def]
    """Two connections: whichever writer holds a signal key's lock first, the other waits for its commit, so a
    triage never overwrites the state of a case that attached the signal concurrently. No timing: the test commits
    only once PostgreSQL reports the other backend waiting on the advisory lock (pg_locks), so a slow machine waits
    longer instead of failing."""
    import threading
    import time
    from uuid import UUID, uuid4

    from sqlalchemy import select, text

    from xray.core.errors import Conflict
    from xray.db.schema import iam, inv
    from xray.modules.screening.signals import store

    users.login(client, ["data_operator"])
    client.post("/api/v1/screening/runs", json={"dataset_id": DATASET})  # every screen: enough signals
    assert _drain(engine, "screening.run") == ["succeeded"]
    name = users.create(["investigator"])
    users.login(client, ["analyst"])
    items = client.get("/api/v1/signals", params={"dataset_id": DATASET, "limit": 200}).json()["items"]
    free = [i for i in items if i["case_id"] is None and i["status"] == "new"]
    assert len(free) >= 2
    first, second = free[0], free[1]
    with engine.begin() as conn:
        uid = conn.execute(select(iam.users.c.id).where(iam.users.c.username == name)).scalar_one()

    def new_case(conn) -> UUID:  # type: ignore[no-untyped-def]
        case_id = uuid4()
        conn.execute(
            inv.cases.insert().values(
                id=case_id,
                number=f"TK-L-{case_id.hex[:6]}",
                title="t",
                summary="s",
                status="open",
                priority="medium",
                created_by=uid,
            )
        )
        return case_id

    def in_thread(fn) -> tuple[threading.Thread, dict]:  # type: ignore[no-untyped-def]
        out: dict = {}
        started = threading.Event()

        def body() -> None:
            try:
                with engine.begin() as conn:
                    out["pid"] = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
                    started.set()
                    try:
                        fn(conn)
                        out["outcome"] = "written"
                    except Conflict as exc:
                        out["outcome"] = exc.code
            except Exception as exc:  # reported by the assertions below, never a silent thread death
                out["error"] = repr(exc)
            finally:
                started.set()

        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        assert started.wait(timeout=120), "the writer thread did not start"
        return thread, out

    def wait_for_advisory_wait(thread, out: dict) -> None:  # type: ignore[no-untyped-def]
        """Block until the thread's backend waits on an advisory lock (the barrier), or fail with what it did."""
        deadline = time.monotonic() + 120
        with engine.connect() as probe:
            while time.monotonic() < deadline:
                assert "error" not in out and "outcome" not in out, out  # it must not get past the lock
                waiting = probe.execute(
                    text(
                        "SELECT count(*) FROM pg_locks WHERE pid = :pid AND locktype = 'advisory' AND NOT granted"
                    ),
                    {"pid": out["pid"]},
                ).scalar_one()
                if waiting:
                    assert thread.is_alive()
                    return
                time.sleep(0.02)
        raise AssertionError(f"backend {out.get('pid')} never waited on the signal key's lock: {out}")

    # 1. a case attach holds the lock; a triage started meanwhile waits, then sees the open case and is refused
    with engine.connect() as attach:
        tx = attach.begin()
        case_a = new_case(attach)
        store.set_case_state(
            attach, [first["signal_key"]], status="reviewing", case_id=case_a, user_id=uid, reason=None
        )
        req = store.TriageRequest(status="dismissed", reason="x")
        thread, out = in_thread(lambda c: store.triage(c, UUID(first["id"]), req, uid))
        wait_for_advisory_wait(thread, out)  # waiting on the signal key's lock
        tx.commit()
    thread.join(timeout=120)
    assert not thread.is_alive() and out.get("outcome") == "signal_under_open_case", out
    state = client.get(f"/api/v1/signals/{first['id']}").json()
    assert state["status"] == "reviewing" and state["case_id"] == str(case_a)

    # 2. a triage holds the lock; a case attach started meanwhile waits, then writes the case's state over it
    with engine.connect() as triaging:
        tx = triaging.begin()
        store.triage(triaging, UUID(second["id"]), store.TriageRequest(status="reviewing"), uid)
        with engine.begin() as conn:
            case_b = new_case(conn)
        thread, out = in_thread(
            lambda c: store.set_case_state(
                c, [second["signal_key"]], status="escalated", case_id=case_b, user_id=uid, reason="ish"
            )
        )
        wait_for_advisory_wait(thread, out)  # set_case_state takes the lock itself
        tx.commit()
    thread.join(timeout=120)
    assert not thread.is_alive() and out.get("outcome") == "written", out
    state = client.get(f"/api/v1/signals/{second['id']}").json()
    assert state["status"] == "escalated" and state["case_id"] == str(case_b)

"""Hypotheses REST end to end on a registered scenario snapshot: events, runs (synchronous and the job), the matrix and
its reads, evidence requests with their review history, analyst records, recalculation and reviews. Runs are stored
exactly as computed: a second run of the same inputs has the same result hashes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import insert, select, text, update

import xray.modules.hypotheses.jobs  # noqa: F401  (registers the job handler)
from xray.db.schema import ana, hyp
from xray.modules.hypotheses.service import JOB_KIND, MAX_ACTIVE_JOBS
from xray.modules.hypotheses.testing import EVENTS, build_hypothesis_world
from xray.modules.ops import jobs
from xray.warehouse.access import invalidate_cache

BASE = "/api/v1"
SNAPSHOT_ID = "snp_hypotheses_api"
SPEC = EVENTS["idiosyncratic"]


@pytest.fixture(scope="module")
def hyp_snapshot(engine: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    path: Path = tmp_path_factory.mktemp("hyp_api") / "world.duckdb"
    build_hypothesis_world(path)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(
            insert(ana.snapshots).values(
                id=SNAPSHOT_ID,
                status="ready",
                code_version="test",
                inputs={"fixture": "hypotheses"},
                path=str(path),
                is_current=True,
            )
        )
    invalidate_cache()
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


def _source(**overrides: Any) -> dict[str, Any]:
    body = {
        "origin": "analyst_interval",
        "dataset_id": "hyp_world",
        "product_key": SPEC.product_key,
        "price_type": SPEC.price_type,
        "entity_ids": list(SPEC.entity_ids),
        "observation_start": SPEC.start.isoformat(),
        "observation_end": SPEC.end.isoformat(),
        "mode": "synthetic_evaluation",
    }
    return {**body, **overrides}


def _case(client: Any, data_class: str = "synthetic_evaluation") -> str:
    resp = client.post(
        f"{BASE}/cases", json={"title": "Gipoteza sinovi", "summary": "API sinovi.", "data_class": data_class}
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _event(client: Any, case_id: str) -> dict[str, Any]:
    resp = client.post(f"{BASE}/cases/{case_id}/market-events", json=_source())
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def _evaluate(client: Any, case_id: str, event_id: str, **body: Any) -> Any:
    return client.post(f"{BASE}/cases/{case_id}/hypotheses/evaluate", json={"event_id": event_id, **body})


def test_an_event_is_evaluated_stored_and_read_back(
    client: Any, users: Any, engine: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    preview = client.post(f"{BASE}/market-events/normalize", json=_source())
    assert preview.status_code == 200, preview.text
    assert (
        client.get(f"{BASE}/cases/{case_id}/market-events").json()["total"] == 0
    )  # a preview stores nothing
    event = _event(client, case_id)
    assert event["source_observation_set_sha256"] == preview.json()["source_observation_set_sha256"]
    assert event["created_by"]["username"] and event["snapshot_id"] == hyp_snapshot

    first = _evaluate(client, case_id, event["event_id"])
    assert first.status_code == 201, first.text
    run = first.json()
    assert run["trigger"] == "initial" and run["status"] == "succeeded" and run["snapshot_id"] == hyp_snapshot
    assert len(run["evaluations"]) == 14
    assert not [e["hypothesis_id"] for e in run["evaluations"] if e["evaluation_status"] == "FAILED"]
    assert run["source_dataset_versions"][0]["dataset_id"] == "hyp_world"
    assert run["source_dataset_versions"][0]["source_files"]

    second = _evaluate(client, case_id, event["event_id"]).json()
    assert {e["hypothesis_id"]: e["result_sha256"] for e in second["evaluations"]} == {
        e["hypothesis_id"]: e["result_sha256"] for e in run["evaluations"]
    }
    with engine.connect() as conn:
        stored = dict(
            conn.execute(
                select(
                    hyp.hypothesis_evaluations.c.hypothesis_id, hyp.hypothesis_evaluations.c.result_sha256
                ).where(hyp.hypothesis_evaluations.c.run_id == run["run_id"])
            )
            .tuples()
            .all()
        )
    assert stored == {e["hypothesis_id"]: e["result_sha256"] for e in run["evaluations"]}

    matrix = client.get(f"{BASE}/cases/{case_id}/hypotheses").json()
    assert matrix["run"]["run_id"] == second["run_id"] and len(matrix["rows"]) == 14
    assert matrix["event"]["event_id"] == event["event_id"] and matrix["note_uz"]
    assert {r["family"] for r in matrix["rows"]} and all(
        r["data_origin"] == "synthetic_evaluation" for r in matrix["rows"]
    )
    older = client.get(f"{BASE}/cases/{case_id}/hypotheses", params={"run_id": run["run_id"]}).json()
    assert older["run"]["run_id"] == run["run_id"]

    runs = client.get(f"{BASE}/cases/{case_id}/hypothesis-runs").json()
    assert [r["run_id"] for r in runs["items"]] == [second["run_id"], run["run_id"]] and runs["total"] == 2

    h12 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H12")
    one = client.get(f"{BASE}/hypothesis-evaluations/{h12['evaluation_id']}").json()
    assert one["result_sha256"] == h12["result_sha256"] and one["reviews"] == []
    history = client.get(f"{BASE}/cases/{case_id}/hypotheses/H12").json()
    assert history["total"] == 2 and history["items"][0]["run_id"] == second["run_id"]

    graph = client.get(f"{BASE}/cases/{case_id}/evidence-graph", params={"run_id": run["run_id"]}).json()
    assert graph["nodes"] and graph["relationships"] and graph["evidence"]
    h11 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H11")
    sub = client.get(f"{BASE}/hypothesis-evaluations/{h11['evaluation_id']}/evidence").json()
    assert sub["relationships"] and all(r["hypothesis_id"] == "H11" for r in sub["relationships"])
    assert {e["evidence_id"] for e in sub["evidence"]} <= {e["evidence_id"] for e in graph["evidence"]}

    actions = client.get(
        f"{BASE}/cases/{case_id}/recommended-actions", params={"run_id": run["run_id"]}
    ).json()
    ranks = [r["priority_rank"] for r in actions["evidence_requests"]]
    assert ranks and ranks == list(range(1, len(ranks) + 1))
    assert all(
        r["review_status"] == "proposed" and len(r["history"]) == 1 for r in actions["evidence_requests"]
    )
    assert set(h12["recommended_evidence_requests"]) <= {
        r["request_id"] for r in actions["evidence_requests"]
    }
    missing = client.get(f"{BASE}/cases/{case_id}/missing-evidence").json()
    assert all(r["current_availability"] != "available_in_snapshot" for r in missing)

    report = client.get(f"{BASE}/cases/{case_id}/hypotheses/report").json()
    assert report["run"]["run_id"] == second["run_id"] and len(report["matrix"]) == 14
    assert report["data_classes"] == ["synthetic_evaluation"]
    assert (
        report["limitations_uz"][0].startswith("Ma’lumot: tashkilotchi registri") and report["disclaimer_uz"]
    )

    with engine.connect() as conn:
        kinds = list(
            conn.execute(
                text(
                    "SELECT type FROM inv.case_events WHERE case_id = :c AND type LIKE 'hypothesis.%' ORDER BY id"
                ),
                {"c": case_id},
            ).scalars()
        )
    assert kinds == ["hypothesis.event_created", "hypothesis.run_completed", "hypothesis.run_completed"]


def test_as_of_cannot_precede_the_event_or_lie_in_the_future(
    client: Any, users: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    early = _evaluate(client, case_id, event["event_id"], as_of=SPEC.end.isoformat())
    assert early.status_code == 422 and early.json()["code"] == "invalid_as_of"
    future = _evaluate(client, case_id, event["event_id"], as_of="2099-01-01")
    assert future.status_code == 422 and future.json()["code"] == "invalid_as_of"
    late = _evaluate(client, case_id, event["event_id"], as_of=(SPEC.end + timedelta(days=60)).isoformat())
    assert late.status_code == 201 and late.json()["as_of"] == (SPEC.end + timedelta(days=60)).isoformat()


def test_classes_and_access_are_enforced(client: Any, users: Any, hyp_snapshot: str) -> None:
    users.login(client, ["analyst"])
    observed = _case(client, "observed_public")
    mixed = client.post(f"{BASE}/cases/{observed}/market-events", json=_source())
    assert mixed.status_code == 422 and mixed.json()["code"] == "mixed_data_class"
    case_id = _case(client)
    event = _event(client, case_id)
    users.login(client, ["analyst"])  # another analyst, not a member
    assert client.get(f"{BASE}/cases/{case_id}/hypotheses").json()["code"] == "case_not_found"
    assert _evaluate(client, case_id, event["event_id"]).json()["code"] == "case_not_found"
    users.login(client, ["admin"])  # no cases.read
    assert client.get(f"{BASE}/cases/{case_id}/hypotheses").status_code == 403
    users.login(client, ["auditor"])  # cases.read_all, no cases.edit
    matrix = client.get(f"{BASE}/cases/{case_id}/hypotheses")
    assert matrix.status_code == 200 and matrix.json()["run"] is None and matrix.json()["rows"] == []
    assert _evaluate(client, case_id, event["event_id"]).status_code == 403


def test_registry_is_served_and_unknown_ids_are_404(client: Any, users: Any) -> None:
    users.login(client, ["analyst"])
    registry = client.get(f"{BASE}/hypotheses/registry").json()
    assert [d["hypothesis_id"] for d in registry][:2] == ["H14", "H07"] and len(registry) == 14
    assert client.get(f"{BASE}/hypotheses/registry/H99").json()["code"] == "hypothesis_not_found"


def test_records_requests_recalculation_and_reviews(client: Any, users: Any, hyp_snapshot: str) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"]).json()
    h12 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H12")
    assert h12["evaluation_status"] == "INSUFFICIENT_DATA"
    request_id = h12["recommended_evidence_requests"][0]

    asked = client.post(
        f"{BASE}/evidence-requests/{request_id}/review", json={"to": "requested", "note": "So‘raldi."}
    )
    assert asked.status_code == 200, asked.text
    assert [(h["from_status"], h["to_status"]) for h in asked.json()["history"]] == [
        (None, "proposed"),
        ("proposed", "requested"),
    ]
    wrong = client.post(f"{BASE}/evidence-requests/{request_id}/review", json={"to": "accepted"})
    assert wrong.status_code == 409 and wrong.json()["code"] == "invalid_request_transition"

    cost = {
        "kind": "cost",
        "entity_id": SPEC.entity_ids[0],
        "product_key": SPEC.product_key,
        "cost_item": "procurement",
        "period_start": (SPEC.start - timedelta(days=28)).isoformat(),
        "period_end": SPEC.end.isoformat(),
        "change_pct": 9.0,
    }
    record_body = {
        "event_id": event["event_id"],
        "title": "Xarid xarajati hujjati",
        "data_class": "synthetic_evaluation",
        "hypothesis_ids": ["H12"],
        "request_id": request_id,
        "records": [cost],
        "verified": True,
    }
    bad = client.post(
        f"{BASE}/cases/{case_id}/hypothesis-records",
        json={**record_body, "records": [{**cost, "entity_id": "NOPE"}]},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_evidence_record"
    created = client.post(f"{BASE}/cases/{case_id}/hypothesis-records", json=record_body)
    assert created.status_code == 201, created.text
    record = created.json()
    assert (
        record["status"] == "active"
        and record["verified_by"]["username"]
        and len(record["content_sha256"]) == 64
    )
    received = client.get(
        f"{BASE}/cases/{case_id}/recommended-actions", params={"run_id": run["run_id"]}
    ).json()
    request = next(r for r in received["evidence_requests"] if r["request_id"] == request_id)
    assert (
        request["review_status"] == "received"
        and request["history"][-1]["evidence_id"] == record["record_id"]
    )

    stale = client.get(f"{BASE}/cases/{case_id}/hypothesis-runs").json()["items"][0]
    assert stale["run_id"] == run["run_id"] and stale["stale"] and stale["stale_reasons_uz"]

    again = client.post(
        f"{BASE}/cases/{case_id}/hypotheses/recalculate",
        json={"run_id": run["run_id"], "reason": "Hujjat keldi."},
    )
    assert again.status_code == 201, again.text
    new = again.json()
    assert new["trigger"] == "evidence_update" and new["parent_run_id"] == run["run_id"]
    assert new["as_of"] == run["as_of"] and new["analyst_evidence_ids"] == [record["record_id"]]
    assert {e["hypothesis_id"] for e in new["evaluations"]} == {"H12", "H14", "H07"}
    assert set(new["inherited_from"]) == {e["hypothesis_id"] for e in run["evaluations"]} - {
        "H12",
        "H14",
        "H07",
    }
    new_h12 = next(e for e in new["evaluations"] if e["hypothesis_id"] == "H12")
    assert new_h12["evaluation_status"] == "EVALUATED" and new_h12["result_sha256"] != h12["result_sha256"]
    matrix = client.get(f"{BASE}/cases/{case_id}/hypotheses").json()
    assert matrix["run"]["run_id"] == new["run_id"] and len(matrix["rows"]) == 14
    assert (
        client.get(f"{BASE}/hypothesis-evaluations/{h12['evaluation_id']}").json()["result_sha256"]
        == h12["result_sha256"]
    )

    superseded = client.post(
        f"{BASE}/cases/{case_id}/hypotheses/recalculate", json={"run_id": run["run_id"], "reason": "x"}
    )
    assert superseded.status_code == 409 and superseded.json()["code"] == "run_superseded_input"

    reviewed = client.post(
        f"{BASE}/hypothesis-evaluations/{new_h12['evaluation_id']}/review",
        json={"kind": "note", "note": "Tekshirildi."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert (
        reviewed.json()["evidence_assessment"] == new_h12["evidence_assessment"]
        and len(reviewed.json()["reviews"]) == 1
    )

    withdrawn = client.post(
        f"{BASE}/hypothesis-records/{record['record_id']}/withdraw", json={"reason": "Xato hujjat."}
    )
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "withdrawn"
    twice = client.post(f"{BASE}/hypothesis-records/{record['record_id']}/withdraw", json={"reason": "yana"})
    assert twice.status_code == 409 and twice.json()["code"] == "record_withdrawn"
    listed = client.get(f"{BASE}/cases/{case_id}/hypothesis-records").json()
    assert listed["total"] == 1 and listed["items"][0]["withdrawn_reason"] == "Xato hujjat."


def test_background_evaluation_runs_as_a_job_within_limits(
    client: Any, users: Any, engine: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    queued = _evaluate(client, case_id, event["event_id"], background=True, hypothesis_ids=["H11"])
    assert queued.status_code == 202, queued.text
    assert queued.json()["kind"] == JOB_KIND
    for _ in range(MAX_ACTIVE_JOBS - 1):
        assert _evaluate(client, case_id, event["event_id"], background=True).status_code == 202
    limited = _evaluate(client, case_id, event["event_id"], background=True)
    assert limited.status_code == 429 and limited.json()["code"] == "evaluate_limit"
    row = jobs.claim(engine, [JOB_KIND])
    assert row is not None and str(row["id"]) == queued.json()["job_id"]
    assert jobs.run_one(engine, row) == "succeeded"
    runs = client.get(f"{BASE}/cases/{case_id}/hypothesis-runs").json()["items"]
    assert len(runs) == 1 and runs[0]["snapshot_id"] == hyp_snapshot
    with engine.connect() as conn:
        job_id = conn.execute(
            select(hyp.hypothesis_runs.c.job_id).where(hyp.hypothesis_runs.c.id == runs[0]["run_id"])
        ).scalar_one()
    assert str(job_id) == queued.json()["job_id"]

"""Hypotheses REST end to end on a registered scenario snapshot: events, runs (synchronous and the job), the matrix and
its reads, evidence requests with their review history, analyst records, recalculation and reviews. Runs are stored
exactly as computed: a second run of the same inputs has the same result hashes."""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Any
from uuid import UUID

import duckdb
import pytest
from hypothesis_world import EVENTS, build_hypothesis_world
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from test_hypothesis_registry import superseding

import xray.modules.hypotheses.jobs  # noqa: F401  (registers the job handler)
from xray.contracts.hypotheses import (
    AnalystEvidenceCreate,
    EvaluateRequest,
    EventOriginRef,
    EvidenceRequestReview,
    MarketEventSource,
    ModelReference,
    RecalculateRequest,
)
from xray.core.errors import Conflict, NotFound, TooManyRequests, UnprocessableData
from xray.db.schema import ana, hyp, iam, inv, ops
from xray.modules.hypotheses import demo, events, observed, service, sources
from xray.modules.hypotheses.events import ResolvedSource
from xray.modules.hypotheses.observed import NO_FACTORS_UZ, NOT_EVALUATED_AT_FRAME_UZ
from xray.modules.hypotheses.registry import load_from
from xray.modules.hypotheses.service import JOB_KIND, MAX_ACTIVE_JOBS
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations import api as inv_api
from xray.modules.investigations.api import Actor
from xray.modules.ops import jobs
from xray.modules.surveillance import service as surveillance_service
from xray.modules.surveillance.runner import run_datasets
from xray.warehouse.access import invalidate_cache

BASE = "/api/v1"
SNAPSHOT_ID = "snp_hypotheses_api"
SPEC = EVENTS["idiosyncratic"]


@pytest.fixture(scope="module")
def hyp_snapshot(engine: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    path: Path = tmp_path_factory.mktemp("hyp_api") / "world.duckdb"
    build_hypothesis_world(path)
    with (
        engine.begin() as conn
    ):  # another module importing this fixture re-registers its own copy of the world
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = pg_insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": "hypotheses"},
            path=str(path),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id], set_={"path": str(path), "is_current": True}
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
    assert (
        run["demo"] is False and not [e for e in run["evaluations"] if e["demo"]] and event["demo"] is False
    )
    assert not [e["hypothesis_id"] for e in run["evaluations"] if e["evaluation_status"] == "FAILED"]
    assert run["source_dataset_versions"][0]["dataset_id"] == "hyp_world"
    assert run["source_dataset_versions"][0]["source_files"]

    second = _evaluate(client, case_id, event["event_id"]).json()
    assert {e["hypothesis_id"]: e["result_sha256"] for e in second["evaluations"]} == {
        e["hypothesis_id"]: e["result_sha256"] for e in run["evaluations"]
    }
    with engine.connect() as conn:
        E = hyp.hypothesis_evaluations
        stored = {
            r.hypothesis_id: r.result_sha256
            for r in conn.execute(
                select(E.c.hypothesis_id, E.c.result_sha256).where(E.c.run_id == run["run_id"])
            )
        }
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


def test_a_partial_recalculation_shows_what_it_inherited_in_every_view(
    client: Any, users: Any, hyp_snapshot: str
) -> None:
    """Recalculating H14 alone inherits H01 and H12 unchanged. The new run's graph, report, missing evidence and
    actions still hold their evidence, requests and actions, from the run that evaluated them, so every id the
    matrix shows resolves."""
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    parent = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H01", "H12", "H14"]).json()
    recalculated = client.post(
        f"{BASE}/cases/{case_id}/hypotheses/recalculate",
        json={"run_id": parent["run_id"], "hypothesis_ids": ["H14"], "reason": "qisman"},
    )
    assert recalculated.status_code == 201, recalculated.text
    child = recalculated.json()
    assert {"H01", "H12"} <= set(child["inherited_from"]) and "H14" not in child["inherited_from"]

    def views(run_id: str) -> tuple[Any, ...]:
        params = {"run_id": run_id}
        return tuple(
            client.get(f"{BASE}/cases/{case_id}/{path}", params=params).json()
            for path in (
                "hypotheses",
                "evidence-graph",
                "hypotheses/report",
                "missing-evidence",
                "recommended-actions",
            )
        )

    matrix, graph, report, missing, actions = views(child["run_id"])
    p_matrix, _, _, p_missing, p_actions = views(parent["run_id"])
    rows = {r["hypothesis_id"]: r for r in matrix["rows"]}
    assert {"H01", "H12", "H14"} <= set(rows) and rows["H01"]["evaluation_id"] == child["inherited_from"][
        "H01"
    ]

    referenced = {
        i
        for r in matrix["rows"]
        for i in (*r["supporting_evidence_ids"], *r["contradicting_evidence_ids"], *r["shared_evidence_ids"])
    }
    h01 = {*rows["H01"]["supporting_evidence_ids"], *rows["H01"]["contradicting_evidence_ids"]}
    assert h01, "H01 explains the price with evidence of its own"
    assert referenced <= {e["evidence_id"] for e in graph["evidence"]}
    assert referenced <= {e["evidence_id"] for e in report["evidence"]}
    assert {r["run_id"] for r in graph["relationships"] if r["hypothesis_id"] == "H01"} == {parent["run_id"]}
    assert ("hypothesis", "H01") in {(n["ref"]["node_type"], n["ref"]["node_id"]) for n in graph["nodes"]}
    assert len({e["evidence_id"] for e in graph["evidence"]}) == len(
        graph["evidence"]
    )  # merged without repeats

    h12 = next(e for e in parent["evaluations"] if e["hypothesis_id"] == "H12")
    request_id = h12["recommended_evidence_requests"][0]
    then = next(r for r in p_missing if r["request_id"] == request_id)
    now = next(r for r in missing if r["request_id"] == request_id)
    assert now["run_id"] == parent["run_id"] and now["priority_rank"] == then["priority_rank"]
    assert request_id in {r["request_id"] for r in actions["evidence_requests"]}
    assert request_id in {r["request_id"] for r in report["evidence_requests"]}
    p_rows = {r["hypothesis_id"]: r for r in p_matrix["rows"]}
    assert (
        rows["H12"]["next_request_id"] == p_rows["H12"]["next_request_id"] is not None
    )  # ranked in its own run

    inherited_actions = {
        a["action_id"]
        for e in parent["evaluations"]
        if e["hypothesis_id"] in {"H01", "H12"}
        for a in e["recommended_analytical_actions"]
    }
    assert inherited_actions and inherited_actions <= {a["action_id"] for a in actions["analytical_actions"]}
    assert inherited_actions <= {a["action_id"] for a in p_actions["analytical_actions"]}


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
    with engine.begin() as conn:
        job_id = conn.execute(
            select(hyp.hypothesis_runs.c.job_id).where(hyp.hypothesis_runs.c.id == runs[0]["run_id"])
        ).scalar_one()
        result = conn.execute(select(ops.jobs.c.result).where(ops.jobs.c.id == job_id)).scalar_one()
        # the other queued jobs are cancelled, so no later test claims them
        conn.execute(
            update(ops.jobs)
            .where(ops.jobs.c.kind == JOB_KIND, ops.jobs.c.status == "queued")
            .values(status="cancelled")
        )
    assert str(job_id) == queued.json()["job_id"]
    assert result == {"run_id": runs[0]["run_id"], "status": "succeeded"}  # no case id in a job result


# ------------------------------------------------------------------------------------------------ review follow-ups


def _record_body(event_id: str, **overrides: Any) -> dict[str, Any]:
    cost = {
        "kind": "cost",
        "entity_id": SPEC.entity_ids[0],
        "product_key": SPEC.product_key,
        "cost_item": "procurement",
        "period_start": (SPEC.start - timedelta(days=28)).isoformat(),
        "period_end": SPEC.end.isoformat(),
        "change_pct": 9.0,
    }
    return {
        "event_id": event_id,
        "title": "Xarid xarajati hujjati",
        "data_class": "synthetic_evaluation",
        "hypothesis_ids": ["H12"],
        "records": [cost],
        "verified": True,
        **overrides,
    }


def _record(client: Any, case_id: str, event_id: str, **overrides: Any) -> dict[str, Any]:
    resp = client.post(f"{BASE}/cases/{case_id}/hypothesis-records", json=_record_body(event_id, **overrides))
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def test_objects_in_a_case_the_actor_cannot_see_answer_with_their_own_404(
    client: Any, users: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H12"]).json()
    h12 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H12")
    record = _record(client, case_id, event["event_id"])
    users.login(client, ["analyst"])  # another analyst, not a member
    seen = client.get(f"{BASE}/hypothesis-evaluations/{h12['evaluation_id']}")
    assert seen.status_code == 404 and seen.json()["code"] == "hypothesis_evaluation_not_found"
    reviewed = client.post(
        f"{BASE}/evidence-requests/{h12['recommended_evidence_requests'][0]}/review", json={"to": "requested"}
    )
    assert reviewed.status_code == 404 and reviewed.json()["code"] == "evidence_request_not_found"
    withdrawn = client.post(f"{BASE}/hypothesis-records/{record['record_id']}/withdraw", json={"reason": "x"})
    assert withdrawn.status_code == 404 and withdrawn.json()["code"] == "analyst_record_not_found"


def test_case_reads_share_one_default_and_check_the_event(client: Any, users: Any, hyp_snapshot: str) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    first = _event(client, case_id)
    run = _evaluate(client, case_id, first["event_id"], hypothesis_ids=["H11"]).json()
    second = _event(client, case_id)  # the case's latest event, not evaluated yet
    matrix = client.get(f"{BASE}/cases/{case_id}/hypotheses").json()
    assert matrix["event"]["event_id"] == second["event_id"] and matrix["run"] is None
    for path in ("evidence-graph", "missing-evidence", "recommended-actions", "hypotheses/report"):
        default = client.get(f"{BASE}/cases/{case_id}/{path}")
        assert default.status_code == 404 and default.json()["code"] == "hypothesis_run_not_found", path
        named = client.get(f"{BASE}/cases/{case_id}/{path}", params={"event_id": first["event_id"]})
        assert named.status_code == 200, (path, named.text)
    graph = client.get(
        f"{BASE}/cases/{case_id}/evidence-graph", params={"event_id": first["event_id"]}
    ).json()
    assert graph["run_id"] == run["run_id"]
    mismatch = client.get(
        f"{BASE}/cases/{case_id}/hypotheses", params={"event_id": second["event_id"], "run_id": run["run_id"]}
    )
    assert mismatch.status_code == 404 and mismatch.json()["code"] == "hypothesis_run_not_found"


def test_recalculation_pins_inherited_versions_and_moves_the_registry_only_on_request(
    client: Any, users: Any, hyp_snapshot: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"]).json()
    pins: list[dict[str, str] | None] = []
    real = service.engine.evaluate

    def spy(*args: Any, **kwargs: Any) -> Any:
        pins.append(kwargs.get("pinned_versions"))
        return real(*args, **kwargs)

    monkeypatch.setattr(service.engine, "evaluate", spy)

    def recalc(parent: str, **body: Any) -> dict[str, Any]:
        resp = client.post(
            f"{BASE}/cases/{case_id}/hypotheses/recalculate",
            json={"run_id": parent, "reason": "sinov", **body},
        )
        assert resp.status_code == 201, resp.text
        return dict(resp.json())

    first = recalc(run["run_id"], hypothesis_ids=["H12"])
    assert "H11" in first["inherited_from"]
    second = recalc(
        first["run_id"], hypothesis_ids=["H11"]
    )  # H11 was inherited by `first`, evaluated by `run`
    h11 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H11")
    assert pins[-1] is not None and pins[-1]["H11"] == h11["hypothesis_version"]
    assert second["registry_versions"]["H11"] == h11["hypothesis_version"]
    moved = recalc(second["run_id"], registry="current")
    assert pins[-1] == {} and moved["trigger"] == "recalculate"  # no newer version: nothing to call an update


def test_a_record_added_and_withdrawn_since_a_run_leaves_it_current(
    client: Any, users: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H12"]).json()
    record = _record(client, case_id, event["event_id"])
    assert client.get(f"{BASE}/cases/{case_id}/hypothesis-runs").json()["items"][0]["stale"]
    withdrawn = client.post(
        f"{BASE}/hypothesis-records/{record['record_id']}/withdraw", json={"reason": "xato"}
    )
    assert withdrawn.status_code == 200, withdrawn.text
    listed = client.get(f"{BASE}/cases/{case_id}/hypothesis-runs").json()["items"][0]
    assert listed["run_id"] == run["run_id"] and not listed["stale"], listed["stale_reasons_uz"]


def test_event_window_is_capped(client: Any, users: Any, hyp_snapshot: str) -> None:
    users.login(client, ["analyst"])
    long = client.post(
        f"{BASE}/market-events/normalize",
        json=_source(observation_start=(SPEC.end - timedelta(days=400)).isoformat()),
    )
    assert long.status_code == 422 and long.json()["code"] == "invalid_event_window"
    far = client.post(
        f"{BASE}/market-events/normalize",
        json=_source(baseline_start=(SPEC.start - timedelta(days=400)).isoformat()),
    )
    assert far.status_code == 422 and far.json()["code"] == "invalid_event_window"
    simulated = client.post(
        f"{BASE}/market-events/normalize",
        json={"origin": "simulation_run", "simulation_run_id": "x", "mode": "simulation"},
    )
    assert simulated.status_code == 422 and simulated.json()["code"] == "event_origin_not_available"


def test_a_snapshot_whose_file_is_gone_is_503(
    client: Any, users: Any, engine: Any, hyp_snapshot: str, tmp_path: Path
) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(ana.snapshots).values(
                id="snp_hypotheses_gone",
                status="ready",
                code_version="test",
                inputs={"fixture": "hypotheses"},
                path=str(tmp_path / "gone.duckdb"),
                is_current=False,
            )
        )
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    gone = _evaluate(client, case_id, event["event_id"], snapshot_id="snp_hypotheses_gone")
    assert gone.status_code == 503 and gone.json()["code"] == "snapshot_missing"


def test_concurrent_limit_checks_count_one_after_another(engine: Any, users: Any) -> None:
    username = users.create(["analyst"])
    with engine.begin() as conn:
        user_id = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one()
        for _ in range(MAX_ACTIVE_JOBS - 1):
            jobs.enqueue(conn, JOB_KIND, {"probe": True}, created_by=user_id, max_attempts=1)
    outcome: dict[str, str] = {}

    def second() -> None:
        try:
            with engine.begin() as conn:
                service.check_limits(conn, user_id, background=True)
            outcome["second"] = "passed"
        except TooManyRequests:
            outcome["second"] = "limited"

    try:
        with engine.begin() as conn:  # the first request: checked and enqueued, not yet committed
            service.check_limits(conn, user_id, background=True)
            jobs.enqueue(conn, JOB_KIND, {"probe": True}, created_by=user_id, max_attempts=1)
            waiter = threading.Thread(target=second)
            waiter.start()
            waiter.join(timeout=1.0)
            assert waiter.is_alive()  # the second request waits on the user's lock instead of counting early
        waiter.join(timeout=30)
        assert outcome == {"second": "limited"}  # it counted the first request's job
    finally:
        with engine.begin() as conn:
            conn.execute(update(ops.jobs).where(ops.jobs.c.created_by == user_id).values(status="cancelled"))


# ------------------------------------------------------------------------------------------------ lock order

ROW_LOCK_WAITS = {
    "transactionid",
    "tuple",
}  # pg_stat_activity.wait_event of a session waiting for a locked row


def _in_thread(fn: Callable[[], Any]) -> tuple[threading.Thread, dict[str, Any]]:
    """Runs fn in a daemon thread; its result ("value") or exception ("error") lands in the returned dict."""
    out: dict[str, Any] = {}

    def target() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # the test asserts on it
            out["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread, out


def _in_transaction(engine: Any, pids: list[int], work: Callable[[Any], Any]) -> Callable[[], Any]:
    """`work` in one transaction on its own connection, whose backend pid is recorded first so the test can watch
    it wait."""

    def run() -> Any:
        with engine.begin() as conn:
            pids.append(conn.execute(text("SELECT pg_backend_pid()")).scalar_one())
            return work(conn)

    return run


def _until_waiting(
    engine: Any, pids: list[int], events: set[str], count: int, timeout: float = 120.0
) -> None:
    """Until `count` of the recorded backends wait on a lock of one of `events`, or fail. Each check is its own
    transaction: pg_stat_activity is a snapshot per transaction."""
    deadline = time.monotonic() + timeout
    with engine.connect() as conn:
        while True:
            waiting = conn.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE pid = ANY(:pids) AND wait_event_type = 'Lock' AND wait_event = ANY(:events)"
                ),
                {"pids": list(pids), "events": sorted(events)},
            ).scalar_one()
            conn.rollback()
            if waiting >= count:
                return
            assert time.monotonic() < deadline, f"{waiting} of {count} sessions wait on {sorted(events)}"
            time.sleep(0.05)


def _holding(engine: Any, take: Callable[[Any], Any]) -> tuple[threading.Thread, threading.Event]:
    """A transaction that takes a lock and holds it until the returned event is set."""
    held, release = threading.Event(), threading.Event()

    def hold() -> None:
        with engine.begin() as conn:
            take(conn)
            held.set()
            release.wait(300)

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert held.wait(30)
    return thread, release


def _finish(
    holder: threading.Thread, release: threading.Event, started: list[tuple[threading.Thread, Any]]
) -> None:
    release.set()
    holder.join(30)
    for thread, _ in started:
        thread.join(300)
        assert not thread.is_alive()


def test_two_users_recalculating_the_latest_run_at_once_wait_and_one_is_refused(
    client: Any, users: Any, engine: Any, hyp_snapshot: str
) -> None:
    """The event lock (code review): the latest-run check and the new run are one step. Two users, so no shared
    limit lock, recalculate the same latest run while the event is locked. Both wait on the event lock. Then one
    recalculates and the other is refused with the newer run's id. With the check outside the lock both would
    succeed."""
    me = users.login(client, ["analyst"])["user"]
    case_id = _case(client)
    event = _event(client, case_id)
    parent = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H01"]).json()
    reviewer = users.create(
        ["reviewer"]
    )  # a case member with the analyst role edits (read_all alone only decides)
    with engine.connect() as conn:
        reviewer_id = conn.execute(
            select(iam.users.c.id).where(iam.users.c.username == reviewer)
        ).scalar_one()
    actors = [
        Actor(user_id=UUID(me["id"]), username=me["username"], permissions=permissions_for({"analyst"})),
        Actor(user_id=reviewer_id, username=reviewer, permissions=permissions_for({"reviewer"})),
    ]
    with engine.begin() as conn:  # setup only: membership is what gives edit on another analyst's case
        conn.execute(
            insert(inv.case_members).values(
                case_id=UUID(case_id), user_id=reviewer_id, role="analyst", added_by=UUID(me["id"])
            )
        )
    req = RecalculateRequest(run_id=parent["run_id"], hypothesis_ids=["H14"], reason="Bir vaqtda.")

    def recalculate_as(actor: Actor) -> Callable[[Any], Any]:
        return lambda conn: service.recalculate(conn, actor, UUID(case_id), req)

    pids: list[int] = []
    holder, release = _holding(engine, lambda conn: service._event_lock(conn, UUID(event["event_id"])))
    started: list[tuple[threading.Thread, dict[str, Any]]] = []
    try:
        started = [_in_thread(_in_transaction(engine, pids, recalculate_as(a))) for a in actors]
        _until_waiting(engine, pids, {"advisory"}, 2)
    finally:
        _finish(holder, release, started)
    outcomes = [out for _, out in started]
    done = [o["value"] for o in outcomes if "value" in o]
    refused = [o["error"] for o in outcomes if "error" in o]
    assert len(done) == 1 and len(refused) == 1, outcomes
    assert isinstance(refused[0], Conflict) and refused[0].code == "run_superseded_input"
    assert refused[0].extra == {"latest_run_id": done[0].run_id}


@pytest.mark.parametrize("writer", ["record", "review"])
def test_a_record_or_a_review_and_an_evaluation_of_one_case_finish_without_deadlock(
    writer: str, client: Any, users: Any, engine: Any, hyp_snapshot: str
) -> None:
    """One lock order (code review 2, 3). A record or a review takes the case row, then the request row. An
    evaluation takes the user's and the event's locks, then the case row. Forced worst case: the writer queues
    first on a held case row, and the evaluation queues behind it while holding the event lock. A writer that took
    any evaluation lock after the case row would deadlock here."""
    me = users.login(client, ["analyst"])["user"]
    actor = Actor(user_id=UUID(me["id"]), username=me["username"], permissions=permissions_for({"analyst"}))
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H12"]).json()
    if writer == "record":
        body = AnalystEvidenceCreate.model_validate(_record_body(event["event_id"]))

        def write(conn: Any) -> Any:
            return service.create_record(conn, actor, UUID(case_id), body)

    else:
        h12 = next(e for e in run["evaluations"] if e["hypothesis_id"] == "H12")
        request_id = h12["recommended_evidence_requests"][0]
        review = EvidenceRequestReview(to="requested", note="Bir vaqtda.")

        def write(conn: Any) -> Any:
            return service.review_request(conn, actor, request_id, review)

    evaluate = EvaluateRequest(event_id=event["event_id"], hypothesis_ids=["H14"])
    case_row = select(inv.cases.c.id).where(inv.cases.c.id == UUID(case_id)).with_for_update()
    pids: list[int] = []
    holder, release = _holding(engine, lambda conn: conn.execute(case_row))
    started: list[tuple[threading.Thread, dict[str, Any]]] = []
    try:
        started.append(_in_thread(_in_transaction(engine, pids, write)))
        _until_waiting(engine, pids, ROW_LOCK_WAITS, 1)
        started.append(
            _in_thread(
                _in_transaction(
                    engine, pids, lambda conn: service.evaluate(conn, actor, UUID(case_id), evaluate)
                )
            )
        )
        _until_waiting(engine, pids, ROW_LOCK_WAITS, 2)
        with engine.begin() as conn:  # the evaluation holds its event lock while it waits for the case row
            free = conn.execute(
                text("SELECT pg_try_advisory_xact_lock(hashtext(:k))"),
                {"k": f"hyp.event:{event['event_id']}"},
            ).scalar_one()
        assert free is False
    finally:
        _finish(holder, release, started)
    errors = [str(out["error"]) for _, out in started if "error" in out]
    assert len(started) == 2 and not errors, errors


# ------------------------------------------------------------------------------------------------ event sources


@pytest.fixture(scope="module")
def hyp_surveillance(engine: Any, hyp_snapshot: str) -> dict[str, Any]:
    """A real surveillance run on the scenario world: one stored signal and one stored price episode."""
    surveillance_service.clear_cache()
    result = run_datasets(engine, ["hyp_world"])
    run_id = result["runs"][0]["run_id"]
    with engine.connect() as conn:
        signal = (
            conn.execute(
                select(ana.signals)
                .where(ana.signals.c.run_id == run_id, ana.signals.c.kind == "persistent_price_increase")
                .order_by(ana.signals.c.priority_rank)
                .limit(1)
            )
            .mappings()
            .one()
        )
        episode = (
            conn.execute(
                select(ana.price_episodes)
                .where(ana.price_episodes.c.run_id == run_id)
                .order_by(ana.price_episodes.c.cumulative_pct.desc())
                .limit(1)
            )
            .mappings()
            .one()
        )
    return {"signal": dict(signal), "episode": dict(episode)}


def test_signals_and_episodes_become_events(
    client: Any, users: Any, engine: Any, hyp_snapshot: str, hyp_surveillance: dict[str, Any]
) -> None:
    signal, episode = hyp_surveillance["signal"], hyp_surveillance["episode"]
    from_signal = {"origin": "signal", "signal_id": str(signal["id"]), "mode": "synthetic_evaluation"}
    # admin: market.read without signals.read, and no case: the signal is hidden
    users.login(client, ["admin"])
    hidden = client.post(f"{BASE}/market-events/normalize", json=from_signal)
    assert hidden.status_code == 404 and hidden.json()["code"] == "signal_not_found"
    me = users.login(client, ["analyst"])["user"]
    resp = client.post(
        f"{BASE}/cases",
        json={
            "title": "Signal bo‘yicha tekshiruv",
            "summary": "Signaldan voqea.",
            "data_class": "synthetic_evaluation",
            "signal_ids": [str(signal["id"])],
        },
    )
    assert resp.status_code == 201, resp.text
    case_id = resp.json()["id"]
    created = client.post(f"{BASE}/cases/{case_id}/market-events", json=from_signal)
    assert created.status_code == 201, created.text
    event = created.json()
    subjects = sorted({e["entity_id"] for e in signal["entities"] if e["role"] == "subject"})
    assert event["source"]["origin"] == "signal" and event["source"]["signal_id"] == str(signal["id"])
    assert event["event_type"] == "persistent_price_increase" and event["enterprise_ids"] == subjects
    assert event["observation_start"] == signal["period_start"].isoformat()
    assert event["detection_configuration"]["signal_kind"] == "persistent_price_increase"

    # A case member without signals.read reads the signal through the case it is linked to, and only there.
    member = Actor(
        user_id=UUID(me["id"]),
        username=me["username"],
        permissions=frozenset({"cases.read", "cases.edit", "market.read"}),
    )
    unlinked = _case(client)
    source = MarketEventSource.model_validate(from_signal)
    with engine.connect() as conn:
        assert sources.from_signal(conn, member, UUID(case_id), source).origin.signal_id == str(signal["id"])
        with pytest.raises(NotFound) as caught:
            sources.from_signal(conn, member, UUID(unlinked), source)
    assert caught.value.code == "signal_not_found"
    # The request may narrow what the signal names, never widen it.
    later = (signal["period_end"] + timedelta(days=3)).isoformat()
    wider = client.post(f"{BASE}/market-events/normalize", json={**from_signal, "observation_end": later})
    assert wider.status_code == 422 and wider.json()["code"] == "invalid_event_window"
    stranger = client.post(
        f"{BASE}/market-events/normalize", json={**from_signal, "entity_ids": ["NOT_NAMED"]}
    )
    assert stranger.status_code == 422 and stranger.json()["code"] == "event_untraceable"

    from_episode = {
        "origin": "surveillance_episode",
        "episode_id": str(episode["id"]),
        "mode": "synthetic_evaluation",
    }
    made = client.post(f"{BASE}/cases/{case_id}/market-events", json=from_episode)
    assert made.status_code == 201, made.text
    ep = made.json()
    assert ep["source"]["episode_id"] == str(episode["id"]) and ep["enterprise_ids"] == [episode["entity_id"]]
    assert ep["baseline_period"]["start"] == episode["before_date"].isoformat()
    assert ep["price_type"] == episode["price_type"] and ep["event_type"] == "persistent_price_increase"
    unknown = client.post(
        f"{BASE}/market-events/normalize",
        json={**from_episode, "episode_id": "01a23898-872c-7ba3-89e8-9f112b7cf2c3"},
    )
    assert unknown.status_code == 404 and unknown.json()["code"] == "price_episode_not_found"

    assert client.post(f"{BASE}/market-events/normalize", json=from_signal).status_code == 200  # signals.read


def test_signal_kinds_that_are_not_price_events_are_refused() -> None:
    assert sources.event_type_for("abnormal_market_deviation", "up") == "abnormal_benchmark_deviation"
    for kind in ("matrix_view", "no_such_kind"):
        with pytest.raises(UnprocessableData) as caught:
            sources.event_type_for(kind, None)
        assert caught.value.code == "signal_kind_not_an_event"


# ------------------------------------------------------------------------------------------------ region 2


def test_observed_expected_shows_the_series_and_the_runs_explanation(
    client: Any, users: Any, hyp_snapshot: str
) -> None:
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    url = f"{BASE}/cases/{case_id}/market-events/{event['event_id']}/observed-expected"
    before = client.get(url).json()
    assert (
        before["run_id"] is None and before["expected"] is None and before["expected_unavailable_reason_uz"]
    )
    assert [m["kind"] for m in before["event_markers"]] == ["baseline", "start", "end"]
    assert before["expected_path"] == [] and before["factor_timeline"] == []
    observed = before["observed"]
    assert observed and all(
        p["observation_id"] for p in observed
    )  # one enterprise: the observations themselves
    assert observed[0]["date"] < event["baseline_period"]["start"] <= event["observation_end"]
    assert max(p["date"] for p in observed) <= event["observation_end"]

    _evaluate(
        client, case_id, event["event_id"], hypothesis_ids=["H14"]
    )  # evaluated, but no factor hypothesis
    no_factors = client.get(url).json()
    assert no_factors["run_id"] is not None and no_factors["expected"] is None
    assert no_factors["expected_unavailable_reason_uz"] == NO_FACTORS_UZ

    run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H01"]).json()
    after = client.get(url).json()
    assert after["run_id"] == run["run_id"] and after["event_markers"][-1]["kind"] == "as_of"
    expected = after["expected"]
    assert expected["model"]["kind"] == "price_explanation" and expected["interval"]["level"] == 0.95
    path = after["expected_path"]
    assert path[0]["date"] == expected["base_date"] and path[-1]["date"] == expected["end_date"]
    first, last = path[0], path[-1]
    assert abs(100 * (last["expected"] / first["expected"] - 1) - expected["expected_change_pct"]) < 1e-3
    assert abs(100 * (last["observed"] / first["observed"] - 1) - expected["observed_change_pct"]) < 1e-3
    assert all(p["expected_low"] <= p["expected"] <= p["expected_high"] for p in path)
    assert "usd_uzs" in {f["factor"] for f in after["factor_timeline"]}
    assert all(f["data_class"] == "synthetic_evaluation" for f in after["factor_timeline"])

    partial = client.post(  # H01 is inherited by the new run: its explanation still shows
        f"{BASE}/cases/{case_id}/hypotheses/recalculate",
        json={"run_id": run["run_id"], "hypothesis_ids": ["H14"], "reason": "qisman"},
    ).json()
    assert "H01" in partial["inherited_from"]
    inherited = client.get(url).json()
    assert inherited["run_id"] == partial["run_id"] and inherited["expected"] == expected

    other = _event(client, case_id)
    foreign = client.get(
        f"{BASE}/cases/{case_id}/market-events/{other['event_id']}/observed-expected",
        params={"run_id": run["run_id"]},
    )
    assert foreign.status_code == 404 and foreign.json()["code"] == "hypothesis_run_not_found"


SPIKE_ID = "q_spike_s5"


@pytest.fixture(scope="module")
def quality_snapshot(engine: Any, tmp_path_factory: pytest.TempPathFactory, hyp_snapshot: str) -> str:
    """Section 20 world: the scenario plus a x10 duplicate of S5's first event observation, quarantined by a rule
    with the reviewer's keep_quarantined decision, and S5's baseline observation accepted with limitations."""
    path: Path = tmp_path_factory.mktemp("hyp_quality") / "world.duckdb"
    build_hypothesis_world(path)
    con = duckdb.connect(str(path))
    try:
        where = "dataset_id = 'hyp_world' AND product_key = ? AND price_type = ? AND entity_id = ? AND obs_date = ?"
        key = [SPEC.product_key, SPEC.price_type, SPEC.entity_ids[0]]
        con.execute(
            "INSERT INTO obs.price_observations SELECT * REPLACE (? AS observation_id, price * 10 AS price,"
            " price_value * 10 AS price_value, 'quarantined' AS reliability_state, false AS eligible)"
            f" FROM obs.price_observations WHERE {where}",
            [SPIKE_ID, *key, SPEC.start],
        )
        con.execute(
            f"UPDATE obs.price_observations SET reliability_state = 'accepted_with_limitations' WHERE {where}",
            [*key, SPEC.start - timedelta(days=7)],
        )
        con.execute(
            "INSERT INTO meta.quality_rules VALUES ('Q01_price_outlier', 'hyp_world', 'Narx chegaradan tashqarida',"
            " 'B', 'high', true, 1, NULL)"
        )
        con.execute(
            "INSERT INTO meta.quality_findings VALUES ('Q01_price_outlier', 'hyp_world', ?, 'narx 10x',"
            " 'keep_quarantined', TIMESTAMPTZ '2026-12-03 08:00:00+05', 'quarantined')",
            [SPIKE_ID],
        )
        states = con.execute(
            "SELECT reliability_state, count(*) FROM obs.price_observations WHERE reliability_state <> 'accepted'"
            " GROUP BY 1 ORDER BY 1"
        ).fetchall()
        assert states == [("accepted_with_limitations", 1), ("quarantined", 1)]
    finally:
        con.close()
    with engine.begin() as conn:
        conn.execute(
            insert(ana.snapshots).values(
                id="snp_hypotheses_quality",
                status="ready",
                code_version="test",
                inputs={"fixture": "hypotheses-quality"},
                path=str(path),
                is_current=False,
            )
        )
    return "snp_hypotheses_quality"


def test_observed_expected_keeps_quarantined_spikes_out_and_draws_chart_primitives_within_a_frame(
    client: Any, users: Any, engine: Any, hyp_snapshot: str, quality_snapshot: str
) -> None:
    """Section 20: a quarantined x10 spike never enters the event or its series. It is an excluded marker with its
    rule and the reviewer's decision, placed by date and never drawn as a price. A limited observation stays in
    the series, is disclosed on the event and marked. Regions, residuals and the disclosure fields are shaped for
    PriceChart, and a replay frame shows the observations recorded by its date."""
    users.login(client, ["analyst"])
    clean = _event(client, _case(client))
    _make_current(engine, quality_snapshot)
    try:
        case_id = _case(client)
        event = _event(client, case_id)
        moved = ("price_before", "price_after", "percentage_change", "source_observation_count")
        assert {k: event[k] for k in moved} == {k: clean[k] for k in moved}
        assert SPIKE_ID not in event["source_observation_ids"]
        assert event["data_quality_status"] == "passed_with_limitations"
        assert event["data_quality_notes"][0] == "1 ta kuzatuv holati «accepted» emas."

        url = f"{BASE}/cases/{case_id}/market-events/{event['event_id']}/observed-expected"
        unevaluated = client.get(url).json()
        assert unevaluated["run_id"] is None and unevaluated["quality_markers_total"] == 2
        assert [r["kind"] for r in unevaluated["regions"]] == ["baseline", "event"]
        assert all(r["evidence_ids"] == [] for r in unevaluated["regions"])

        run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H01", "H14"]).json()
        shown = client.get(url).json()
        assert shown["run_id"] == run["run_id"] and shown["as_of"] == run["as_of"] and shown["frame"] is None
        assert shown["dataset_id"] == "hyp_world" and shown["period"] == {
            "start": (SPEC.start - timedelta(days=7) - timedelta(weeks=12)).isoformat(),
            "end": event["observation_end"],
        }
        values = [p["value"] for p in shown["observed"]]
        assert SPIKE_ID not in {p["observation_id"] for p in shown["observed"]}
        assert max(values) < 2 * min(values)  # the x10 artefact is not a point

        markers = {m["observation_id"]: m for m in shown["quality_markers"]}
        assert shown["quality_markers_total"] == len(markers) == 2
        spike = markers.pop(SPIKE_ID)
        assert spike["date"] == SPEC.start.isoformat() and spike["entity_id"] == SPEC.entity_ids[0]
        assert spike["excluded"] and spike["reliability_state"] == "quarantined"
        assert spike["findings"] == [
            {
                "rule_id": "Q01_price_outlier",
                "title_uz": "Narx chegaradan tashqarida",
                "classification": "B",
                "decision": "keep_quarantined",
                "resulting_state": "quarantined",
            }
        ]
        assert spike["label_uz"] == "Karantinda: Narx chegaradan tashqarida"
        assert not {"price", "value"} & set(spike)  # placed by date only
        (limited,) = markers.values()
        assert limited["date"] == (SPEC.start - timedelta(days=7)).isoformat()
        assert not limited["excluded"] and limited["reliability_state"] == "accepted_with_limitations"
        assert limited["findings"] == [] and limited["label_uz"] == "Cheklov bilan qabul qilingan"
        assert limited["observation_id"] in {p["observation_id"] for p in shown["observed"]}

        regions = shown["regions"]
        assert [r["kind"] for r in regions[:2]] == ["baseline", "event"]
        assert all(r["kind"] == "evidence" for r in regions[2:])
        on_event = regions[1]
        assert (on_event["start"], on_event["end"]) == (event["observation_start"], event["observation_end"])
        assert on_event["source"]["origin"] == "analyst_interval" and regions[0]["source"] is None
        assert {"H01", "H14"} <= set(on_event["used_by"])
        graph = client.get(f"{BASE}/cases/{case_id}/evidence-graph", params={"run_id": run["run_id"]}).json()
        dated = {
            e["evidence_id"]
            for e in graph["evidence"]
            if e["observation_period"] and e["kind"] != "source_observations"
        }
        assert dated and dated == {i for r in regions for i in r["evidence_ids"]}

        path = {p["date"]: p for p in shown["expected_path"]}
        residuals = shown["residual_path"]
        assert residuals and [r["date"] for r in residuals] == [d for d, p in path.items() if p["observed"]]
        for r in residuals:
            p = path[r["date"]]
            assert r["residual_pct"] == pytest.approx(100 * (p["observed"] / p["expected"] - 1))
            assert r["band_low_pct"] == pytest.approx(100 * (p["expected_low"] / p["expected"] - 1))
            assert r["band_low_pct"] <= 0 <= r["band_high_pct"]

        early = date.fromisoformat(run["as_of"]) - timedelta(days=1)
        refused = client.get(url, params={"run_id": run["run_id"], "frame": early.isoformat()})
        assert refused.status_code == 422 and refused.json()["code"] == "invalid_frame"
        assert refused.json()["run_as_of"] == run["as_of"]
        assert date.fromisoformat(run["as_of"]) > SPEC.start  # the event's week was available only after it
        framed = client.get(
            url, params={"frame": SPEC.start.isoformat()}
        ).json()  # a recorded observation date
        assert framed["run_id"] is None and framed["frame"] == SPEC.start.isoformat()
        assert framed["expected"] is None
        assert framed["expected_unavailable_reason_uz"] == NOT_EVALUATED_AT_FRAME_UZ
        assert framed["residual_path"] == [] and all(r["evidence_ids"] == [] for r in framed["regions"])
        assert framed["observed"][-1]["date"] == SPEC.start.isoformat()  # the frame shows its own observation
        assert framed["observed"] == [p for p in shown["observed"] if p["date"] <= SPEC.start.isoformat()]
        assert framed["quality_markers_total"] == 2  # the spike is dated at the frame
        before = client.get(url, params={"frame": (SPEC.start - timedelta(days=8)).isoformat()}).json()
        assert before["quality_markers_total"] == 0  # both marked observations are dated later
        at_run = client.get(url, params={"frame": run["as_of"]}).json()
        assert at_run["run_id"] == run["run_id"] and at_run["quality_markers_total"] == 2
    finally:
        _make_current(engine, hyp_snapshot)


def test_a_superseding_registry_version_seeds_in_the_live_flow_and_old_runs_keep_theirs(
    client: Any, users: Any, engine: Any, hyp_snapshot: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Final round, the live upgrade end to end: after the files supersede H14, the next evaluation seeds and runs
    the new version; the earlier run keeps its version and result hash and says that a newer version exists."""
    users.login(client, ["analyst"])
    case_id = _case(client)
    event = _event(client, case_id)
    E = hyp.hypothesis_evaluations

    def h14(run_id: str) -> Any:
        with engine.connect() as conn:
            return conn.execute(
                select(E.c.hypothesis_version, E.c.result_sha256).where(
                    E.c.run_id == UUID(run_id), E.c.hypothesis_id == "H14"
                )
            ).one()

    first = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H14"]).json()
    before = h14(first["run_id"])
    superseding(tmp_path, "H14", "9.0.0")
    monkeypatch.setattr(service, "load_registry", lambda: load_from(tmp_path))
    second = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H14"]).json()
    assert h14(second["run_id"]).hypothesis_version == "9.0.0"
    assert h14(first["run_id"]) == before
    runs = client.get(
        f"{BASE}/cases/{case_id}/hypothesis-runs", params={"event_id": event["event_id"]}
    ).json()
    old = next(r for r in runs["items"] if r["run_id"] == first["run_id"])
    assert any("H14 9.0.0" in reason for reason in old["stale_reasons_uz"]), old["stale_reasons_uz"]


def test_a_run_records_the_dna_parameter_set_known_by_the_event_start_by_id(
    client: Any, users: Any, engine: Any, hyp_snapshot: str
) -> None:
    """Decision 42: a run records each listed enterprise's stored DNA parameter set known by the event start, by id
    (none: unavailable, with DNA's reason). The newest known set wins; a set estimated from rows after the event start
    is not used; a run keeps the id it saw when newer sets appear. The set's window is a chart region."""
    users.login(client, ["analyst", "data_operator"])  # cases and evaluation; DNA estimation is screening.run
    case_id = _case(client)
    event = _event(client, case_id)
    entity = SPEC.entity_ids[0]
    key = f"dna:{entity}"

    def recorded(run_id: str) -> dict[str, Any]:
        graph = client.get(f"{BASE}/cases/{case_id}/evidence-graph", params={"run_id": run_id}).json()
        (item,) = [e for e in graph["evidence"] if e["shared_key"] == key]
        return dict(item)

    def estimated(window_end: date) -> str:
        resp = client.post(
            f"{BASE}/market-dna/estimate",
            json={
                "dataset_id": "hyp_world",
                "entity_id": [entity],
                "product_key": [SPEC.product_key],
                "window_end": window_end.isoformat(),
            },
        )
        assert resp.status_code == 202, resp.text
        row = jobs.claim(engine, [resp.json()["kind"]])
        assert row is not None and jobs.run_one(engine, row) == "succeeded"
        page = client.get(
            f"{BASE}/market-dna/profiles",
            params={
                "dataset_id": "hyp_world",
                "entity_id": entity,
                "product_key": SPEC.product_key,
                "price_type": SPEC.price_type,
            },
        ).json()
        return str(page["items"][0]["id"])  # the newest

    first = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H14"]).json()
    absent = recorded(first["run_id"])
    assert absent["kind"] == "analytic_result" and absent["values"]["parameter_set_id"] is None
    assert absent["open_ref"]["kind"] == "none" and absent["observation_period"] is None
    assert absent["used_by"] == []
    assert absent["limitations_uz"] == [  # a plain sentence, not DNA's API path
        f"Bu birlik va mahsulot uchun {SPEC.start:%d.%m.%Y} holatiga saqlangan DNK parametrlari yo‘q."
    ]

    before_event = SPEC.start - timedelta(days=14)
    p1 = estimated(before_event)
    second = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H14"]).json()
    found = recorded(second["run_id"])
    assert found["values"]["parameter_set_id"] == p1 and found["open_ref"] == {
        "kind": "dna_profile",
        "id": p1,
        "dataset_id": None,
        "observation_ids": [],
    }
    assert found["values"]["known_by"] == SPEC.start.isoformat()
    assert date.fromisoformat(found["observation_period"]["end"]) <= before_event

    p2 = estimated(before_event)  # a newer set, known by the event start
    p3 = estimated(SPEC.end)  # the newest, but estimated from rows the event start had not seen
    third = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H14"]).json()
    assert len({p1, p2, p3}) == 3 and recorded(third["run_id"])["values"]["parameter_set_id"] == p2
    assert recorded(second["run_id"])["values"]["parameter_set_id"] == p1  # the run keeps the set it saw

    url = f"{BASE}/cases/{case_id}/market-events/{event['event_id']}/observed-expected"
    regions = client.get(url, params={"run_id": second["run_id"]}).json()["regions"]
    (region,) = [r for r in regions if found["evidence_id"] in r["evidence_ids"]]
    assert region["kind"] == "evidence" and (region["start"], region["end"]) == (
        found["observation_period"]["start"],
        found["observation_period"]["end"],
    )


# ------------------------------------------------------------------------------------------------ demo data


@pytest.fixture(scope="module")
def demo_snapshot(engine: Any, tmp_path_factory: pytest.TempPathFactory, hyp_snapshot: str) -> str:
    """The scenario world with its dataset listed as demo data (meta.dataset_demo, contract 2.5.0)."""
    path: Path = tmp_path_factory.mktemp("hyp_demo") / "world.duckdb"
    build_hypothesis_world(path)
    con = duckdb.connect(str(path))
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS meta.dataset_demo (dataset_id VARCHAR, generator VARCHAR, generator_version VARCHAR,"
            " seed BIGINT)"
        )
        con.execute("INSERT INTO meta.dataset_demo VALUES ('hyp_world', 'hypotheses.testing', '1', 7)")
    finally:
        con.close()
    with engine.begin() as conn:
        conn.execute(
            insert(ana.snapshots).values(
                id="snp_hypotheses_demo",
                status="ready",
                code_version="test",
                inputs={"fixture": "hypotheses-demo"},
                path=str(path),
                is_current=False,
            )
        )
    return "snp_hypotheses_demo"


def _make_current(engine: Any, snapshot_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == snapshot_id).values(is_current=True))
    invalidate_cache()


def test_demo_events_are_labelled_and_stay_in_demo_cases(
    client: Any,
    users: Any,
    engine: Any,
    hyp_snapshot: str,
    demo_snapshot: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    users.login(client, ["analyst"])
    real_case = _case(client)
    real = _event(client, real_case)
    real_run = _evaluate(client, real_case, real["event_id"], hypothesis_ids=["H11"]).json()
    assert real["demo"] is False and real_run["demo"] is False
    assert not [e for e in real_run["evaluations"] if e["demo"]]
    _make_current(engine, demo_snapshot)
    try:
        assert client.post(f"{BASE}/market-events/normalize", json=_source()).json()["demo"] is True
        refused = client.post(f"{BASE}/cases/{real_case}/market-events", json=_source())
        assert refused.status_code == 422 and refused.json()["code"] == "demo_event_on_real_case"

        demo_case = _case(client)
        real_require = inv_api.require_case

        def demo_require(*args: Any, **kwargs: Any) -> Any:  # the case flag xray-surveillance's seed will set
            return MappingProxyType({**real_require(*args, **kwargs), "demo": True})

        monkeypatch.setattr(inv_api, "require_case", demo_require)
        event = _event(client, demo_case)
        assert event["demo"] is True and event["snapshot_id"] == demo_snapshot
        run = _evaluate(client, demo_case, event["event_id"], hypothesis_ids=["H11"]).json()
        assert run["demo"] is True and run["evaluations"] and all(e["demo"] for e in run["evaluations"])
        matrix = client.get(f"{BASE}/cases/{demo_case}/hypotheses").json()
        assert matrix["run"]["demo"] is True and all(r["demo"] for r in matrix["rows"])
    finally:
        _make_current(engine, hyp_snapshot)


def test_expected_path_leaves_gaps_unfilled_and_skips_periods_without_a_decomposition() -> None:
    model = ModelReference(
        kind="price_explanation", id="x", model_version="v", fit_window=None, diagnostics={}
    )
    step = {
        "observed_log": 0.0,
        "expected_log": 0.0,
        "expected_low_log": 0.0,
        "expected_high_log": 0.0,
        "n_obs": 1,
    }
    results = {
        "event_start": "2025-01-06",
        "event_end": "2025-01-27",
        "observed_change_pct": 5.0,
        "expected_change_pct": 1.0,
        "residual_change_pct": 4.0,
        "prediction_interval": {"se": 0.01, "ci_low": -1.0, "ci_high": 3.0, "level": 0.95, "method": "m"},
        "diagnostics": {"base_period": "2025-01-06", "end_period": "2025-01-27"},
        "base_price": 100.0,
        "path": [
            {**step, "period": "2025-01-06"},
            {**step, "period": "2025-01-13", "observed_log": None, "expected_log": 0.01},  # no observation
            {**step, "period": "2025-01-20", "expected_log": None},  # no valid decomposition
            {**step, "period": "2025-01-27", "observed_log": 0.04879},
        ],
    }
    movement, path = observed._expected({"results": results}, model)  # type: ignore[arg-type]
    assert movement is not None and [p.date.isoformat() for p in path] == [
        "2025-01-06",
        "2025-01-13",
        "2025-01-27",
    ]
    assert path[1].observed is None and path[1].expected == pytest.approx(100 * 1.01005, rel=1e-4)
    assert path[2].observed == pytest.approx(105.0, rel=1e-4)
    none, empty = observed._expected({"results": {**results, "residual_change_pct": None}}, model)  # type: ignore[arg-type]
    assert none is None and empty == []


def test_the_demo_seed_fills_demo_cases_from_their_signals_and_nothing_else(
    client: Any,
    users: Any,
    engine: Any,
    hyp_snapshot: str,
    hyp_surveillance: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with (
        engine.connect() as conn
    ):  # another signal than the one the source test links (one open case per signal)
        signal = (
            conn.execute(
                select(ana.signals.c.id).where(
                    ana.signals.c.run_id == hyp_surveillance["signal"]["run_id"],
                    ana.signals.c.kind == "sudden_price_increase",
                )
            )
            .scalars()
            .first()
        )
    me = users.login(client, ["analyst"])["user"]
    resp = client.post(
        f"{BASE}/cases",
        json={
            "title": "Namuna ma’lumot: keskin o‘sish",
            "summary": "Namuna tekshiruv.",
            "data_class": "synthetic_evaluation",
            "signal_ids": [str(signal)],
        },
    )
    assert resp.status_code == 201, resp.text
    case_id = UUID(resp.json()["id"])
    actor = Actor(user_id=UUID(me["id"]), username=me["username"], permissions=permissions_for({"analyst"}))
    [real] = demo.seed_demo(engine, actor, [case_id])
    assert real.events == [] and real.skipped == ["tekshiruv namuna (demo) tekshiruvi emas"]
    real_require = inv_api.require_case

    def demo_require(*args: Any, **kwargs: Any) -> Any:  # the case flag xray-surveillance's seed will set
        return MappingProxyType({**real_require(*args, **kwargs), "demo": True})

    monkeypatch.setattr(inv_api, "require_case", demo_require)
    [seeded] = demo.seed_demo(engine, actor, [case_id])
    assert len(seeded.events) == 1 and len(seeded.runs) == 1, seeded.skipped
    [again] = demo.seed_demo(engine, actor, [case_id])
    assert again.events == [] and again.skipped == ["tekshiruvda voqealar bor"]
    matrix = client.get(f"{BASE}/cases/{case_id}/hypotheses").json()
    assert matrix["event"]["source"]["signal_id"] == str(signal) and len(matrix["rows"]) == 14
    assert matrix["run"]["run_id"] == seeded.runs[0]


def test_price_type_required_names_the_series_types_in_one_stable_string() -> None:
    """The 422 extra the workspace parses: `price_types` holds the series' eligible price types, sorted and joined by
    ", ". This is the explanation service's form, and it is the same whether no type or an unknown type is named."""
    con = duckdb.connect()
    try:
        con.execute("CREATE SCHEMA obs")
        con.execute(
            "CREATE TABLE obs.price_observations"
            " (dataset_id VARCHAR, product_key VARCHAR, price_type VARCHAR, eligible BOOLEAN)"
        )
        con.execute(
            "INSERT INTO obs.price_observations VALUES ('d', 'p', 'initial_offered', true),"
            " ('d', 'p', 'executed', true), ('d', 'p', 'executed', true), ('d', 'p', 'cancelled', false)"
        )
        src = ResolvedSource(
            origin=EventOriginRef(origin="analyst_interval"),
            event_type="sudden",
            dataset_id="d",
            product_key="p",
            price_type=None,
            entity_ids=[],
            observation_start=date(2025, 1, 1),
            observation_end=date(2025, 1, 31),
        )
        for asked in (None, "spot"):
            with pytest.raises(UnprocessableData) as refused:
                events._price_type(con, dataclasses.replace(src, price_type=asked))
            assert refused.value.code == "price_type_required"
            assert refused.value.extra == {"price_types": "executed, initial_offered"}
        assert events._price_type(con, dataclasses.replace(src, price_type="executed")) == "executed"
    finally:
        con.close()

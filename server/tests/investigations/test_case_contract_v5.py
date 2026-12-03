"""Investigations on the migration 0005 contract: case signals with their source fields, the priority assessment
computed on read, the case's data classes, and evidence frozen from a signal, from observations and from the caller's
own stored analyst result."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from xray.contracts.results import AnalyticResult, MethodInfo
from xray.core.schemas import DataContext, Eligibility
from xray.modules.analyst.results import store_results
from xray.modules.investigations import evidence as evidence_module
from xray.warehouse.testing import TRUTH

BASE = "/api/v1"
DS = TRUTH.daily_dataset
pytestmark = pytest.mark.usefixtures("inv_snapshot")


def _create(client, signal_ids: list[str], **extra: Any) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    body = {
        "title": "Sinov tekshiruvi",
        "summary": "Shartnoma maydonlari.",
        "signal_ids": signal_ids,
        **extra,
    }
    resp = client.post(f"{BASE}/cases", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _subject_signal(signals: list[dict[str, Any]]) -> dict[str, Any]:
    """A surveillance signal about one series (it has a subject entity and a price type)."""
    for s in signals[2:-1]:  # test_cases_api links the first two and the last one to its own cases
        if s["kind"] != "insufficient_data" and s["entities"] and s["metrics"].get("price_type"):
            return s
    raise AssertionError("the fixture run has no single-series signal")


def test_case_signals_carry_their_source_and_the_case_its_assessment(client, users, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    s = _subject_signal(fixture_signals)
    case = _create(client, [str(s["id"])])
    expected_tier = "low" if s["priority_tier"] not in ("high", "medium") else s["priority_tier"]
    assert case["priority"] == expected_tier  # no priority given: the assessed tier
    a = case["priority_assessment"]
    assert a["tier"] == expected_tier and a["rule_version"] == "1" and a["reasons"]
    assert [c["signal_id"] for c in a["contributors"]] == [str(s["id"])]
    assert a["contributors"][0]["engine"] == "uzex_daily_surveillance"
    assert "ehtimol" in a["note"]  # a queue order, never a probability
    (out,) = case["signals"]
    assert out["engine"] == "uzex_daily_surveillance" and out["dataset_id"] == DS
    assert out["data_class"] == s["provenance"] and out["priority_tier"] == s["priority_tier"]
    assert (
        out["entity_id"] == s["entities"][0]["entity_id"] and out["price_type"] == s["metrics"]["price_type"]
    )
    assert out["product_key"] == s["product_key"]
    assert (out["period_start"], out["period_end"]) == (
        s["period_start"].isoformat(),
        s["period_end"].isoformat(),
    )
    assert case["data_classes"] == [s["provenance"]]
    listed = {c["id"]: c for c in client.get(f"{BASE}/cases", params={"limit": 200}).json()["items"]}
    assert listed[case["id"]]["priority_assessment"]["tier"] == expected_tier


def test_the_analysts_priority_stays_and_a_manual_case_is_medium(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    kept = _create(client, [make_signal(tier="high")], priority="low")
    assert kept["priority"] == "low" and kept["priority_assessment"]["tier"] == "high"
    manual = _create(client, [])
    assert manual["priority"] == "medium" and manual["priority_assessment"]["tier"] is None
    assert manual["data_classes"] == [] and manual["signals"] == []


def test_signal_snapshot_evidence(client, users, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    s = _subject_signal(fixture_signals)
    case = _create(client, [], title="Signal dalili")
    url = f"{BASE}/cases/{case['id']}/evidence"
    resp = client.post(url, json={"kind": "signal_snapshot", "title": "Signal", "signal_id": str(s["id"])})
    assert resp.status_code == 201, resp.text
    item = resp.json()
    assert item["data_class"] == s["provenance"] and item["snapshot_id"] == "snp_investigations"
    payload = client.get(f"{url}/{item['id']}").json()["payload"]
    assert payload["signal"]["signal_key"] == s["signal_key"]
    assert payload["run"]["method_id"] == "uzex_daily_surveillance"
    assert payload["observations"], "the signal's cited observations are copied from its own snapshot"
    assert client.get(f"{BASE}/cases/{case['id']}").json()["data_classes"] == [s["provenance"]]
    missing = client.post(url, json={"kind": "signal_snapshot", "title": "Signal"})
    assert missing.status_code == 422 and missing.json()["code"] == "signal_required"


def test_observation_set_evidence(client, users, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    ids = sorted({i for s in fixture_signals for i in s["evidence_refs"].get("observation_ids", [])})[:3]
    assert len(ids) == 3, "the fixture run's signals cite observations"
    case = _create(client, [], title="Kuzatuvlar dalili")
    url = f"{BASE}/cases/{case['id']}/evidence"
    body = {"kind": "observation_set", "title": "Kuzatuvlar", "dataset_id": DS, "observation_ids": ids}
    resp = client.post(url, json=body)
    assert resp.status_code == 201, resp.text
    payload = client.get(f"{url}/{resp.json()['id']}").json()["payload"]
    assert sorted(o["observation_id"] for o in payload["observations"]) == sorted(ids)
    assert all(
        o["_file_id"] and o["_line"] is not None for o in payload["observations"]
    )  # file and line kept
    for bad, code in (
        ({**body, "dataset_id": None}, "observation_ids_required"),
        ({**body, "observation_ids": [], "deal_ids": ids}, "observation_ids_required"),
        ({**body, "observation_ids": ["no-such-observation"]}, "unknown_observation"),
    ):
        r = client.post(url, json=bad)
        assert r.status_code == 422 and r.json()["code"] == code, (bad, r.text)


def _stored_result(engine, owner_id: str) -> str:  # type: ignore[no-untyped-def]
    result = AnalyticResult(
        kind="test.result",
        title_uz="Sinov natijasi",
        context=DataContext(dataset_id=DS, dataset_label="Sinov", provenance="synthetic_evaluation"),
        params={"dataset_id": DS},
        eligibility=Eligibility(eligible=True),
        method=MethodInfo(method_id="test", version="1", description_uz="Sinov."),
        computed_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    with engine.begin() as conn:
        (stored,) = store_results(
            conn,
            owner_id=owner_id,
            run_id=None,
            tool="test_tool",
            tool_call_id=None,
            results=[result],
            row_cap=50,
        )
    return stored.result_id


def test_analysis_result_evidence_by_result_id(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    other = users.login(client, ["analyst"])
    others_result = _stored_result(engine, other["user"]["id"])
    me = users.login(client, ["analyst"])
    mine = _stored_result(engine, me["user"]["id"])
    case = _create(client, [], title="Natija dalili")
    url = f"{BASE}/cases/{case['id']}/evidence"
    resp = client.post(url, json={"kind": "analysis_result", "title": "Natija", "result_id": mine})
    assert resp.status_code == 201, resp.text
    item = resp.json()
    assert item["data_class"] == "synthetic_evaluation"
    payload = client.get(f"{url}/{item['id']}").json()["payload"]
    assert payload["result_id"] == mine and payload["result"]["tool"] == "test_tool"
    assert evidence_module.content_hash(payload) == item["content_sha256"]
    for bad, code in (
        ({"result_id": others_result}, "unknown_result"),  # owner-scoped: another user's result is unknown
        (
            {"result_id": mine, "service": "price_synchronization", "params": {"dataset_id": DS}},
            "result_or_service",
        ),
        ({"result_id": mine, "params": {"dataset_id": DS}}, "result_or_service"),
        ({}, "result_or_service"),
    ):
        r = client.post(url, json={"kind": "analysis_result", "title": "Natija", **bad})
        assert r.status_code == 422 and r.json()["code"] == code, (bad, r.text)


def test_cases_of_a_signal(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    """GET /cases?signal_key=: the cases linked to a signal (inv.case_signals), with the queue's visibility."""
    users.login(client, ["analyst"])
    linked = make_signal()
    case = _create(client, [linked], title="Signal bo‘yicha qidiruv")
    key = f"test|{linked}"
    found = client.get(f"{BASE}/cases", params={"signal_key": [key, "test|no-such-signal"]}).json()
    assert [c["id"] for c in found["items"]] == [case["id"]] and found["total"] == 1
    assert client.get(f"{BASE}/cases", params={"signal_key": "test|no-such-signal"}).json()["total"] == 0
    users.login(client, ["analyst"])  # another analyst, not a member
    assert client.get(f"{BASE}/cases", params={"signal_key": key}).json()["total"] == 0
    users.login(client, ["reviewer"])  # cases.read_all
    assert [c["id"] for c in client.get(f"{BASE}/cases", params={"signal_key": key}).json()["items"]] == [
        case["id"]
    ]
    too_many = client.get(f"{BASE}/cases", params={"signal_key": [f"k{i}" for i in range(51)]})
    assert too_many.status_code == 422 and too_many.json()["code"] == "too_many_signal_keys"


def test_one_call_maps_many_signals_to_their_cases(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    """matched_signal_keys: which of the requested keys each returned case holds; empty without the filter."""
    users.login(client, ["analyst"])
    a, b, c = make_signal(), make_signal(), make_signal()
    first = _create(client, [a], title="Birinchi signal")
    second = _create(client, [b, c], title="Ikki signal")
    keys = [f"test|{a}", f"test|{b}", "test|no-such-signal"]
    found = client.get(f"{BASE}/cases", params={"signal_key": keys}).json()["items"]
    assert {x["id"]: x["matched_signal_keys"] for x in found} == {
        first["id"]: [f"test|{a}"],
        second["id"]: [f"test|{b}"],  # c is linked but was not requested
    }
    queue = client.get(f"{BASE}/cases").json()["items"]
    assert queue and all(x["matched_signal_keys"] == [] for x in queue)
    assert client.get(f"{BASE}/cases/{second['id']}").json()["matched_signal_keys"] == []


def test_a_case_keeps_the_scope_it_was_opened_from(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    """entity_ids and market_id as given (deduplicated, never derived from the signals), in the detail and queue."""
    users.login(client, ["analyst"])
    market = "district:toshkent_shahri:1726290"
    scoped = _create(client, [], title="Hudud bo‘yicha", entity_ids=["E-1", " E-1 ", "E-2"], market_id=market)
    assert scoped["entity_ids"] == ["E-1", "E-2"] and scoped["market_id"] == market
    listed = {x["id"]: x for x in client.get(f"{BASE}/cases").json()["items"]}
    assert (
        listed[scoped["id"]]["entity_ids"] == ["E-1", "E-2"] and listed[scoped["id"]]["market_id"] == market
    )
    from_signal = _create(client, [make_signal()], title="Signal bo‘yicha")
    assert from_signal["entity_ids"] == [] and from_signal["market_id"] is None  # not derived
    for bad in (
        {"entity_ids": [f"E-{i}" for i in range(51)]},
        {"entity_ids": [""]},
        {"market_id": "x" * 121},
    ):
        resp = client.post(f"{BASE}/cases", json={"title": "Noto‘g‘ri", "summary": "Doira.", **bad})
        assert resp.status_code == 422, bad

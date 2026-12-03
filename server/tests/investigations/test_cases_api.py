"""Investigation workspace through the API: lifecycle and decisions, visibility, signal links, members, notes,
data class families, frozen evidence, attachments, reports and the event history."""

from __future__ import annotations

import re
from typing import Any

import pytest
from inv_helpers import drain, job_result
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from xray.db.schema import ana, audit
from xray.db.schema.inv import evidence_items
from xray.modules.investigations import evidence as evidence_module
from xray.warehouse.testing import TRUTH

BASE = "/api/v1"
pytestmark = pytest.mark.usefixtures("inv_snapshot")


def _case(client, signal_ids: list[str], title: str = "Shakar narxi o‘sishi") -> dict[str, Any]:  # type: ignore[no-untyped-def]
    resp = client.post(
        f"{BASE}/cases",
        json={"title": title, "summary": "Signal bo‘yicha tekshiruv.", "signal_ids": signal_ids},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _status(client, case_id: str, to: str, rationale: str = "Asos matni.") -> Any:  # type: ignore[no-untyped-def]
    return client.post(f"{BASE}/cases/{case_id}/status", json={"to": to, "rationale": rationale})


def _signal_state(engine, key: str) -> tuple[str, Any]:  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        row = conn.execute(
            select(ana.signal_states.c.status, ana.signal_states.c.case_id).where(
                ana.signal_states.c.signal_key == key
            )
        ).one()
    return row.status, str(row.case_id)


def test_lifecycle_and_decisions(client, users, engine, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    analyst = users.login(client, ["analyst"])
    picked = [s for s in fixture_signals if s["kind"] != "insufficient_data"][:2]
    case = _case(client, [str(s["id"]) for s in picked])
    assert re.fullmatch(r"TK-\d{4}-\d{4}", case["number"])
    assert case["status"] == "open" and case["lead"]["username"] == analyst["user"]["username"]
    assert case["dataset_id"] == TRUTH.daily_dataset and len(case["signals"]) == 2
    assert case["allowed_transitions"] == ["in_review"]  # closing without action is a decision
    assert case["permissions"] == ["edit"]
    assert _signal_state(engine, picked[0]["signal_key"]) == ("reviewing", case["id"])

    assert _status(client, case["id"], "in_review").json()["status"] == "in_review"
    denied = _status(client, case["id"], "escalated")
    assert denied.status_code == 403 and denied.json()["code"] == "decision_permission"
    invalid = _status(client, case["id"], "open")
    assert invalid.status_code == 409 and invalid.json()["code"] == "invalid_transition"

    users.login(client, ["reviewer"])  # cases.read_all and cases.decide, not a member
    escalated = _status(client, case["id"], "escalated", "Ikki manbadan tasdiq bor.").json()
    assert escalated["status"] == "escalated"
    assert any(
        n["kind"] == "decision_rationale" and n["body"] == "Ikki manbadan tasdiq bor."
        for n in escalated["notes"]
    )
    assert _signal_state(engine, picked[0]["signal_key"])[0] == "escalated"
    closed = _status(client, case["id"], "closed_no_action", "Mavsumiy omil bilan izohlanadi.").json()
    assert closed["status"] == "closed_no_action" and closed["closed_at"] is not None
    assert closed["outcome_rationale"] == "Mavsumiy omil bilan izohlanadi."
    assert closed["allowed_transitions"] == ["in_review"] and "edit" not in closed["permissions"]
    assert _signal_state(engine, picked[0]["signal_key"])[0] == "dismissed"

    users.login(client, ["investigator"])
    note = client.post(f"{BASE}/cases/{case['id']}/notes", json={"body": "x"})
    assert note.status_code == 404  # not a member, no read_all: the case does not exist for them

    users.login(client, ["reviewer"])
    reopened = _status(client, case["id"], "in_review", "Yangi ma’lumot keldi.").json()
    assert (
        reopened["status"] == "in_review"
        and reopened["closed_at"] is None
        and reopened["outcome_rationale"] is None
    )


def test_visibility(client, users, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    case = _case(client, [], "Qo‘lda ochilgan tekshiruv")
    users.login(client, ["analyst"])  # another analyst
    assert client.get(f"{BASE}/cases/{case['id']}").status_code == 404
    assert case["id"] not in {
        c["id"] for c in client.get(f"{BASE}/cases", params={"limit": 200}).json()["items"]
    }
    users.login(client, ["auditor"])  # reads every case, changes none
    assert client.get(f"{BASE}/cases/{case['id']}").json()["permissions"] == []
    assert client.patch(f"{BASE}/cases/{case['id']}", json={"title": "Boshqa"}).status_code == 403
    assert client.get(f"{BASE}/cases/not-a-uuid").status_code == 404


def test_a_signal_is_never_in_two_open_cases(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    signal = make_signal()
    first = _case(client, [signal])
    second = client.post(f"{BASE}/cases", json={"title": "Ikkinchi", "summary": "s", "signal_ids": [signal]})
    assert second.status_code == 409 and second.json()["case_numbers"] == [first["number"]]
    users.login(client, ["reviewer"])
    assert _status(client, first["id"], "closed_no_action").status_code == 200
    users.login(client, ["analyst"])
    other = _case(client, [signal], "Yangi tekshiruv")
    users.login(client, ["reviewer"])
    reopen = _status(client, first["id"], "in_review")
    assert reopen.status_code == 409 and reopen.json()["case_numbers"] == [other["number"]]


def test_members_and_one_lead(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    colleague = client.get(f"{BASE}/auth/session").json()["user"]
    lead = users.login(client, ["investigator"])
    case = _case(client, [], "A’zolar sinovi")
    assignable = {u["id"] for u in client.get(f"{BASE}/cases/assignable-users").json()}
    assert {colleague["id"], lead["user"]["id"]} <= assignable
    added = client.post(
        f"{BASE}/cases/{case['id']}/members", json={"user_id": colleague["id"], "role": "analyst"}
    )
    assert added.status_code == 200, added.text
    handed = client.post(
        f"{BASE}/cases/{case['id']}/members", json={"user_id": colleague["id"], "role": "lead"}
    ).json()
    roles = {m["user"]["id"]: m["role"] for m in handed["members"]}
    assert (
        roles == {colleague["id"]: "lead", lead["user"]["id"]: "analyst"}
        and handed["lead"]["id"] == colleague["id"]
    )
    removing_lead = client.delete(f"{BASE}/cases/{case['id']}/members/{colleague['id']}")
    assert removing_lead.status_code == 409 and removing_lead.json()["code"] == "lead_required"
    users.login(client, ["auditor"])
    auditor = client.get(f"{BASE}/auth/session").json()["user"]
    users.login(client, ["investigator"])  # an investigator who is not a member
    assert (
        client.post(
            f"{BASE}/cases/{case['id']}/members", json={"user_id": auditor["id"], "role": "observer"}
        ).status_code
        == 404
    )


def test_member_roles_need_matching_permissions(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["auditor"])
    auditor = client.get(f"{BASE}/auth/session").json()["user"]
    users.login(client, ["investigator"])
    case = _case(client, [], "Vazifalar")
    as_lead = client.post(
        f"{BASE}/cases/{case['id']}/members", json={"user_id": auditor["id"], "role": "lead"}
    )
    assert as_lead.status_code == 422 and as_lead.json()["code"] == "member_lacks_permission"
    as_observer = client.post(
        f"{BASE}/cases/{case['id']}/members", json={"user_id": auditor["id"], "role": "observer"}
    )
    assert as_observer.status_code == 200


def test_notes_are_append_only_with_one_correction_each(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    colleague = client.get(f"{BASE}/auth/session").json()["user"]
    users.login(client, ["investigator"])
    case = _case(client, [], "Izohlar")
    client.post(f"{BASE}/cases/{case['id']}/members", json={"user_id": colleague["id"], "role": "analyst"})
    url = f"{BASE}/cases/{case['id']}/notes"
    first = client.post(url, json={"body": "Birinchi izoh."}).json()
    fixed = client.post(url, json={"body": "Tuzatilgan izoh.", "supersedes_id": first["id"]})
    assert fixed.status_code == 201 and fixed.json()["supersedes_id"] == first["id"]
    again = client.post(url, json={"body": "Yana.", "supersedes_id": first["id"]})
    assert again.status_code == 409 and again.json()["code"] == "note_already_superseded"
    for bad, code in (
        ({"kind": "alternative_explanation", "body": "Valyuta kursi."}, "factor_required"),
        ({"body": "x", "factor": "exchange_rate", "factor_status": "tested"}, "factor_outside_alternative"),
        ({"kind": "decision_rationale", "body": "x"}, "decision_rationale_via_status"),
    ):
        resp = client.post(url, json=bad)
        assert resp.status_code == 422 and resp.json()["code"] == code, bad
    alt = client.post(
        url,
        json={
            "kind": "alternative_explanation",
            "body": "Kurs o‘zgarishi.",
            "factor": "exchange_rate",
            "factor_status": "tested",
        },
    )
    assert alt.status_code == 201
    assert client.post(url, json={"kind": "review_comment", "body": "x"}).status_code == 403  # reviewers only
    users.login(client, ["reviewer"])
    detail = client.get(f"{BASE}/cases/{case['id']}").json()
    assert [n["body"] for n in detail["notes"]][:2] == ["Birinchi izoh.", "Tuzatilgan izoh."]


def test_data_class_families_never_mix(client, users, make_signal) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    observed = make_signal(provenance="observed_public")
    synthetic = make_signal(provenance="synthetic_evaluation")
    estimated = make_signal(provenance="estimated_parameters")
    mixed = client.post(
        f"{BASE}/cases", json={"title": "Aralash", "summary": "s", "signal_ids": [observed, synthetic]}
    )
    assert mixed.status_code == 422 and mixed.json()["code"] == "mixed_data_class"
    case = _case(client, [observed])
    assert client.post(f"{BASE}/cases/{case['id']}/signals", json={"signal_id": estimated}).status_code == 200
    late = client.post(f"{BASE}/cases/{case['id']}/signals", json={"signal_id": synthetic})
    assert late.status_code == 422 and late.json()["code"] == "mixed_data_class"


def test_analysis_result_evidence_is_frozen(client, users, engine, make_signal) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    case = _case(client, [make_signal(provenance="synthetic_evaluation")])
    url = f"{BASE}/cases/{case['id']}/evidence"
    body = {
        "kind": "analysis_result",
        "title": "Narx sinxronligi",
        "service": "price_synchronization",
        "params": {"dataset_id": TRUTH.dataset_id},
    }
    resp = client.post(url, json=body)
    assert resp.status_code == 201, resp.text
    item = resp.json()
    assert item["data_class"] == "synthetic_evaluation" and item["snapshot_id"] == "snp_investigations"
    detail = client.get(f"{url}/{item['id']}").json()
    assert detail["payload"]["service"] == "price_synchronization"
    assert evidence_module.content_hash(detail["payload"]) == item["content_sha256"]
    for bad, code in (
        ({**body, "service": "no_such_service"}, "unknown_service"),
        ({**body, "params": {"dataset_id": TRUTH.dataset_id, "unexpected": 1}}, "invalid_service_params"),
        ({**body, "service": "price_history"}, "service_unavailable"),
    ):
        r = client.post(url, json=bad)
        assert r.status_code == 422 and r.json()["code"] == code, (bad, r.text)
    with engine.connect() as conn, pytest.raises(DBAPIError, match="append-only"):
        conn.execute(evidence_items.update().where(evidence_items.c.id == item["id"]).values(title="changed"))


def test_attachments(client, users, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    case = _case(client, [], "Ilovalar")
    url = f"{BASE}/cases/{case['id']}/attachments"
    pdf = b"%PDF-1.4\n%sinov\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    ok = client.post(
        url,
        files={"file": ("xat.pdf", pdf, "application/octet-stream")},
        data={"title": "Rasmiy xat", "data_class": "observed_authorized"},
    )
    assert ok.status_code == 201, ok.text
    item = ok.json()
    assert item["media_type"] == "application/pdf" and item["data_class"] == "observed_authorized"
    download = client.get(f"{BASE}/cases/{case['id']}/evidence/{item['id']}/download")
    assert (
        download.content == pdf
        and download.headers["content-disposition"] == 'attachment; filename="xat.pdf"'
    )
    exe = client.post(
        url,
        files={"file": ("a.pdf", b"MZ\x90\x00\x03", "application/pdf")},
        data={"title": "Fayl", "data_class": "observed_authorized"},
    )
    assert exe.status_code == 422 and exe.json()["code"] == "unsupported_attachment"
    monkeypatch.setattr(evidence_module, "MAX_ATTACHMENT_BYTES", 10)
    big = client.post(
        url,
        files={"file": ("b.txt", b"x" * (70 * 1024), "text/plain")},
        data={"title": "Katta", "data_class": "observed_authorized"},
    )
    assert big.status_code == 422 and big.json()["code"] == "attachment_too_large"
    no_class = client.post(url, files={"file": ("c.txt", b"matn", "text/plain")}, data={"title": "Sinf yo‘q"})
    assert no_class.status_code == 422 and no_class.json()["code"] == "invalid_data_class"


def test_report(client, users, engine, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["investigator"])
    case = _case(client, [str(fixture_signals[-1]["id"])], "<script>alert(1)</script> hisobot")
    client.post(f"{BASE}/cases/{case['id']}/notes", json={"body": "Izoh <b>qalin</b>."})
    job = client.post(f"{BASE}/cases/{case['id']}/reports")
    assert job.status_code == 202
    assert drain(engine) == ["succeeded"], job_result(engine, job.json()["job_id"])
    [report] = client.get(f"{BASE}/cases/{case['id']}/reports").json()
    assert (
        report["data_classes"] == ["synthetic_evaluation"] and report["snapshot_id"] == "snp_investigations"
    )
    download = client.get(f"{BASE}/reports/{report['id']}/download")
    assert download.status_code == 200 and "default-src 'none'" in download.headers["content-security-policy"]
    html = download.text
    assert "Statistik signal huquqiy xulosa emas" in html and case["number"] in html
    assert "<script>" not in html and "&lt;script&gt;" in html and "&lt;b&gt;qalin" in html
    assert "Sintetik baholash" in html and "chakana narx emas" in html
    assert fixture_signals[-1]["title"] in html
    users.login(client, ["analyst"])  # cases.export missing
    assert client.get(f"{BASE}/reports/{report['id']}/download").status_code == 403


def test_events_and_audit(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    case = _case(client, [], "Hodisalar")
    client.patch(f"{BASE}/cases/{case['id']}", json={"priority": "high"})
    client.post(f"{BASE}/cases/{case['id']}/notes", json={"body": "Izoh."})
    types = [e["type"] for e in client.get(f"{BASE}/cases/{case['id']}/events").json()]
    assert types == ["created", "updated", "note_added"]
    with engine.connect() as conn:
        actions = (
            conn.execute(
                select(audit.events.c.action)
                .where(audit.events.c.resource_type == "case", audit.events.c.resource_id == case["id"])
                .order_by(audit.events.c.id)
            )
            .scalars()
            .all()
        )
        assert actions == ["case.created", "case.updated", "case.note_added"]
        with pytest.raises(DBAPIError, match="append-only"):
            conn.execute(text("DELETE FROM inv.case_events WHERE case_id = :c"), {"c": case["id"]})


def test_queue_filters(client, users) -> None:  # type: ignore[no-untyped-def]
    me = users.login(client, ["analyst"])
    high = _case(client, [], "Yuqori ustuvor navbat sinovi")
    client.patch(f"{BASE}/cases/{high['id']}", json={"priority": "high"})
    low = _case(client, [], "Past ustuvor navbat sinovi")
    client.patch(f"{BASE}/cases/{low['id']}", json={"priority": "low"})
    page = client.get(f"{BASE}/cases", params={"q": "navbat sinovi"}).json()
    assert [c["id"] for c in page["items"]] == [high["id"], low["id"]] and page["total"] == 2
    assert [
        c["id"]
        for c in client.get(f"{BASE}/cases", params={"q": "navbat", "priority": "low"}).json()["items"]
    ] == [low["id"]]
    mine = client.get(f"{BASE}/cases", params={"assignee": "me", "q": "navbat"}).json()["items"]
    assert {c["lead"]["id"] for c in mine} == {me["user"]["id"]}
    assert (
        client.get(f"{BASE}/cases", params={"status": "closed_referred", "q": "navbat"}).json()["total"] == 0
    )
    assert (
        client.get(f"{BASE}/cases", params={"q": "100%_"}).json()["total"] == 0
    )  # LIKE wildcards are literal

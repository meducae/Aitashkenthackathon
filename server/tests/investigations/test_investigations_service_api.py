"""The stable service API (investigations/api.py) used by other modules: the same permission and access checks as the
HTTP routes, a case found before one is created, every evidence kind, namespaced external events, members and status."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from sqlalchemy import select

from xray.contracts.investigations import CaseCreate, EvidenceCreate, MemberAdd, NoteCreate, StatusChange
from xray.core.errors import Conflict, Forbidden, NotFound, UnprocessableData
from xray.core.schemas import Provenance
from xray.db.schema import audit, iam, inv
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations import api, report
from xray.modules.investigations.evidence import content_hash
from xray.warehouse.access import context_for

pytestmark = pytest.mark.usefixtures("inv_snapshot")


@pytest.fixture()
def actor(engine, users) -> Callable[[list[str]], api.Actor]:  # type: ignore[no-untyped-def]
    def make(roles: list[str]) -> api.Actor:
        username = users.create(roles)
        with engine.connect() as conn:
            uid = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one()
        return api.Actor(user_id=uid, username=username, permissions=permissions_for(roles))

    return make


def _create(
    engine, who: api.Actor, signal_ids: list[str], title: str = "API orqali tekshiruv"
) -> api.CaseDetail:  # type: ignore[no-untyped-def,name-defined]
    with engine.begin() as conn:
        return api.create_case(
            conn, who, CaseCreate(title=title, summary="Gipoteza uchun.", signal_ids=signal_ids)
        )


def test_a_case_is_found_before_one_is_created(engine, actor, make_signal) -> None:  # type: ignore[no-untyped-def]
    analyst, other, viewer = actor(["analyst"]), actor(["analyst"]), actor(["auditor"])
    signal = make_signal()
    key = f"test|{signal}"
    with engine.connect() as conn:
        assert api.open_case_for_signal(conn, analyst, key) is None
    case = _create(engine, analyst, [signal])
    assert case.lead is not None and case.lead.id == str(analyst.user_id)
    with engine.connect() as conn:
        found = api.open_case_for_signal(conn, analyst, key)
        assert found is not None and found.id == case.id and found.matched_signal_keys == [key]
        assert api.open_case_for_signal(conn, other, key) is None  # not a member: the case is not visible
        assert [c.id for c in api.cases_for_signals(conn, viewer, [key])] == [case.id]  # cases.read_all
        assert api.get_case(conn, analyst, UUID(case.id)).priority_assessment.tier == "medium"
        with pytest.raises(NotFound):
            api.get_case(conn, other, UUID(case.id))
    with pytest.raises(Conflict) as twice:
        _create(engine, other, [signal])
    assert twice.value.code == "signal_in_open_case"
    with pytest.raises(Forbidden) as denied:
        _create(engine, viewer, [])
    assert denied.value.code == "permission_denied"


def test_evidence_of_each_kind_through_the_api(engine, actor, fixture_signals) -> None:  # type: ignore[no-untyped-def]
    analyst = actor(["analyst"])
    case = _create(engine, analyst, [], "API dalillari")
    signal = fixture_signals[3]
    ids = list(signal["evidence_refs"].get("observation_ids", []))[:2]
    assert ids
    ctx = context_for(None)
    try:
        with engine.begin() as conn:
            pinned = api.add_evidence(
                conn,
                ctx,
                analyst,
                UUID(case.id),
                EvidenceCreate(kind="signal_snapshot", title="Signal", signal_id=str(signal["id"])),
            )
            rows = api.add_evidence(
                conn,
                ctx,
                analyst,
                UUID(case.id),
                EvidenceCreate(
                    kind="observation_set",
                    title="Kuzatuvlar",
                    dataset_id=signal["dataset_id"],
                    observation_ids=ids,
                ),
            )
        assert pinned.kind == "signal_snapshot" and rows.kind == "observation_set"
        assert pinned.data_class == rows.data_class == signal["provenance"]
        with engine.begin() as conn, pytest.raises(UnprocessableData) as both:
            api.add_evidence(
                conn,
                ctx,
                analyst,
                UUID(case.id),
                EvidenceCreate(
                    kind="analysis_result", title="Ikki shakl", result_id="r", service="price_synchronization"
                ),
            )
        assert both.value.code == "result_or_service"
        with engine.begin() as conn:
            attached = api.add_attachment(
                conn,
                analyst,
                UUID(case.id),
                data=b"sana,narx\n2025-03-03,100\n",
                filename="jadval.csv",
                title="Tahlilchi jadvali",
                data_class=signal["provenance"],
            )
        assert attached.kind == "attachment" and attached.data_class == signal["provenance"]
        with engine.begin() as conn, pytest.raises(UnprocessableData) as unknown:
            api.add_attachment(
                conn, analyst, UUID(case.id), data=b"x", filename="a.txt", title="Fayl", data_class="market"
            )
        assert unknown.value.code == "invalid_data_class"
    finally:
        ctx.close()


def test_external_events_are_namespaced_recorded_and_audited(engine, actor) -> None:  # type: ignore[no-untyped-def]
    analyst, outsider = actor(["analyst"]), actor(["analyst"])
    case = _create(engine, analyst, [], "Gipoteza hodisalari")
    cid = UUID(case.id)
    with engine.begin() as conn:
        api.record_event(
            conn,
            analyst,
            cid,
            "hypothesis.reviewed",
            {"hypothesis_id": "h-1", "verdict": "rad", "on": date(2026, 12, 2)},
        )
    with engine.connect() as conn:
        events = api.case_events(conn, analyst, cid)
        reviewed = [e for e in events if e.type == "hypothesis.reviewed"]
        assert len(reviewed) == 1 and reviewed[0].data == {
            "hypothesis_id": "h-1",
            "verdict": "rad",
            "on": "2026-12-02",
        }
        logged = (
            conn.execute(select(audit.events.c.action).where(audit.events.c.resource_id == case.id))
            .scalars()
            .all()
        )
        assert "case.hypothesis.reviewed" in logged
    for bad in ("status_changed", "hypothesis.", "evidence_added", "hypothesis." + "x" * 80):
        with engine.begin() as conn, pytest.raises(UnprocessableData) as refused:
            api.record_event(conn, analyst, cid, bad, {})
        assert refused.value.code == "invalid_event_type"
    with engine.begin() as conn, pytest.raises(NotFound):
        api.record_event(conn, outsider, cid, "hypothesis.reviewed", {})


def test_members_notes_and_status_through_the_api(engine, actor) -> None:  # type: ignore[no-untyped-def]
    lead, analyst = actor(["investigator"]), actor(["analyst"])
    case = _create(engine, lead, [], "A’zolar va holat")
    cid = UUID(case.id)
    with engine.begin() as conn, pytest.raises(Forbidden) as no_assign:
        api.add_member(conn, analyst, cid, MemberAdd(user_id=str(analyst.user_id), role="analyst"))
    assert no_assign.value.code == "permission_denied"
    with engine.begin() as conn:
        detail = api.add_member(conn, lead, cid, MemberAdd(user_id=str(analyst.user_id), role="analyst"))
        assert {m.user.id for m in detail.members} == {str(lead.user_id), str(analyst.user_id)}
        note = api.add_note(conn, analyst, cid, NoteCreate(body="Gipoteza tekshirildi."))
        assert note.created_by.id == str(analyst.user_id)
        moved = api.change_status(
            conn, lead, cid, StatusChange(to="in_review", rationale="Ko‘rib chiqiladi.")
        )
        assert moved.status == "in_review"
        removed = api.remove_member(conn, lead, cid, str(analyst.user_id))
        assert {m.user.id for m in removed.members} == {str(lead.user_id)}
    with engine.connect() as conn, pytest.raises(NotFound):
        api.get_case(conn, analyst, cid)  # no longer a member


def test_require_case_is_the_routes_access_check(engine, actor) -> None:  # type: ignore[no-untyped-def]
    analyst, outsider, auditor = actor(["analyst"]), actor(["analyst"]), actor(["auditor"])
    case = _create(engine, analyst, [], "Kirish tekshiruvi")
    cid = UUID(case.id)
    with engine.connect() as conn:
        row = api.require_case(conn, analyst, cid, "edit")
        assert set(row) == set(api.CASE_ROW_FIELDS)
        assert row["id"] == cid and row["number"] == case.number and row["status"] == "open"
        assert row["data_class"] is None
        assert row["entity_ids"] == [] and row["market_id"] is None
        with pytest.raises(TypeError):
            row["status"] = "closed_no_action"  # type: ignore[index]
        assert api.require_case(conn, auditor, cid, "read")["number"] == case.number  # cases.read_all
        with pytest.raises(Forbidden) as no_edit:
            api.require_case(conn, auditor, cid, "edit")
        assert no_edit.value.code == "permission_denied"
        with pytest.raises(NotFound) as hidden:
            api.require_case(conn, outsider, cid, "read")
        assert hidden.value.code == "case_not_found"
    with engine.begin() as conn:
        conn.execute(inv.cases.update().where(inv.cases.c.id == cid).values(status="closed_no_action"))
    with engine.connect() as conn:
        assert api.require_case(conn, analyst, cid, "read")["status"] == "closed_no_action"
        with pytest.raises(Conflict) as closed:
            api.require_case(conn, analyst, cid, "edit")
        assert closed.value.code == "case_closed"


def test_a_case_class_fixed_at_creation_binds_what_is_added(engine, actor, make_signal) -> None:  # type: ignore[no-untyped-def]
    analyst = actor(["analyst"])
    observed = make_signal(provenance="observed_public")
    with engine.begin() as conn, pytest.raises(UnprocessableData) as mixed_at_creation:
        api.create_case(
            conn,
            analyst,
            CaseCreate(
                title="Aralash",
                summary="Sintetik.",
                signal_ids=[observed],
                data_class=Provenance.synthetic_evaluation,
            ),
        )
    assert mixed_at_creation.value.code == "mixed_data_class"
    with engine.begin() as conn:
        case = api.create_case(
            conn,
            analyst,
            CaseCreate(
                title="Sintetik baholash", summary="Ssenariy 9.", data_class=Provenance.synthetic_evaluation
            ),
        )
    cid = UUID(case.id)
    assert case.data_classes == ["synthetic_evaluation"] and case.signals == []
    with engine.connect() as conn:
        assert api.case_classes(conn, cid) == {"synthetic_evaluation"}
        assert api.require_case(conn, analyst, cid, "read")["data_class"] == "synthetic_evaluation"
        created = [e for e in api.case_events(conn, analyst, cid) if e.type == "created"]
        assert created[0].data["data_class"] == "synthetic_evaluation"
    with engine.begin() as conn, pytest.raises(UnprocessableData) as mixed_link:
        api.link_signal(conn, analyst, cid, observed)
    assert mixed_link.value.code == "mixed_data_class"
    record = {
        "title": "Hujjat",
        "document_sha256": "a" * 64,
        "rows": [{"kind": "promotion", "discount": "10"}],
    }
    with engine.begin() as conn, pytest.raises(UnprocessableData) as mixed_doc:
        api.add_document_evidence(conn, analyst, cid, data_class="observed_public", **record)  # type: ignore[arg-type]
    assert mixed_doc.value.code == "mixed_data_class"
    with engine.begin() as conn:
        synthetic = make_signal(provenance="synthetic_evaluation")
        assert api.link_signal(conn, analyst, cid, synthetic).data_classes == ["synthetic_evaluation"]


def test_document_evidence_is_frozen_and_reported(engine, actor) -> None:  # type: ignore[no-untyped-def]
    analyst = actor(["analyst"])
    case = _create(engine, analyst, [], "Tashqi hujjat")
    cid = UUID(case.id)
    rows = [
        {"kind": "promotion", "product": "Shakar", "discount_percent": 10},
        {"kind": "cost", "product": "Shakar", "item": "<transport>", "amount": "1200"},
    ]
    with engine.begin() as conn:
        out = api.add_document_evidence(
            conn,
            analyst,
            cid,
            title="Aksiya bayonnomasi",
            data_class="observed_public",
            document_sha256="0" * 63 + "f",
            rows=rows,
            file_name="aksiya.pdf",
        )
    assert out.kind == "external_document" and out.data_class == "observed_public" and out.snapshot_id is None
    with engine.connect() as conn:
        stored = conn.execute(
            select(inv.evidence_items.c.payload, inv.evidence_items.c.content_sha256).where(
                inv.evidence_items.c.id == UUID(out.id)
            )
        ).one()
        assert stored.payload == {
            "document": {"sha256": "0" * 63 + "f", "file_name": "aksiya.pdf"},
            "rows": rows,
        }
        assert stored.content_sha256 == content_hash(stored.payload)
        html, classes = report.render(conn, cid, analyst, None, datetime(2026, 12, 2, tzinfo=UTC))
    assert classes == ["observed_public"]
    assert "aksiya.pdf" in html and "0" * 63 + "f" in html and "2 qator" in html
    assert "&lt;transport&gt;" in html and "<transport>" not in html
    for bad, code in [
        ({"document_sha256": "ABC"}, "invalid_document_sha256"),
        ({"data_class": "market"}, "invalid_data_class"),
        ({"rows": [{"kind": "cost"}] * (api.MAX_DOCUMENT_ROWS + 1)}, "too_many_document_rows"),
        ({"rows": ["not an object"]}, "invalid_document_rows"),
        ({"title": "X"}, "title_required"),
    ]:
        args = {
            "title": "Hujjat",
            "data_class": "observed_public",
            "document_sha256": "a" * 64,
            "rows": [],
            **bad,
        }
        with engine.begin() as conn, pytest.raises(UnprocessableData) as refused:
            api.add_document_evidence(conn, analyst, cid, **args)  # type: ignore[arg-type]
        assert refused.value.code == code

"""Lead-owned contract and platform details: chart scenario role, source-ref truncation flag, as-of on the screening
requests, typed audit-chain verification, the creating admin's name in the audit trail, analysts' upload permission."""

from __future__ import annotations

from datetime import date

from sqlalchemy import text

from xray.contracts.analytics import (
    ParallelMovementsRequest,
    ResidualCorrelationRequest,
    SynchronizationRequest,
)
from xray.contracts.charts import SeriesRole
from xray.contracts.results import SourceRef
from xray.core.schemas import Provenance
from xray.modules.iam.permissions import PERMISSIONS, ROLES


def test_scenario_is_a_chart_series_role() -> None:
    assert SeriesRole("scenario") is SeriesRole.scenario


def test_source_ref_says_when_its_id_list_is_shortened() -> None:
    ref = SourceRef(dataset_id="d", provenance=Provenance.observed_public)
    assert ref.observation_ids_truncated is False
    assert SourceRef(
        dataset_id="d",
        provenance=Provenance.observed_public,
        observation_ids=["a"],
        observation_count=9,
        observation_ids_truncated=True,
    ).observation_ids_truncated


def test_screening_requests_take_an_as_of_cutoff() -> None:
    for model in (SynchronizationRequest, ResidualCorrelationRequest, ParallelMovementsRequest):
        assert model(dataset_id="d").as_of is None
        assert model(dataset_id="d", as_of="2026-11-25").as_of == date(2026, 11, 25)


def test_analysts_may_upload_their_own_observations() -> None:
    assert "observations.submit" in PERMISSIONS
    for role in ("analyst", "investigator"):
        assert "observations.submit" in ROLES[role].permissions
    assert "observations.submit" not in ROLES["reviewer"].permissions


def test_audit_verification_is_typed_and_user_creation_names_its_actor(client, users, engine) -> None:
    admin = users.login(client, ["admin"])
    headers = {"X-CSRF-Token": admin["csrf_token"]}
    verified = client.get("/api/v1/admin/audit/verify")
    assert verified.status_code == 200
    body = verified.json()
    assert set(body) == {"ok", "checked", "broken_at"}
    assert body["ok"] is True and body["broken_at"] is None and body["checked"] >= 1

    created = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "username": "lead.contracts.check",
            "display_name": "Lead contracts check",
            "password": "correct-horse-battery-42",
            "roles": ["analyst"],
        },
    )
    assert created.status_code == 201, created.text
    with engine.connect() as conn:
        details = conn.execute(
            text(
                "SELECT details FROM audit.events WHERE action = 'iam.user_created' "
                "AND details->>'username' = 'lead.contracts.check'"
            )
        ).scalar_one()
    assert details["actor_username"] == admin["user"]["username"]


def test_a_denial_recorded_inside_a_handler_reaches_the_audit_trail(engine) -> None:
    from xray.modules.iam.deps import record_denial

    record_denial(
        actor_id=None,
        actor_username="lead.denial.check",
        resource_type="service",
        resource_id="investigations.add_evidence",
        permission="cases.edit",
    )
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT outcome, resource_type, resource_id, details FROM audit.events "
                "WHERE action = 'authz.denied' AND actor_username = 'lead.denial.check'"
            )
        ).one()
    assert row.outcome == "denied" and row.resource_type == "service"
    assert row.resource_id == "investigations.add_evidence"
    assert row.details == {"reason": "missing_permission", "permission": "cases.edit"}

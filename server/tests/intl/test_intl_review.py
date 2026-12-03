"""Operational state in PostgreSQL: seeding is idempotent, gather() reads the newest decision, decisions are append-only
and audited, and the routes keep their permissions."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError

from xray.db.schema import ana, audit
from xray.db.schema import intl as t
from xray.modules.intl import seed, snapshot
from xray.modules.intl.testing import REFERENCE_DIR
from xray.warehouse import access

API = "/api/v1/intl"


@pytest.fixture(scope="module")
def seeded(engine) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        first = seed.seed(conn, REFERENCE_DIR).as_dict()
    with engine.begin() as conn:
        second = seed.seed(conn, REFERENCE_DIR).as_dict()
    return {"first": first, "second": second}


def test_seed_is_idempotent(seeded: dict[str, Any]) -> None:
    first, second = seeded["first"], seeded["second"]
    # The database is shared by the session: a first run may find rows of an earlier module, never fewer.
    assert second == {"matches_added": 0, "decisions_added": 0, "vat_added": 0, "ppp_added": 0, "skipped": []}
    assert first["skipped"] == []


def test_gather_reads_matches_vat_and_ppp(engine, seeded: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        inputs = snapshot.gather(conn)
    by_product = {m["product_id"]: m for m in inputs.matches if m["source_id"] == "kz_stat_retail"}
    assert len(by_product) == 19
    assert by_product["sugar"]["status"] == "approved" and by_product["sugar"]["origin"] == "curated"
    assert by_product["rice"]["status"] == "needs_review"
    assert by_product["milk_fresh"]["status"] == "rejected"
    vat = {(v["country"], v["scope"]): v for v in inputs.vat}
    assert (
        vat[("UZ", "standard")]["status"] == "verified" and str(vat[("UZ", "standard")]["rate"]) == "12.000"
    )
    assert vat[("KZ", "standard")]["rate"] is None
    assert {p["country"] for p in inputs.ppp} == {"UZ", "KZ", "KG", "RU", "TJ"}
    described = inputs.describe()
    assert described["matches"] == len(inputs.matches) and len(described["ppp_documents"]) == 1


def test_match_tables_are_append_only(engine, seeded: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(update(t.match_decisions).values(reason_uz="o‘zgartirilgan sabab matni"))
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(delete(t.product_matches))
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(update(t.vat_rates).values(rate=20))


def test_a_verified_vat_rate_needs_its_source(engine) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(
            insert(t.vat_rates).values(
                id=uuid.uuid4(), country="KZ", scope="standard", rate=12, product_ids=[], status="verified",
                legal_reference="test", source_url=None, quote=None, content_sha256=secrets.token_hex(32),
            )
        )  # fmt: skip


@pytest.fixture(scope="module")
def api(engine, intl_world_path: Path) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    """A fresh application with the intl router mounted (app_modules registers "intl" at the lead's merge) and the
    test world registered as the current snapshot."""
    from xray.app import create_app
    from xray.modules.intl.router import router

    app: FastAPI = create_app()
    if not any(getattr(r, "path", "").startswith(API) for r in app.routes):
        app.include_router(router, prefix="/api/v1")
    snapshot_id = f"snp_intl_{secrets.token_hex(4)}"
    with engine.begin() as conn:
        previous = conn.execute(
            select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)
        ).scalar_one_or_none()
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(
            insert(ana.snapshots).values(
                id=snapshot_id, status="ready", code_version="test", inputs={}, path=str(intl_world_path),
                is_current=True,
            )
        )  # fmt: skip
    access.invalidate_cache()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        with engine.begin() as conn:
            conn.execute(delete(ana.snapshots).where(ana.snapshots.c.id == snapshot_id))
            if previous is not None:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        access.invalidate_cache()


def test_benchmarks_route_needs_market_read(api: TestClient, users) -> None:  # type: ignore[no-untyped-def]
    api.cookies.clear()
    assert api.get(f"{API}/benchmarks", params={"product_id": "sugar"}).status_code == 401
    users.login(api, [])  # every role carries market.read; a user without roles does not
    assert api.get(f"{API}/benchmarks", params={"product_id": "sugar"}).status_code == 403
    users.login(api, ["analyst"])
    resp = api.get(
        f"{API}/benchmarks", params={"product_id": "sugar", "period": "2026-10-01", "country": ["KZ"]}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["kind"] == "intl.benchmark" and body["requested_period"] == "2026-10-01"
    astana = next(c for c in body["comparisons"] if c["foreign"]["geography_id"] == "kz-astana")
    assert astana["foreign_price_uzs"] == "10606.24" and astana["difference_pct"] == 33.88
    too_many = api.get(f"{API}/benchmarks", params={"product_id": "sugar", "country": ["KZ"] * 5})
    assert too_many.status_code == 422


def test_decision_is_audited_and_needs_entities_review(  # type: ignore[no-untyped-def]
    api: TestClient, users, engine, seeded: dict[str, Any]
) -> None:
    users.login(api, ["analyst"])
    matches = api.get(f"{API}/matches", params={"product_id": "rice"}).json()
    rice = next(m for m in matches if m["source_id"] == "kz_stat_retail")
    assert rice["status"] == "needs_review" and len(rice["history"]) == 1
    reason = "Shlifovka qilingan guruch SIAT «Guruch» bilan bir xil nav (test)."
    path = f"{API}/matches/{rice['match_id']}/decisions"
    assert api.post(path, json={"decision": "approved", "reason_uz": reason}).status_code == 403  # analyst
    users.login(api, ["data_operator"])  # entities.review
    resp = api.post(path, json={"decision": "approved", "reason_uz": reason})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "approved" and [h["decision"] for h in body["history"]] == [
        "needs_review",
        "approved",
    ]
    assert body["history"][-1]["origin"] == "analyst" and body["history"][-1]["decided_by"]
    assert api.post(path, json={"decision": "approved", "reason_uz": "qisqa"}).status_code == 422
    with engine.connect() as conn:
        logged = conn.execute(
            select(audit.events.c.details).where(
                audit.events.c.action == "intl.match_decision", audit.events.c.resource_id == rice["match_id"]
            )
        ).all()
        assert logged and logged[-1][0]["to"] == "approved"
        # The newest decision is the match's status at the next build.
        inputs = snapshot.gather(conn)
    assert next(m for m in inputs.matches if m["match_id"] == rice["match_id"])["status"] == "approved"
    # A seed run does not re-decide an analyst's match.
    with engine.begin() as conn:
        assert seed.seed(conn, REFERENCE_DIR).decisions_added == 0
        status = conn.execute(
            text(
                "SELECT decision FROM intl.match_decisions WHERE match_id = :m ORDER BY at DESC, id DESC LIMIT 1"
            ),
            {"m": rice["match_id"]},
        ).scalar_one()
    assert status == "approved"


def test_an_analysts_reason_is_held_to_the_verdict_rule(
    api: TestClient, users, seeded: dict[str, Any]
) -> None:  # type: ignore[no-untyped-def]
    users.login(api, ["data_operator"])
    match = api.get(f"{API}/matches", params={"product_id": "beef"}).json()[0]
    resp = api.post(
        f"{API}/matches/{match['match_id']}/decisions",
        json={
            "decision": "needs_review",
            "reason_uz": "Ichki narx haddan tashqari yuqori, tekshirish kerak.",
        },
    )
    assert resp.status_code == 422
    assert (
        api.post(
            f"{API}/matches/{uuid.uuid4()}/decisions",
            json={"decision": "approved", "reason_uz": "Bir xil nav va birlik."},
        ).status_code
        == 404
    )


def test_overview_and_series_routes(api: TestClient, users) -> None:  # type: ignore[no-untyped-def]
    api.cookies.clear()
    assert api.get(f"{API}/benchmarks/overview").status_code == 401
    users.login(api, ["analyst"])
    body = api.get(f"{API}/benchmarks/overview", params={"country": "KZ"}).json()
    assert body["kind"] == "intl.benchmark_overview" and body["unit"] == "%"
    assert [r["product_id"] for r in body["observed"]] == ["onions", "sugar"]
    assert all(r["demo"] for r in body["demo"])
    assert api.get(f"{API}/benchmarks/overview", params={"country": "UZ"}).status_code == 422
    series = api.get(f"{API}/benchmarks/series", params={"product_id": "sugar", "country": "KZ"}).json()
    assert [p["period"] for p in series["points"]] == ["2026-09-01", "2026-10-01"]
    assert series["points"][-1]["deviation_pct"] == 33.88 and series["omitted"][0]["period"] == "2026-08-01"
    assert api.get(f"{API}/benchmarks/series", params={"product_id": "nope"}).status_code == 404

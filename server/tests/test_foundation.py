"""Foundation: health, authentication, CSRF, permissions, audit chain, append-only history, job queue, migrations."""

from __future__ import annotations

import pytest
from sqlalchemy import select, text, update

from xray.db.schema import iam
from xray.db.schema.ops import jobs as jobs_table


def test_health(client) -> None:
    assert client.get("/healthz").json()["status"] == "ok"
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] is True
    assert ready.headers["X-Content-Type-Options"] == "nosniff"
    assert "X-Request-ID" in ready.headers


def test_login_session_logout(client, users) -> None:
    body = users.login(client, ["analyst"])
    assert "market.read" in body["user"]["permissions"]
    assert "admin.users" not in body["user"]["permissions"]
    session = client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["csrf_token"] == body["csrf_token"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    anonymous = client.get("/api/v1/auth/session")
    assert (
        anonymous.status_code == 204 and anonymous.content == b""
    )  # an answer for public pages, not an error
    assert (
        client.get("/api/v1/admin/users").status_code == 401
    )  # protected routes still refuse anonymous callers


def test_bad_password_is_recorded_and_locks(client, users, engine) -> None:
    username = users.create(["analyst"])
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"username": username, "password": "wrong-password-xx"})
        assert r.status_code == 401
        assert r.json()["code"] == "invalid_credentials"
    with engine.connect() as conn:
        locked = conn.execute(
            select(iam.users.c.locked_until).where(iam.users.c.username == username)
        ).scalar_one()
        failures = conn.execute(
            text("SELECT count(*) FROM iam.login_attempts WHERE username = :u AND NOT success"),
            {"u": username},
        ).scalar_one()
        audited = conn.execute(
            text(
                "SELECT count(*) FROM audit.events WHERE action = 'auth.login' AND outcome = 'denied' "
                "AND actor_username = :u"
            ),
            {"u": username},
        ).scalar_one()
    assert locked is not None, "five failures must lock the account (and the counter must survive the 401)"
    assert failures == 5 and audited == 5
    # Locked: even the right password is refused, with the same message.
    r = client.post("/api/v1/auth/login", json={"username": username, "password": "correct-horse-battery-9"})
    assert r.status_code == 401


def test_unknown_user_same_error(client) -> None:
    r = client.post("/api/v1/auth/login", json={"username": "nobody-here", "password": "whatever-123456"})
    assert r.status_code == 401 and r.json()["code"] == "invalid_credentials"


def test_csrf_required_on_unsafe_methods(client, users) -> None:
    users.login(client, ["admin"])
    token = client.headers.pop("X-CSRF-Token")
    r = client.post(
        "/api/v1/admin/users",
        json={
            "username": "x-new",
            "display_name": "X",
            "password": "a-long-password-1",
            "roles": ["analyst"],
        },
    )
    assert r.status_code == 403 and r.json()["code"] == "csrf_failed"
    client.headers["X-CSRF-Token"] = token
    r = client.post(
        "/api/v1/admin/users",
        json={
            "username": "x-new",
            "display_name": "X",
            "password": "a-long-password-1",
            "roles": ["analyst"],
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["must_change_password"] is True


def test_permission_enforced_server_side(client, users, engine) -> None:
    users.login(client, ["analyst"])
    r = client.get("/api/v1/admin/users")
    assert r.status_code == 403 and r.json()["code"] == "permission_denied"
    with engine.connect() as conn:
        denied = conn.execute(
            text("SELECT count(*) FROM audit.events WHERE action = 'authz.denied'")
        ).scalar_one()
    assert denied >= 1


def test_role_change_revokes_sessions(client, users, engine, app) -> None:
    from fastapi.testclient import TestClient

    users.login(client, ["admin"])
    with TestClient(app) as other:
        body = users.login(other, ["analyst"])
        user_id = body["user"]["id"]
        r = client.patch(f"/api/v1/admin/users/{user_id}", json={"roles": ["reviewer"]})
        assert r.status_code == 200 and r.json()["roles"] == ["reviewer"]
        probe = other.get("/api/v1/auth/session")
        assert probe.status_code == 204  # the revoked session is gone, and its stale cookie is cleared
        assert "max-age=0" in probe.headers.get("set-cookie", "").lower()
        assert other.get("/api/v1/admin/users").status_code == 401


def test_validation_problem_shape(client) -> None:
    r = client.post("/api/v1/auth/login", json={"username": "a"})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation_error" and body["errors"]
    assert r.headers["content-type"].startswith("application/problem+json")


def test_audit_chain_and_append_only(engine, users) -> None:
    from xray.modules.audit.service import record, verify

    users.create(["analyst"])
    with engine.begin() as conn:
        record(conn, action="test.event", details={"password": "secret-value", "n": 1})
    with engine.connect() as conn:
        assert verify(conn)["ok"] is True
        details = conn.execute(
            text("SELECT details FROM audit.events WHERE action = 'test.event'")
        ).scalar_one()
    assert details["password"] == "[redacted]"
    with pytest.raises(Exception, match="append-only"), engine.begin() as conn:
        conn.execute(text("UPDATE audit.events SET outcome = 'error' WHERE action = 'test.event'"))
    with pytest.raises(Exception, match="append-only"), engine.begin() as conn:
        conn.execute(text("DELETE FROM audit.events"))


def test_job_queue_lifecycle(engine) -> None:
    from xray.modules.ops import jobs

    calls: list[str] = []

    @jobs.handler("test.ok")
    def _ok(ctx: jobs.JobContext) -> dict:
        calls.append(ctx.payload["x"])
        ctx.progress(step=1)
        return {"done": ctx.payload["x"]}

    @jobs.handler("test.boom")
    def _boom(ctx: jobs.JobContext) -> dict:
        raise RuntimeError("boom")

    with engine.begin() as conn:
        a = jobs.enqueue(conn, "test.ok", {"x": "a"}, idempotency_key="k-1")
        again = jobs.enqueue(conn, "test.ok", {"x": "a"}, idempotency_key="k-1")
        b = jobs.enqueue(conn, "test.boom", {}, max_attempts=2)
    assert a == again
    row = jobs.claim(engine, ["test.ok"])
    assert row is not None and row["id"] == a
    assert jobs.claim(engine, ["test.ok"]) is None  # claimed rows are skipped
    assert jobs.run_one(engine, row) == "succeeded"
    assert calls == ["a"]
    row = jobs.claim(engine, ["test.boom"])
    assert jobs.run_one(engine, row) == "retry"
    with engine.begin() as conn:
        conn.execute(
            update(jobs_table)
            .where(jobs_table.c.id == b)
            .values(run_after=text("now() - interval '1 second'"))
        )
    row = jobs.claim(engine, ["test.boom"])
    assert jobs.run_one(engine, row) == "failed"
    with engine.connect() as conn:
        final = conn.execute(
            select(jobs_table.c.status, jobs_table.c.attempts).where(jobs_table.c.id == b)
        ).one()
    assert final.status == "failed" and final.attempts == 2


def test_stale_job_recovery_and_cancel(engine) -> None:
    from xray.modules.ops import jobs

    @jobs.handler("test.stale")
    def _stale(ctx: jobs.JobContext) -> dict:
        return {}

    with engine.begin() as conn:
        job_id = jobs.enqueue(conn, "test.stale")
    row = jobs.claim(engine, ["test.stale"])
    assert row is not None
    with engine.begin() as conn:
        conn.execute(
            update(jobs_table)
            .where(jobs_table.c.id == job_id)
            .values(heartbeat_at=text("now() - interval '10 minutes'"))
        )
    assert jobs.recover_stale(engine) == 1
    with engine.begin() as conn:
        cancelled = jobs.request_cancel(conn, job_id)
    assert cancelled["status"] == "cancelled"


def test_migrations_match_metadata(engine) -> None:
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    import xray.db.schema  # noqa: F401
    from xray.db.metadata import SCHEMAS, metadata

    def include_name(name, type_, parent_names):  # type: ignore[no-untyped-def]
        return name in SCHEMAS if type_ == "schema" else True

    with engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn, opts={"include_schemas": True, "include_name": include_name, "compare_type": True}
        )
        diff = compare_metadata(ctx, metadata)
    assert diff == [], f"schema drift between migrations and metadata: {diff[:5]}"


def test_every_route_commits_before_responding(app) -> None:
    """Every route that touches the database gets get_conn with function scope (see xray.core.db.DB)."""
    from fastapi.routing import APIRoute

    from xray.core.db import get_conn

    offenders: list[str] = []

    def walk(dependant, path: str) -> None:  # type: ignore[no-untyped-def]
        for dep in dependant.dependencies:
            if dep.call is get_conn and dep.scope != "function":
                offenders.append(path)
            walk(dep, path)

    # FastAPI 0.165 keeps included routers as wrappers; each effective context carries the full dependant
    # (router-level dependencies included).
    checked = 0
    for entry in app.routes:
        contexts = entry.effective_route_contexts() if hasattr(entry, "effective_route_contexts") else [entry]
        for ctx in contexts:
            route = getattr(ctx, "original_route", ctx)
            dependant = getattr(ctx, "dependant", None)
            if isinstance(route, APIRoute) and dependant is not None:
                walk(dependant, f"{sorted(route.methods)} {route.path}")
                checked += 1
    assert checked > 10
    assert offenders == [], f"routes using Depends(get_conn) without function scope: {offenders}"

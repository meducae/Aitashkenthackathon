"""Judge personas (README decision 51): off by default, one fictional persona per role with one-click sign-in and no
password; each persona opens its home and main features, is refused a shared-state change with the judge-mode note,
and signs out; uploads into shared evidence stores are dry runs; `xray judges reset` reports honestly."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select

from xray.db.schema import iam
from xray.db.schema import retail as t
from xray.modules.iam import judges
from xray.modules.iam.judge_mode import DRY_RUN_NOTE, JUDGE_NOTE
from xray.modules.iam.permissions import ROLES
from xray.settings import get_settings

BASE = "/api/v1"
FISCAL_FIXTURES = Path(__file__).parent.parent / "fiscal" / "fixtures"

# Each persona's main features (reads of its role) and one shared-state change it is refused.
FEATURES: dict[str, list[str]] = {
    "admin": ["/admin/users", "/admin/roles", "/admin/audit"],
    "analyst": ["/cases", "/retail/runs", "/retail/contract"],
    "investigator": ["/cases", "/fiscal/sources", "/retail/review"],
    "reviewer": ["/cases", "/fiscal/sources"],
    "data_operator": ["/sources", "/retail/runs", "/retail/review"],
    "auditor": ["/admin/audit", "/cases"],
}
REFUSED: dict[str, tuple[str, str, dict[str, Any] | None]] = {
    "admin": (
        "POST",
        "/admin/users",
        {
            "username": "yangi-xodim",
            "display_name": "Yangi",
            "password": "correct-horse-battery-9",
            "roles": ["analyst"],
        },
    ),  # fmt: skip
    "data_operator": ("POST", "/sources/snapshots", None),
    "reviewer": ("POST", "/fiscal/reprocess", None),
}


@pytest.fixture()
def judges_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "judge_signin", True)
    monkeypatch.setattr(judges, "SIGNIN_LIMIT", 10_000)  # the budget has its own test
    yield


def sign_in(client: Any, role: str, expected: int = 200) -> dict[str, Any]:
    resp = client.post(f"{BASE}/auth/judge-sign-in", json={"role": role})
    assert resp.status_code == expected, resp.text
    body = dict(resp.json())
    if expected == 200:
        client.headers["X-CSRF-Token"] = body["csrf_token"]
    return body


def test_off_by_default_both_endpoints_answer_404(client: Any) -> None:
    assert get_settings().judge_signin is False
    assert client.get(f"{BASE}/auth/judges").status_code == 404
    assert client.post(f"{BASE}/auth/judge-sign-in", json={"role": "analyst"}).status_code == 404


def test_one_fictional_persona_per_role(client: Any, judges_on: None) -> None:
    listed = client.get(f"{BASE}/auth/judges").json()
    assert sorted(p["role"] for p in listed) == sorted(ROLES)
    for p in listed:
        assert (
            p["fictional"] is True
            and p["username"].startswith("hakam-")
            and p["display_name"].endswith(" (hakam)")
        )
        assert p["note_uz"] == judges.FICTIONAL_NOTE and "password" not in str(p).lower()


def test_persona_descriptions_do_not_mention_hidden_areas(client: Any, judges_on: None) -> None:
    """Fiscal receipts are hidden from the final (docs/PRODUCT.md), so /kirish never describes them; the permissions stay."""
    listed = client.get(f"{BASE}/auth/judges").json()
    for p in listed:
        text = f"{p['display_name']} {p['description']} {p['note_uz']}".lower()
        assert "fiskal" not in text and "to‘qima" not in text and "to'qima" not in text
    assert {"fiscal.read"} <= ROLES["investigator"].permissions
    assert {"fiscal.read", "fiscal.review"} <= ROLES["reviewer"].permissions


@pytest.mark.parametrize("role", sorted(ROLES))
def test_persona_end_to_end(client: Any, engine: Any, judges_on: None, role: str) -> None:
    body = sign_in(client, role)
    user = body["user"]
    assert user["judge"] is True and user["roles"] == [role] and user["must_change_password"] is False
    home = client.get(f"{BASE}/auth/session")
    assert home.status_code == 200 and home.json()["user"]["username"] == f"hakam-{role.replace('_', '-')}"
    for path in FEATURES[role]:
        resp = client.get(f"{BASE}{path}")
        assert resp.status_code == 200, (role, path, resp.text)
    # every persona: its own password cannot be set (no password exists)
    pw = client.post(f"{BASE}/auth/password", json={"current_password": "x" * 12, "new_password": "y" * 16})
    assert pw.status_code == 403 and pw.json()["code"] == "judge_mode" and pw.json()["detail"] == JUDGE_NOTE
    if role in REFUSED:
        method, path, payload = REFUSED[role]
        resp = client.request(method, f"{BASE}{path}", json=payload)
        assert resp.status_code == 403, (role, path, resp.text)
        assert resp.json()["code"] == "judge_mode" and resp.json()["detail"] == JUDGE_NOTE
    out = client.post(f"{BASE}/auth/logout")
    assert out.status_code == 204
    assert client.get(f"{BASE}/auth/session").status_code == 204
    with engine.connect() as conn:
        denied = conn.execute(
            select(func.count())
            .select_from(iam.login_attempts)
            .where(
                iam.login_attempts.c.username == f"hakam-{role.replace('_', '-')}",
                iam.login_attempts.c.success,
            )
        ).scalar_one()
    assert denied >= 1  # the sign-in is recorded (and audited as auth.judge_sign_in)


def test_password_login_as_a_persona_always_fails_without_locking_it(
    client: Any, engine: Any, judges_on: None
) -> None:
    sign_in(client, "analyst")
    for _ in range(get_settings().login_max_failures + 1):
        resp = client.post(
            f"{BASE}/auth/login", json={"username": "hakam-analyst", "password": "!hakam:parolsiz"}
        )
        assert resp.status_code == 401
    with engine.connect() as conn:
        row = conn.execute(select(iam.users).where(iam.users.c.username == "hakam-analyst")).mappings().one()
    assert row["failed_login_count"] == 0 and row["locked_until"] is None
    sign_in(client, "analyst")  # still one click away


def test_sign_ins_are_rate_limited_per_ip(
    client: Any, monkeypatch: pytest.MonkeyPatch, judges_on: None
) -> None:
    monkeypatch.setattr(judges, "SIGNIN_LIMIT", _recent_signins() + 1)
    sign_in(client, "auditor")
    assert sign_in(client, "auditor", expected=429)["status"] == 429


def _recent_signins() -> int:
    from xray.core.db import get_engine

    with get_engine().connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(iam.login_attempts)
                .where(
                    iam.login_attempts.c.ip == "testclient",
                    iam.login_attempts.c.username.startswith("hakam-"),
                )
            ).scalar_one()
        )


def test_the_persona_prefix_is_reserved(users: Any) -> None:
    from xray.core.errors import UnprocessableData

    with pytest.raises(UnprocessableData) as info:
        users.create(["analyst"], username="hakam-boshqa")
    assert info.value.code == "username_reserved"


def test_a_judge_upload_is_a_dry_run(client: Any, engine: Any, judges_on: None) -> None:
    sign_in(
        client, "data_operator"
    )  # holds sources.manage, which judge mode refuses; the upload is a dry run
    data = (
        b"observed_at,retailer_id,source_sku,product_name,geographic_scope,currency,availability_status,branch_id,"
        b"regular_price,package_quantity,package_unit\n"
        b"2026-11-30,TEST-H,h1,Shakar 1 kg,branch,UZS,AVAILABLE,H1,15000,1,kg\n"
        b"2026-11-30,TEST-H,h2,Un 2 kg,branch,UZS,AVAILABLE,H1,-5,2,kg\n"
    )
    resp = client.post(f"{BASE}/retail/uploads", files={"file": ("h.csv", data, "text/csv")},
                       data={"retailer_id": "TEST-H", "run_date": "2026-11-30"})  # fmt: skip
    assert resp.status_code == 201, resp.text
    run = resp.json()
    assert run["dry_run"] is True and run["note_uz"] == DRY_RUN_NOTE and run["id"] == "sinov"
    assert run["status"] == "partial" and run["collected_items"] == 1 and run["rejected_rows"] == 1
    with engine.connect() as conn:
        stored = conn.execute(
            select(func.count())
            .select_from(t.runs)
            .where(t.runs.c.file_sha256 == hashlib.sha256(data).hexdigest())
        ).scalar_one()
    assert stored == 0
    # the same file again is still a dry run, not a duplicate
    again = client.post(f"{BASE}/retail/uploads", files={"file": ("h.csv", data, "text/csv")},
                        data={"retailer_id": "TEST-H", "run_date": "2026-11-30"})  # fmt: skip
    assert again.status_code == 201 and again.json()["dry_run"] is True
    # an identity decision is shared state: refused with the note
    decision = client.post(
        f"{BASE}/retail/links/{UUID(int=1)}/decision", json={"decision": "confirm", "reason": "x" * 5}
    )
    assert decision.status_code == 403 and decision.json()["code"] == "judge_mode"
    imp = client.post(f"{BASE}/fiscal/imports", files={"file": ("e.csv", (FISCAL_FIXTURES /
                      "TEST_ONLY_fiscal_export_v1.csv").read_bytes(), "text/csv")})  # fmt: skip
    assert imp.status_code == 202, imp.text
    out = imp.json()
    assert (
        out["dry_run"] is True
        and out["job_id"] is None
        and out["receipts"] >= 1
        and out["note_uz"] == DRY_RUN_NOTE
    )


def fake_cleaner(conn: Any, user_ids: list[UUID], usernames: list[str]) -> int:
    return len(user_ids)


def broken_cleaner(conn: Any, user_ids: list[UUID], usernames: list[str]) -> int:
    raise RuntimeError("owner table missing")


def test_reset_revokes_sessions_reseeds_and_reports_honestly(
    client: Any, engine: Any, judges_on: None
) -> None:
    sign_in(client, "investigator")
    assert client.get(f"{BASE}/auth/session").status_code == 200
    with engine.begin() as conn:
        report = judges.reset(conn, cleaners=(
            judges.Cleaner("test", f"{__name__}:fake_cleaner", "test rows"),
            judges.Cleaner("broken", f"{__name__}:broken_cleaner", "nothing"),
        ))  # fmt: skip
    assert report.sessions_revoked >= 1 and set(report.personas) == set(ROLES)
    assert report.cleaned == [("test", "test rows", len(ROLES))] or report.cleaned[0][0] == "test"
    assert report.failed and report.failed[0][0] == "broken"  # a failing owner is reported, never hidden
    assert client.get(f"{BASE}/auth/session").status_code == 204  # the old session is gone
    sign_in(client, "investigator")  # re-seeded, one click away

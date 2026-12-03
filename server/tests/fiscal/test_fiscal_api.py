"""/api/v1/fiscal over HTTP: permissions on every route, path (b) manual entry with the receipt link as evidence
(analyst-confirmed lines, keyed merchant codes, no TIN in any response), review decisions and the export upload."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sqlalchemy import select, update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ops, src
from xray.modules.fiscal import snapshot
from xray.modules.iam.permissions import ROLES
from xray.settings import get_settings

FIXTURES = Path(__file__).parent / "fixtures"
LINK = "https://ofd.soliq.uz/check?t=TESTFM0000000009&r=901&c=20261130183000&s=900000000901"
API = "/api/v1/fiscal"


def _role(has: str | None = None, lacks: tuple[str, ...] = ()) -> str:
    for name, role in sorted(ROLES.items()):
        perms = set(role.permissions)
        if (has is None or has in perms) and not perms & set(lacks):
            return name
    raise AssertionError(f"no role with {has} without {lacks}")


def _body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "url": LINK,
        "merchant_tin": "300000009",
        "seller_kind": "legal_entity",
        "branch_code": "D1",
        "region_id": "toshkent_shahri",
        "total_amount": "29000.00",
        "cash_amount": "29000.00",
        "attested": True,
        "lines": [
            {"line_no": 1, "product_name": "TEST shakar 1 kg", "mxik_code": "10000000000000009", "quantity": "1.000",
             "unit": "kg", "line_amount": "14500.00", "product_id": "sugar", "confirmed": True},
            {"line_no": 2, "product_name": "TEST non", "quantity": "1", "unit": "dona", "line_amount": "14500.00",
             "confirmed": True},
        ],
    }  # fmt: skip
    body.update(over)
    return body


def test_anonymous_and_unpermitted(client: Any, users: Any, fiscal_db: Any) -> None:
    assert client.get(f"{API}/status").status_code == 401
    assert client.post(f"{API}/receipt-checks/link", json={"url": LINK}).status_code in (401, 403)
    users.login(client, [_role(lacks=("fiscal.read", "fiscal.submit", "fiscal.import", "fiscal.review"))])
    assert client.get(f"{API}/receipts", params={"source_id": "soliq_receipt_check"}).status_code == 403
    assert client.post(f"{API}/receipt-checks", json=_body()).status_code == 403
    assert client.get(f"{API}/mxik").status_code == 403


def test_the_synthetic_sample_needs_read_and_stays_off_the_shared_snapshot(
    client: Any, users: Any, fiscal_db: Any
) -> None:
    """Decision 53: GET /fiscal/demo needs fiscal.read like every read route, and its dataset is refused by the
    endpoints that read the shared snapshot, so the sample can never be asked for as if it were stored data."""
    assert client.get(f"{API}/demo").status_code == 401
    users.login(client, [_role(lacks=("fiscal.read",))])
    assert client.get(f"{API}/demo").status_code == 403
    users.login(client, [_role(has="fiscal.read")])
    r = client.get(f"{API}/demo")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"]["provenance"] == "synthetic_evaluation" and body["source"]["path"] == "demo"
    assert body["receipts"] and all(x["receipt_number"].startswith("NAMUNA-") for x in body["receipts"])
    assert client.get(f"{API}/receipts", params={"source_id": "demo_fiscal"}).status_code == 422
    assert client.get(f"{API}/integrity/summary", params={"source_id": "demo_fiscal"}).status_code == 422
    # the snapshot routes answer 503 here (no snapshot in this database) before validating, so read their declared
    # dataset pattern: it admits the stored datasets and never the sample
    paths = client.app.openapi()["paths"]
    for route in ("series", "impact", "sampling"):
        (param,) = [p for p in paths[f"{API}/{route}"]["get"]["parameters"] if p["name"] == "dataset_id"]
        pattern = param["schema"]["pattern"]
        assert re.fullmatch(pattern, "fiscal_receipt_check") and not re.fullmatch(pattern, "demo_fiscal"), (
            route
        )


def test_manual_receipt_entry_with_link_evidence(client: Any, users: Any, fiscal_db: Any) -> None:
    users.login(client, ["analyst"])
    preview = client.post(f"{API}/receipt-checks/link", json={"url": LINK})
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert (p["terminal_id"], p["receipt_number"], p["fiscal_sign"]) == (
        "TESTFM0000000009",
        "901",
        "900000000901",
    )
    assert p["issued_at"].startswith("2026-11-30T18:30:00") and p["existing_receipt_id"] is None

    created = client.post(f"{API}/receipt-checks", json=_body())
    assert created.status_code == 201, created.text
    out = created.json()
    assert out["outcome"] == "new" and out["reliability_state"] == "accepted_with_limitations"
    assert out["mappings_created"] == 1

    again = client.post(f"{API}/receipt-checks", json=_body())
    # the identical transcription is the same stored file: nothing new is observed
    assert again.json()["outcome"] == "already_observed" and again.json()["receipt_id"] == out["receipt_id"]
    known = client.post(f"{API}/receipt-checks/link", json={"url": LINK}).json()
    assert known["existing_receipt_id"] == out["receipt_id"]

    page = client.get(f"{API}/receipts", params={"source_id": "soliq_receipt_check"})
    assert page.status_code == 200 and page.json()["total"] == 1
    detail = client.get(f"{API}/receipts/{out['receipt_id']}")
    assert detail.status_code == 200
    d = detail.json()
    assert (
        d["receipt_link"] == LINK and d["provenance"] == "observed_public" and d["merchant"].startswith("M-")
    )
    assert d["dataset_id"] == "fiscal_receipt_check" and len(d["line_details"]) == 2
    # an attestation, not an authority check: the server never contacted ofd.soliq.uz
    assert [(v["method"], v["result"], v["authority"], v["attested"]) for v in d["verifications"]] == [
        ("manual", "not_available", "analyst_attestation", True)
    ]
    assert d["verification_status"] == "not_available"
    assert "300000009" not in detail.text and "300000009" not in page.text

    sources = {s["source_id"]: s for s in client.get(f"{API}/sources").json()}
    assert sources["soliq_receipt_check"]["receipts"] == 1
    assert "to‘liq qamrov emas" in sources["soliq_receipt_check"]["limitation_uz"]
    assert sources["soliq_fiscal"]["integration_state"] == "awaiting_authorization"
    summary = client.get(f"{API}/integrity/summary", params={"source_id": "soliq_receipt_check"})
    assert summary.status_code == 200 and summary.json()["context"]["provenance"] == "observed_public"
    assert client.get(f"{API}/contract").status_code == 200


def test_manual_entry_refusals(client: Any, users: Any, fiscal_db: Any) -> None:
    users.login(client, ["analyst"])
    unconfirmed = _body(url=LINK.replace("r=901", "r=902").replace("s=900000000901", "s=900000000902"))
    unconfirmed["lines"][1]["confirmed"] = False
    cases = [
        (unconfirmed, "line_unconfirmed"),
        (_body(url=LINK.replace("r=901", "r=903"), receipt_kind="refund"), "receipt_kind_not_sale"),
        (_body(url="https://example.com/check?t=1&r=2&c=3"), "receipt_link_invalid"),
        (_body(fiscal_sign="111"), "fiscal_sign_mismatch"),
        (_body(url=LINK.replace("&s=900000000901", "")), "fiscal_sign_required"),
    ]
    for body, code in cases:
        r = client.post(f"{API}/receipt-checks", json=body)
        assert r.status_code == 422 and r.json()["code"] == code, (code, r.text)


def test_link_time_mismatch_is_flagged(client: Any, users: Any, fiscal_db: Any) -> None:
    users.login(client, ["analyst"])
    url = LINK.replace("r=901", "r=904").replace("s=900000000901", "s=900000000904")
    r = client.post(f"{API}/receipt-checks", json=_body(url=url, purchased_at="2026-11-30T20:30:00+05:00"))
    assert r.status_code == 201 and r.json()["reliability_state"] == "rejected"
    detail = client.get(f"{API}/receipts/{r.json()['receipt_id']}").json()
    assert "FV12" in {sig["rule_id"] for sig in detail["signals"]}


def test_printed_discount_is_promo_yes_and_its_absence_unknown(
    client: Any, users: Any, fiscal_db: Any
) -> None:
    """Promotion state of receipt lines in the snapshot (FISCAL_RECEIPTS.md section 6): a discount printed on the line
    or on the receipt gives `yes`; no printed discount gives `unknown`, never `no`."""
    users.login(client, ["analyst"])

    def submit(number: str, **over: Any) -> str:
        url = LINK.replace("r=901", f"r={number}").replace("s=900000000901", f"s=900000000{number}")
        r = client.post(f"{API}/receipt-checks", json=_body(url=url, **over))
        assert r.status_code == 201, r.text
        return str(r.json()["receipt_id"])

    lines = _body()["lines"]
    on_line = submit("910", cash_amount="28500.00", lines=[{**lines[0], "line_discount": "500.00"}, lines[1]])
    on_receipt = submit("911", discount_amount="1000.00", cash_amount="28000.00")
    none = submit("912")
    with fiscal_db.connect() as conn:
        promo = {(x.receipt_id, x.line_no): x.promo for x in snapshot.gather(conn).lines}
    assert (promo[(on_line, 1)], promo[(on_line, 2)]) == ("yes", "unknown")
    assert (promo[(on_receipt, 1)], promo[(on_receipt, 2)]) == ("yes", "yes")
    assert (promo[(none, 1)], promo[(none, 2)]) == ("unknown", "unknown")
    assert "no" not in set(promo.values())


def test_stored_transcription_has_no_tin(client: Any, users: Any, fiscal_db: Any) -> None:
    with fiscal_db.connect() as conn:
        keys = (
            conn.execute(
                select(src.source_files.c.storage_key).where(
                    src.source_files.c.source_id == "soliq_receipt_check"
                )
            )
            .scalars()
            .all()
        )
    assert keys
    file_store = LocalObjectStore(get_settings().objects_dir)
    for key in keys:
        with file_store.open(key) as fh:
            blob = fh.read()
        assert b"300000009" not in blob and b"mer_" in blob


def test_review_needs_permission(client: Any, users: Any, fiscal_db: Any) -> None:
    users.login(client, ["analyst"])
    rid = client.get(f"{API}/receipts", params={"source_id": "soliq_receipt_check"}).json()["items"][0]["id"]
    decision = {"decision": "quarantine", "rationale": "Sahifadagi summa bilan solishtirish kerak."}
    assert client.post(f"{API}/receipts/{rid}/review", json=decision).status_code == 403
    users.login(client, [_role(has="fiscal.review")])
    r = client.post(f"{API}/receipts/{rid}/review", json=decision)
    assert r.status_code == 200 and r.json()["reliability_state"] == "quarantined"
    assert r.json()["history"][-1]["rationale"] == decision["rationale"]


def test_export_upload_needs_import_permission(client: Any, users: Any, fiscal_db: Any) -> None:
    data = "\n".join((FIXTURES / "TEST_ONLY_fiscal_export_v1.csv").read_text().splitlines()[:3]) + "\n"
    files = {"file": ("export.csv", data.encode(), "text/csv")}
    users.login(client, ["analyst"])
    assert client.post(f"{API}/imports", files=files).status_code == 403
    users.login(client, [_role(has="fiscal.import")])
    r = client.post(f"{API}/imports", files=files)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["duplicate"] is False and body["job_id"] and len(body["sha256"]) == 64
    with fiscal_db.begin() as conn:  # no worker runs in tests: leave nothing queued for other modules
        conn.execute(update(ops.jobs).where(ops.jobs.c.kind == "fiscal.import").values(status="cancelled"))

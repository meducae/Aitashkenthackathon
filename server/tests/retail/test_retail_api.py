"""Authorized retail exports through the API (test files only; TEST- retailer codes, GS1 demonstration-prefix GTINs):
upload and validation, failed attempts, identity review, and Workflows A, C and D end to end from PostgreSQL through
the snapshot to the API and Market DNA."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from retail_helpers import BASE, activate, build_snapshot, deactivate
from sqlalchemy import select

from xray.db.schema import audit as audit_schema
from xray.db.schema import retail as t
from xray.modules.retail import gtin

HEADER = ("observed_at,retailer_id,source_sku,product_name,geographic_scope,currency,availability_status,branch_id,"
          "region_id,gtin,brand,package_quantity,package_unit,regular_price,promotional_price")  # fmt: skip
G1 = gtin.with_check_digit("952000090001")
D1 = date(2026, 11, 2)


def line(day: date, retailer: str, sku: str, name: str, *, scope: str = "branch", status: str = "AVAILABLE",
         branch: str = "X1", region: str = "toshkent_shahri", code: str = "", qty: str = "1", unit: str = "kg",
         regular: str = "15000", promo: str = "", currency: str = "UZS") -> str:  # fmt: skip
    branch = branch if scope == "branch" else ""
    return ",".join((f"{day.isoformat()}T10:00:00+05:00", retailer, sku, name, scope, currency, status, branch, region,
                     code, "", qty, unit, regular, promo))  # fmt: skip


def csv(lines: list[str], header: str = HEADER) -> bytes:
    return ("\n".join([header, *lines]) + "\n").encode("utf-8")


def upload(client: Any, data: bytes, retailer: str, day: date, *, complete: bool = True, name: str = "eksport.csv",
           expected: int = 201) -> dict[str, Any]:  # fmt: skip
    resp = client.post(
        f"{BASE}/retail/uploads",
        files={"file": (name, data, "text/csv")},
        data={
            "retailer_id": retailer,
            "run_date": day.isoformat(),
            "listing_complete": str(complete).lower(),
        },
    )
    assert resp.status_code == expected, resp.text
    return dict(resp.json())


def test_upload_needs_permission_is_audited_and_stored_once(rclient: Any, users: Any, engine: Any) -> None:
    assert rclient.get(f"{BASE}/retail/runs").status_code == 401
    users.login(rclient, ["auditor"])
    data = csv([line(D1, "TEST-P", "s1", "Shakar 1 kg")])
    upload(rclient, data, "TEST-P", D1, expected=403)
    users.login(rclient, ["analyst"])
    run = upload(rclient, data, "TEST-P", D1, name="TEST-P 123456789012.csv")
    assert (run["status"], run["collected_items"], run["rejected_rows"], run["listing_complete"]) == (
        "complete", 1, 0, True)  # fmt: skip
    assert run["file_name"] == "TEST-P ************.csv"  # digit runs masked before storage and audit
    dup = rclient.post(f"{BASE}/retail/uploads", files={"file": ("again.csv", data, "text/csv")},
                       data={"retailer_id": "TEST-P", "run_date": D1.isoformat()})  # fmt: skip
    assert dup.status_code == 409 and dup.json()["code"] == "duplicate_file"
    with engine.connect() as conn:
        events = conn.execute(select(audit_schema.events.c.action, audit_schema.events.c.details)
                              .where(audit_schema.events.c.resource_id == run["id"])).all()  # fmt: skip
    assert [e[0] for e in events] == ["retail.upload"] and events[0][1]["accepted"] == 1
    listed = rclient.get(f"{BASE}/retail/runs", params={"retailer_id": "TEST-P"}).json()
    assert [r["id"] for r in listed["items"]] == [run["id"]]


def test_rows_are_validated_and_a_listing_with_rejections_is_not_complete(rclient: Any, users: Any) -> None:
    users.login(rclient, ["analyst"])
    r = "TEST-V"
    rows = [
        line(D1, r, "ok", "Shakar 1 kg"),
        line(D1, r, "p", "Shakar 1 kg", promo="16000"),  # promotional above regular
        line(D1, r, "b", "Shakar 1 kg", branch=""),  # branch scope without a branch
        line(D1, r, "c", "Shakar 1 kg", currency="USD"),
        line(D1, r, "n", "Shakar 1 kg", status="NOT_LISTED"),  # derived states are never stated by a source
        line(D1, "TEST-OTHER", "o", "Shakar 1 kg"),  # another retailer than the one declared
        line(D1, r, "d", "Shakar 1 kg", regular="15000"),
        line(D1, r, "d", "Shakar 1 kg", regular="15500"),  # same product, branch and day, another price
        line(D1, r, "q", "Shakar 1 kg", qty="abc"),
    ]
    run = upload(rclient, csv(rows), r, D1, complete=True)
    codes = sorted(e["code"] for e in run["errors"])
    assert codes == sorted(["promo_above_regular", "branch_scope", "currency", "availability_unknown",
                            "retailer_mismatch", "duplicate_conflict", "package_unreadable"])  # fmt: skip
    assert (run["status"], run["collected_items"], run["rejected_rows"]) == ("partial", 1, 9 - 1)
    assert run["listing_complete"] is False  # absent products cannot be NOT_LISTED after a partial listing


def test_a_failed_file_is_stored_and_a_layout_change_is_flagged(
    rclient: Any, users: Any, engine: Any
) -> None:
    users.login(rclient, ["analyst"])
    r = "TEST-F"
    no_currency = HEADER.replace(",currency", "")
    failed = upload(rclient, csv(["x"], header=no_currency), r, D1)
    assert failed["status"] == "failed" and "currency" in failed["failure_reason"]
    upload(rclient, csv(["x"], header=no_currency), r, D1)  # a failed delivery may be retried
    upload(rclient, csv([line(D1, r, "s1", "Shakar 1 kg")]), r, D1)
    extra = HEADER + ",customer_phone"
    secret = "+998901234567"
    changed = upload(rclient, csv([line(D1 + timedelta(days=1), r, "s1", "Shakar 1 kg") + "," + secret],
                                  header=extra), r, D1 + timedelta(days=1))  # fmt: skip
    assert changed["schema_changed"] is True
    assert changed["errors"][0]["code"] == "columns_ignored" and secret not in str(changed)
    with engine.connect() as conn:
        stored = [str(dict(x)) for x in conn.execute(select(t.observations)).mappings()]
        stored += [str(dict(x)) for x in conn.execute(select(t.source_products)).mappings()]
        stored += [str(dict(x)) for x in conn.execute(select(t.runs)).mappings()]
    assert not [s for s in stored if secret in s or "customer_phone" in s]


def _review_item(queue: dict[str, Any], sku: str) -> dict[str, Any]:
    return next(i for i in queue["items"] if i["product"]["source_sku"] == sku)


def _decide(client: Any, link_id: str, decision: str, expected: int = 200) -> dict[str, Any]:
    resp = client.post(f"{BASE}/retail/links/{link_id}/decision",
                       json={"decision": decision, "reason": "Test: nom, qadoq va birlik tekshirildi"})  # fmt: skip
    assert resp.status_code == expected, resp.text
    return dict(resp.json())


def test_workflows_a_c_d_end_to_end(rclient: Any, users: Any, engine: Any, tmp_path: Path) -> None:
    x, y = "TEST-X", "TEST-Y"
    d2, d3 = D1 + timedelta(days=1), D1 + timedelta(days=2)
    users.login(rclient, ["analyst"])
    upload(rclient, csv([
        line(D1, x, "x-sugar", "Namuna shakar 1 kg", code=G1, branch="X1"),
        line(D1, x, "x-sugar", "Namuna shakar 1 kg", code=G1, branch="X2", regular="15200"),
        line(D1, x, "x-flour", "Un oliy nav 2 kg", qty="2", regular="15000"),
        line(D1, x, "x-oil", "Yog‘ 1 l", qty="1", unit="l", regular="23000"),
    ]), x, D1)  # fmt: skip
    upload(rclient, csv([
        line(D1, y, "y-17", "Сахар 1 кг", scope="chain", code=G1, qty="", unit="", regular="14900"),
        line(D1, y, "y-18", "Namuna shakar 900 g", scope="chain", code=G1, qty="900", unit="g", regular="13800"),
    ]), y, D1)  # fmt: skip

    # Workflow C: nothing is in a series until a catalogue link is confirmed; the review explains why
    queue = rclient.get(f"{BASE}/retail/review", params={"limit": 100}).json()
    for sku in ("x-sugar", "x-flour", "x-oil", "y-17", "y-18"):
        assert _review_item(queue, sku)["product"]["relation"] == "UNRESOLVED_MATCH"
    conflict = _review_item(queue, "y-18")
    assert conflict["why_uz"].startswith("Bir xil GTIN boshqa qadoq")
    assert any(
        c["relation"] == "EXACT_PRODUCT_MATCH" and c["status"] == "proposed" for c in conflict["candidates"]
    )
    assert _review_item(queue, "x-oil")["candidates"] == []  # "yog‘" names three catalogue products: no guess
    sugar_rule = next(
        c for c in _review_item(queue, "x-sugar")["candidates"] if c["method"] == "attribute_rules"
    )
    _decide(rclient, sugar_rule["id"], "confirm", expected=403)  # analysts do not decide identities

    users.login(rclient, ["data_operator"])
    _decide(rclient, sugar_rule["id"], "confirm")
    flour_rule = next(
        c for c in _review_item(queue, "x-flour")["candidates"] if c["method"] == "attribute_rules"
    )
    _decide(rclient, flour_rule["id"], "reject")
    _decide(rclient, flour_rule["id"], "confirm")  # a later decision supersedes; both stay in the history
    oil_id = _review_item(queue, "x-oil")["product"]["id"]
    catalogue = {g["product_id"]: g for g in rclient.get(f"{BASE}/retail/catalogue").json()}
    assert {"sunflower_oil", "flour"} <= catalogue.keys() and catalogue["flour"][
        "uz"
    ]  # what a manual link offers
    manual = rclient.post(f"{BASE}/retail/links", json={"source_product_id": oil_id, "product_id": "sunflower_oil",
                                                        "reason": "Test: kungaboqar yog‘i, yorliq bo‘yicha"})  # fmt: skip
    assert manual.status_code == 201 and manual.json()["status"] == "confirmed"

    queue = rclient.get(f"{BASE}/retail/review", params={"limit": 100}).json()
    skus = {i["product"]["source_sku"] for i in queue["items"]}
    assert {"x-sugar", "y-17", "x-flour", "x-oil"}.isdisjoint(skus) and "y-18" in skus
    sugar = rclient.get(f"{BASE}/retail/source-products/{_id(engine, 'x-sugar')}").json()
    cyrillic = rclient.get(f"{BASE}/retail/source-products/{_id(engine, 'y-17')}").json()
    assert sugar["relation"] == cyrillic["relation"] == "EXACT_PRODUCT_MATCH"  # identical products match
    assert sugar["identity_id"] == cyrillic["identity_id"] == f"gtin:0{G1}"
    flour = rclient.get(f"{BASE}/retail/source-products/{_id(engine, 'x-flour')}").json()
    assert flour["relation"] == "COMPARABLE_UNIT_PRICE" and flour["product_id"] == "flour"
    assert (flour["package_quantity"], flour["package_unit"]) == ("2", "kg")  # from the columns, exact
    assert (cyrillic["package_quantity"], cyrillic["package_unit"]) == ("1", "кг")  # read from the name
    history = next(x for x in flour["links"] if x["method"] == "attribute_rules")["history"]
    assert [h["decision"] for h in history] == ["reject", "confirm"]
    precision = {m["method"]: m for m in rclient.get(f"{BASE}/retail/precision").json()["methods"]}
    assert precision["attribute_rules"]["reviewed"] >= 2 and precision["attribute_rules"]["confirmed"] >= 2

    # Workflow D: a failed attempt, then a complete listing without the flour
    users.login(rclient, ["analyst"])
    upload(rclient, b"\xff\xfe broken", x, d2)
    upload(rclient, csv([
        line(d3, x, "x-sugar", "Namuna shakar 1 kg", code=G1, branch="X1", regular="15500"),
        line(d3, x, "x-sugar", "Namuna shakar 1 kg", code=G1, branch="X2", regular="15600"),
        line(d3, x, "x-oil", "Yog‘ 1 l", qty="1", unit="l", regular="23000"),
    ]), x, d3)  # fmt: skip

    path = (
        tmp_path / "flows.duckdb"
    )  # a file named retail.duckdb would be a catalog clashing with schema retail
    build_snapshot(path, engine, demo=True).close()
    activate(engine, "snp_retail_flows", path)
    try:
        hist = rclient.get(f"{BASE}/retail/history", params={"dataset_id": "retail_authorized_export",
                                                             "source_product_id": sugar["id"]})  # fmt: skip
        assert hist.status_code == 200, hist.text
        body = hist.json()
        assert body["context"]["provenance"] == "observed_authorized"
        cols = [c["name"] for c in body["tables"][0]["columns"]]
        rows = [dict(zip(cols, r, strict=True)) for r in body["tables"][0]["rows"]]
        by_day = {(r["obs_date"], r["entity_id"]): r for r in rows}
        assert by_day[(d2.isoformat(), "TEST-X:X1")]["availability_status"] == "COLLECTION_FAILED"
        assert by_day[(d3.isoformat(), "TEST-X:X1")]["unit_price"] == 15500.0
        sugar_key = next(f["value"] for f in body["facts"] if f["name"] == "product_key")
        assert (
            body["source_refs"][0]["observation_count"] == 4
        )  # stated rows only; derived rows are not sources

        across = rclient.get(f"{BASE}/retail/history", params={"dataset_id": "retail_authorized_export",
                                                               "product_key": sugar_key}).json()  # fmt: skip
        entities = {r[cols.index("entity_id")] for r in across["tables"][0]["rows"]}
        assert entities == {"TEST-X:X1", "TEST-X:X2", "TEST-Y"}  # the chain price stays the chain's

        events = rclient.get(f"{BASE}/retail/availability", params={"dataset_id": "retail_authorized_export",
                                                                    "retailer_id": x}).json()  # fmt: skip
        ecols = [c["name"] for c in events["tables"][0]["columns"]]
        ev = [dict(zip(ecols, r, strict=True)) for r in events["tables"][0]["rows"]]
        assert [(e["source_product_id"], e["day"], e["event"], e["to_state"]) for e in ev] == [
            (flour["id"], d3.isoformat(), "disappeared", "NOT_LISTED")
        ]  # nothing on the failed day: a failed collection is not a stockout

        # Workflow A: the observation's Market DNA decision history, by the same dataset, entity and product key
        dna = rclient.get(f"{BASE}/market-dna/decision-history", params={
            "dataset_id": "retail_authorized_export", "entity_id": "TEST-X:X1", "product_key": sugar_key})  # fmt: skip
        assert dna.status_code == 200, dna.text
        assert dna.json()["product_key"] == sugar_key and dna.json()["observations"] == 2

        demo = rclient.get(f"{BASE}/retail/overview", params={"dataset_id": "demo_retail"}).json()
        assert demo["context"]["provenance"] == "synthetic_evaluation"
        assert (
            rclient.get(f"{BASE}/retail/overview", params={"dataset_id": "retail_mixed"}).status_code == 422
        )
    finally:
        deactivate(engine, "snp_retail_flows")


def _id(engine: Any, sku: str) -> str:
    with engine.connect() as conn:
        return str(
            conn.execute(
                select(t.source_products.c.id).where(t.source_products.c.source_sku == sku)
            ).scalar_one()
        )

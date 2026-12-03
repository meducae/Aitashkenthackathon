"""Path (a) end to end on the hand-written test fixture: import, duplicates and re-delivery, refunds, invalid
quantity, verification, review decisions, the read services, and the snapshot projection into fiscal.line_items and
obs.price_observations with the series, impact and sampling results over it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from xray.core.errors import UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.db.schema import fiscal, iam, src
from xray.modules.fiscal import analytics, mxik, paths, service, snapshot, store
from xray.settings import get_settings
from xray.warehouse.build.snapshot import check_classes
from xray.warehouse.contract import create_contract_tables

FIXTURES = Path(__file__).parent / "fixtures"
TEST_LINK = "https://ofd.soliq.uz/check?t=TESTFM0000000001&r=101&c=20261128100000&s=900000000101"


def _import(conn: Any, name: str) -> dict[str, Any]:
    file_store = LocalObjectStore(get_settings().objects_dir)
    row, _ = paths.stage_export(conn, file_store, (FIXTURES / name).read_bytes(), original_name=name)
    return paths.import_export(conn, file_store, row.id)


@pytest.fixture(scope="module")
def db(fiscal_db: Any) -> Iterator[Any]:
    """One connection and one transaction for the module, rolled back at the end: the shared per-run database keeps
    no fiscal export files, runs or receipts from these tests (the fiscal history tables are append-only)."""
    conn = fiscal_db.connect()
    outer = conn.begin()
    try:
        yield conn
    finally:
        outer.rollback()
        conn.close()


def _receipts(conn: Any) -> dict[str, Any]:
    rows = conn.execute(
        select(fiscal.receipts).where(fiscal.receipts.c.source_id == store.EXPORT_SOURCE)
    ).all()
    return {r.receipt_number: r for r in rows}


@pytest.fixture(scope="module")
def imported(db: Any, users: Any) -> dict[str, Any]:
    username = users.create(["analyst"])
    with nullcontext(db) as conn:
        actor = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one()
        for code, product, name in (
            ("10000000000000001", "sugar", "TEST shakar"),
            ("10000000000000002", "flour", "TEST un"),
        ):
            mxik.map_from_receipt(
                conn, code=code, product_id=product, receipt_url=TEST_LINK, line_no=1, printed_name=name,
                actor_id=actor,
            )  # fmt: skip
        first = _import(conn, "TEST_ONLY_fiscal_export_v1.csv")
    with nullcontext(db) as conn:
        second = _import(conn, "TEST_ONLY_fiscal_export_v1.jsonl")
    with nullcontext(db) as conn:
        again = _import(conn, "TEST_ONLY_fiscal_export_v1.csv")
    return {"first": first, "second": second, "again": again, "actor": actor}


def test_csv_import_counts_and_line_numbered_errors(db: Any, imported: dict[str, Any]) -> None:
    first = imported["first"]
    stats = first["stats"]
    assert first["status"] == "partially_succeeded"
    assert stats["read"] == 10 and stats["record_errors"] == 3 and stats["duplicate_rows"] == 1
    assert stats["errors_by_code"] == {"datetime_format": 1, "seller_kind": 1, "tin_format": 1}
    assert stats["receipts"] == {"new": 5}
    assert stats["dropped_never_stored"] == {"personal_fields": 20}
    with nullcontext(db) as conn:
        errors = conn.execute(
            select(src.ingestion_errors.c.record_ref, src.ingestion_errors.c.code)
            .where(src.ingestion_errors.c.run_id == UUID(first["run_id"]))
            .order_by(src.ingestion_errors.c.id)
        ).all()
    assert sorted((int(e.record_ref), e.code) for e in errors) == [
        (6, "tin_format"),
        (9, "datetime_format"),
        (10, "seller_kind"),
    ]


def test_redelivery_duplicate_and_conflict(db: Any, imported: dict[str, Any]) -> None:
    second = imported["second"]["stats"]
    assert second["receipts"] == {"conflict": 1, "duplicate": 1}
    assert second["verifications"] == 1 and second["record_errors"] == 1
    assert second["dropped_never_stored"] == {
        "cashback_claims": 1,
        "cashback_fields": 1,
        "personal_fields": 2,
    }
    assert imported["again"]["stats"]["skipped"] == 1  # the same file again changes nothing
    with nullcontext(db) as conn:
        receipts = _receipts(conn)
        assert len(receipts) == 5  # re-deliveries never multiply a receipt
        assert receipts["201"].observation_count == 2
        fc01 = conn.execute(
            select(fiscal.integrity_signals.c.rule_id, fiscal.integrity_signals.c.details).where(
                fiscal.integrity_signals.c.receipt_id == receipts["108"].id
            )
        ).all()
    assert [s.rule_id for s in fc01] == ["FC01"]
    assert "total_amount" in json.dumps(fc01[0].details)


def test_states_refund_and_eligibility(db: Any, imported: dict[str, Any]) -> None:
    with nullcontext(db) as conn:
        receipts = _receipts(conn)
        refunds = conn.execute(select(fiscal.refunds)).all()
    states = {k: (r.reliability_state, r.eligible_for_analytics) for k, r in receipts.items()}
    assert states["101"] == ("accepted_with_limitations", True)  # partly refunded by 104
    assert states["102"] == ("rejected", False)  # quantity 0
    assert states["104"][1] is False  # a refund is never a price observation
    assert states["201"] == ("verified", True)  # authority verification in the export
    assert states["108"] == ("quarantined", False)  # re-delivered with another total
    assert [(r.receipt_id, r.refund_receipt_id, str(r.amount)) for r in refunds] == [
        (receipts["101"].id, receipts["104"].id, "4000.00")
    ]


def test_no_tin_or_personal_data_stored(db: Any, imported: dict[str, Any]) -> None:
    with nullcontext(db) as conn:
        dumped = json.dumps(
            [
                [dict(r._mapping) for r in conn.execute(select(table))]
                for table in (
                    fiscal.merchants,
                    fiscal.receipts,
                    fiscal.receipt_observations,
                    fiscal.receipt_lines,
                )
            ],
            default=str,
        )
    for value in ("300000001", "300000002", "TEST KASSIR", "+998", "TEST-CLAIM-1"):
        assert value not in dumped


def test_review_decision_and_restore(db: Any, imported: dict[str, Any]) -> None:
    with nullcontext(db) as conn:
        rid = _receipts(conn)["108"].id
        store.review(
            conn, rid, "accept", "Ikki yetkazishni solishtirdim: birinchisi to‘g‘ri.", imported["actor"]
        )
        assert _receipts(conn)["108"].reliability_state == "accepted"
        store.review(conn, rid, "restore", "Qaror bekor qilindi.", imported["actor"])
        assert _receipts(conn)["108"].reliability_state == "quarantined"  # the sticky conflict stays
        history = conn.execute(
            select(fiscal.reliability_history.c.to_state, fiscal.reliability_history.c.rationale)
            .where(fiscal.reliability_history.c.receipt_id == rid)
            .order_by(fiscal.reliability_history.c.id)
        ).all()
    assert [h.to_state for h in history][-2:] == ["accepted", "quarantined"]
    assert history[-2].rationale.startswith("Ikki yetkazishni")


def test_test_fixture_refused_outside_tests(db: Any, imported: dict[str, Any]) -> None:
    text = (FIXTURES / "TEST_ONLY_fiscal_export_v1.csv").read_text().splitlines()
    data = ("\n".join(text[:2]) + "\n").encode()
    count = (
        select(func.count())
        .select_from(src.source_files)
        .where(src.source_files.c.source_id == "soliq_fiscal")
    )
    before = db.execute(count).scalar_one()
    with pytest.raises(UnprocessableData) as exc:
        paths.stage_export(
            db, LocalObjectStore(get_settings().objects_dir), data, original_name="t.csv",
            settings=get_settings().model_copy(update={"env": "dev", "pseudonym_key": SecretStr("k" * 32)}),
        )  # fmt: skip
    assert exc.value.code == "test_fixture_refused" and db.execute(count).scalar_one() == before


def test_delivered_bytes_never_stored(db: Any, imported: dict[str, Any]) -> None:
    """Only the canonical, pseudonymised form of an export is stored: no TIN, cashier, phone or claim in any object."""
    rows = db.execute(
        select(
            src.source_files.c.file_kind, src.source_files.c.columns, src.source_files.c.storage_key
        ).where(src.source_files.c.source_id == "soliq_fiscal", src.source_files.c.status == "ingested")
    ).all()
    file_store = LocalObjectStore(get_settings().objects_dir)
    assert len(rows) == 2
    for r in rows:
        with file_store.open(r.storage_key) as fh:
            blob = fh.read()
        for value in (b"300000001", b"300000002", b"TEST KASSIR", b"+998000000000", b"TEST-CLAIM-1"):
            assert value not in blob, value
    assert {r.file_kind for r in rows} == {"fiscal_export_v1_staged"}
    csv_columns = next(r.columns for r in rows if r.columns)
    assert "merchant_tin" in csv_columns and "cashier_name" in csv_columns  # names only, never values


def test_read_services(db: Any, imported: dict[str, Any]) -> None:
    with nullcontext(db) as conn:
        page = service.list_receipts(conn, store.EXPORT_SOURCE)
        rejected = service.list_receipts(conn, store.EXPORT_SOURCE, state="rejected")
        detail = service.receipt_detail(conn, UUID(page.items[-1].id))
        summary = service.integrity_summary(conn, store.EXPORT_SOURCE)
        merchants = service.merchant_quality(conn, store.EXPORT_SOURCE)
        overview = {s.source_id: s for s in service.sources_overview(conn)}
        status = service.status(conn)
        mx = service.mxik_overview(conn)
    assert page.total == 5 and rejected.total == 1
    assert all(i.merchant.startswith("M-") and len(i.merchant) == 10 for i in page.items)
    assert detail.provenance == "observed_authorized" and detail.dataset_id == "fiscal_authorized_export"
    assert summary.context.provenance.value == "observed_authorized"
    by_state = {row[0]: row[2] for row in summary.tables[0].rows}
    assert by_state["rejected"] == 1 and by_state["quarantined"] == 1 and by_state["verified"] == 1
    facts = {f.name: f.value for f in summary.facts}
    assert facts["receipts"] == 5
    # the refund (104) is in an eligible state but is not a sale: it never counts as entering analytics
    assert facts["eligible_receipts"] == overview["soliq_fiscal"].eligible_receipts
    assert summary.quality.exclusion_reasons.get("not_a_sale") == 1
    assert merchants.total == 2
    assert (
        overview["soliq_fiscal"].receipts == 5
        and overview["soliq_fiscal"].provenance.value == "observed_authorized"
    )
    assert status.receipts == 5 and status.claims == 0
    sugar = next(m for m in mx.mappings if m.code == "10000000000000001")
    assert sugar.method == "manual" and sugar.evidence["receipt_url"] == TEST_LINK and sugar.lines >= 3


# ------------------------------------------------------------------------------------------------------ snapshot
def _project(conn: Any, path: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    snapshot.write(con, snapshot.gather(conn))
    check_classes(con)
    return con


def test_snapshot_projection_and_analytics(db: Any, imported: dict[str, Any], tmp_path: Path) -> None:
    with nullcontext(db) as conn:
        inputs = snapshot.gather(conn)
        con = _project(conn, tmp_path / "a.duckdb")
        again = _project(conn, tmp_path / "b.duckdb")
    described = inputs.describe()
    export_files = [f for f in described["files"] if f["source_id"] == "soliq_fiscal"]
    assert len(export_files) == 2 and all(len(f["sha256"]) == 64 for f in described["files"])
    meta = con.execute(
        "SELECT dataset_id, provenance, rows FROM meta.datasets WHERE source_id = 'soliq_fiscal'"
    ).fetchall()
    assert meta == [("fiscal_authorized_export", "observed_authorized", 5)]
    obs = con.execute(
        "SELECT product_id, price_type, market_type, freq, unit, price, eligible, reliability_state "
        "FROM obs.price_observations WHERE dataset_id = 'fiscal_authorized_export' "
        "ORDER BY obs_date, entity_id, product_id, price"
    ).fetchall()
    assert len(obs) == 5
    assert {(o[1], o[2], o[3], o[4]) for o in obs} == {("receipt_line", "retail", "day", "t")}
    promo = con.execute(
        "SELECT DISTINCT promo FROM obs.price_observations WHERE dataset_id = 'fiscal_authorized_export'"
    ).fetchall()
    assert promo == [("unknown",)]  # the fixture prints no discount: unknown, never no
    assert sorted((o[0], str(o[5]), o[6]) for o in obs if o[6]) == [
        ("flour", "4000000.0000", True), ("sugar", "14500000.0000", True), ("sugar", "15000000.0000", True),
    ]  # fmt: skip
    entities = con.execute("SELECT entity_id, owner_id, real_identity FROM obs.entities").fetchall()
    assert all(e[0].startswith("M-") and "/" in e[0] and e[2] is False for e in entities)
    tables = ("meta.datasets", "meta.source_files", "fiscal.line_items", "obs.entities", "obs.price_observations",
              "norm.product_keys")  # fmt: skip
    for table in tables:  # deterministic: the same stored data gives the same rows
        q = f"SELECT * FROM {table} ORDER BY ALL"
        assert con.execute(q).fetchall() == again.execute(q).fetchall(), table

    series = analytics.series(con, "snap-test", "fiscal_authorized_export")
    assert series.eligibility.eligible and series.context.provenance.value == "observed_authorized"
    daily = series.tables[0]
    assert daily.row_count == 3 and {c.name for c in daily.columns} >= {
        "obs_date",
        "entity_id",
        "price_median",
    }
    assert sorted(r[11] for r in daily.rows) == [4000.0, 14500.0, 15000.0]  # so‘m per kg
    assert series.quality.exclusion_reasons == {"quarantined": 1, "rejected": 1}

    impact = analytics.impact(con, "snap-test", "fiscal_authorized_export")
    sugar = next(r for r in impact.tables[0].rows if r[0].startswith("sugar"))
    assert sugar[3:6] == [3, 2, 1]  # all, eligible, verified lines
    assert sugar[7] == 14750.0 and sugar[8] == 14500.0
    sampling = analytics.sampling(con, "snap-test", "fiscal_authorized_export")
    facts = {f.name: f.value for f in sampling.facts}
    assert facts["receipts"] == 4 and facts["merchants"] == 2 and facts["unmapped_lines"] == 0

    from xray.modules.surveillance.data import daily_price_types

    assert daily_price_types(con, "fiscal_authorized_export") == ["receipt_line"]


def test_snapshot_without_fiscal_files_is_a_no_op(tmp_path: Path) -> None:
    con = duckdb.connect(str(tmp_path / "empty.duckdb"))
    create_contract_tables(con)
    assert snapshot.write(con, snapshot.FiscalInputs()) == []
    assert con.execute("SELECT count(*) FROM meta.datasets").fetchone() == (0,)
    missing = analytics.series(con, "snap-test", "fiscal_receipt_check")
    assert missing.eligibility.eligible is False and missing.tables == []

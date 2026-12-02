"""Ingestion: the source catalogue, content-addressed files, idempotent re-ingestion, drift and per-record errors."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from xray.core.errors import UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.db.schema import src
from xray.modules.sources import catalog, ingest
from xray.modules.sources.adapters.price_csv import PRICE_CSV_V1
from xray.settings import get_settings

REF = get_settings().reference_dir
SYNTHETIC = Path(__file__).parent / "fixtures" / "uzex-synthetic-monitoring.csv"


@pytest.fixture(scope="module")
def store() -> LocalObjectStore:
    return LocalObjectStore(get_settings().objects_dir)


@pytest.fixture(scope="module")
def seeded(engine: Any, store: LocalObjectStore) -> dict[str, Any]:
    settings = get_settings().model_copy(update={"registry_dir": None})
    with engine.begin() as conn:
        return ingest.seed(conn, store, settings)


def _run(conn: Any, run_id: str) -> Any:
    return conn.execute(select(src.ingestion_runs).where(src.ingestion_runs.c.id == run_id)).one()


def test_seed_writes_catalogue_and_reference_files(engine: Any, seeded: dict[str, Any]) -> None:
    assert seeded["sources"] == len(catalog.SOURCES)
    with engine.connect() as conn:
        ids = set(conn.execute(select(src.sources.c.id)).scalars())
        assert {
            "uzex_monitoring",
            "siat_3780",
            "cbu_rates",
            "uzex_registry_sample",
            "price_observation_csv",
        } <= ids
        statuses = dict(
            conn.execute(
                select(src.source_files.c.original_name, src.source_files.c.status).where(
                    src.source_files.c.origin == "registered_path"
                )
            ).all()
        )
    for name in (
        "siat-3780-2026-11-16.csv",
        "tuman-kuzatuv.csv",
        "usd-iyul-2024.csv",
    ):
        assert statuses[name] == "ingested"


def test_seed_twice_is_a_no_op(engine: Any, store: LocalObjectStore, seeded: dict[str, Any]) -> None:
    settings = get_settings().model_copy(update={"registry_dir": None})
    with engine.begin() as conn:
        files_before = conn.execute(select(func.count()).select_from(src.source_files)).scalar_one()
        mappings_before = conn.execute(select(func.count()).select_from(src.schema_mappings)).scalar_one()
        again = ingest.seed(conn, store, settings)
        assert again["new_mappings"] == 0 and not any(f["new"] for f in again["files"])
        assert conn.execute(select(func.count()).select_from(src.source_files)).scalar_one() == files_before
        assert (
            conn.execute(select(func.count()).select_from(src.schema_mappings)).scalar_one()
            == mappings_before
        )


def test_reingesting_the_same_file_is_a_no_op(
    engine: Any, store: LocalObjectStore, seeded: dict[str, Any], synthetic_monitoring: Any
) -> None:
    data = SYNTHETIC.read_bytes()
    with engine.begin() as conn:
        row, created = ingest.register_file(
            conn, store, "uzex_monitoring", data=data, original_name=SYNTHETIC.name, origin="upload"
        )
        assert not created and row.status == "ingested"
        out = ingest.ingest_file(conn, store, row.id)
        assert out["status"] == "succeeded" and out["stats"]["skipped"] == 1
        dup = ingest.record_duplicate_attempt(conn, row)
        assert dup["stats"]["duplicate_of"] == str(row.id)


def test_drift_is_reported(engine: Any, store: LocalObjectStore, seeded: dict[str, Any]) -> None:
    lines = SYNTHETIC.read_text(encoding="utf-8").splitlines()
    extra = "\n".join([lines[0] + ",izoh"] + [line + "," for line in lines[1:4]]) + "\n"
    missing = (
        "\n".join([lines[0].replace(",manba", "")] + [line.rsplit(",", 1)[0] for line in lines[1:4]]) + "\n"
    )
    with engine.begin() as conn:
        row, _ = ingest.register_file(
            conn,
            store,
            "uzex_monitoring",
            data=extra.encode(),
            original_name="uzex-extra.csv",
            origin="upload",
        )
        out = ingest.ingest_file(conn, store, row.id)
        run = _run(conn, out["run_id"])
        assert run.status == "partially_succeeded" and run.drift["unexpected"] == ["izoh"]
        assert out["file_status"] == "ingested"

        row, _ = ingest.register_file(
            conn,
            store,
            "uzex_monitoring",
            data=missing.encode(),
            original_name="uzex-missing.csv",
            origin="upload",
        )
        out = ingest.ingest_file(conn, store, row.id)
        run = _run(conn, out["run_id"])
        assert run.status == "failed" and run.drift["missing"] == ["manba"]
        assert out["file_status"] == "rejected"


def test_record_errors_carry_line_numbers(
    engine: Any, store: LocalObjectStore, seeded: dict[str, Any]
) -> None:
    body = "\n".join(
        [
            ",".join(PRICE_CSV_V1),
            "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,a",
            "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,abc,,,b",
            "2026-11-03,Do‘kon,,sugar,1 kg,kg,retail_shelf,15000,,,c",
        ]
    )
    with engine.begin() as conn:
        with pytest.raises(UnprocessableData):
            ingest.register_file(
                conn,
                store,
                "price_observation_csv",
                data=body.encode(),
                original_name="narx.csv",
                origin="upload",
            )
        row, _ = ingest.register_file(
            conn,
            store,
            "price_observation_csv",
            data=body.encode(),
            original_name="narx.csv",
            origin="upload",
            data_class="observed_authorized",
        )
        out = ingest.ingest_file(conn, store, row.id)
        assert out["status"] == "partially_succeeded"
        assert (out["stats"]["read"], out["stats"]["accepted"], out["stats"]["rejected"]) == (3, 2, 1)
        errors = conn.execute(
            select(src.ingestion_errors.c.record_ref, src.ingestion_errors.c.code).where(
                src.ingestion_errors.c.run_id == out["run_id"]
            )
        ).all()
        assert [(e.record_ref, e.code) for e in errors] == [("3", "invalid_price")]


def test_unknown_kind_and_wrong_format_are_refused(
    engine: Any, store: LocalObjectStore, seeded: dict[str, Any]
) -> None:
    with engine.begin() as conn:
        with pytest.raises(UnprocessableData) as exc:
            ingest.register_file(
                conn, store, "uzex_monitoring", data=b"x", original_name="notes.txt", origin="upload"
            )
        assert exc.value.code == "unknown_file_kind"
        row, _ = ingest.register_file(
            conn,
            store,
            "siat_3780",
            data=b"\x89PNG\r\n\x1a\n\x00\x00",
            original_name="rasm.csv",
            origin="upload",
        )
        out = ingest.ingest_file(conn, store, row.id)
        assert (out["status"], out["file_status"]) == ("failed", "rejected")
        code = conn.execute(
            select(src.ingestion_errors.c.code).where(src.ingestion_errors.c.run_id == out["run_id"])
        ).scalar_one()
        assert code == "format_mismatch"


def _stored(data: bytes, kind: str, received: datetime) -> ingest.FileRow:
    return ingest.FileRow(
        id=uuid4(), source_id="uzex_monitoring", sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
        original_name="m.csv", storage_key="", origin="fetch", origin_ref=None, file_kind=kind, data_class=None,
        received_at=received, status="ingested", columns=None, row_count=None,
    )  # fmt: skip


def test_entitlement_quarantine_and_open_window(monkeypatch: Any) -> None:
    """On the synthetic monitoring fixture (21.09–16.10.2026, 58 rows): a quarantined sha256 contributes nothing, and a
    document contributes only the dates in the open 28 days before the day it was received (Tashkent)."""
    data = SYNTHETIC.read_bytes()
    received = datetime(2026, 10, 17, 6, tzinfo=UTC)
    monkeypatch.setitem(
        ingest.QUARANTINED, hashlib.sha256(data).hexdigest(), "Karantin (test): sintetik hujjat."
    )
    held = ingest.parse_stored(_stored(data, "monitoring_csv", received), data)
    assert held.prices == [] and held.rows == 58 and held.meta["quarantined_records"] == "58"
    assert held.meta["quarantined"] == "Karantin (test): sintetik hujjat."
    # the 2024 export and its v1 derivative are quarantined in code (README decision 13)
    real = ("c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba",
            "1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b")  # fmt: skip
    assert all("13-qaror" in ingest.QUARANTINED[h] and "pulli obuna" in ingest.QUARANTINED[h] for h in real)

    # The same rows in any other file are limited by the open window of the day the file was received (Tashkent).
    copy = data + b"\n"
    late = ingest.parse_stored(_stored(copy, "monitoring_csv", datetime(2026, 12, 2, 6, tzinfo=UTC)), copy)
    assert late.prices == [] and late.meta["outside_open_window"] == "58"
    timely = ingest.parse_stored(_stored(copy, "monitoring_csv", received), copy)
    assert timely.meta["open_window_start"] == "2026-09-19" and len(timely.prices) == 58
    midway = datetime(2026, 10, 25, 20, 30, tzinfo=UTC)  # already 26.10.2026 in Tashkent
    partial = ingest.parse_stored(_stored(copy, "monitoring_csv", midway), copy)
    assert partial.meta["open_window_start"] == "2026-09-28"
    every = ingest._parse(_stored(copy, "monitoring_csv", midway), copy, contracts=None, data_class=None)
    assert {p.obs_date for p in partial.prices} == {
        p.obs_date for p in every.prices if p.obs_date >= date(2026, 9, 28)
    }
    assert partial.meta["outside_open_window"] == "20"  # 21–25.09: 5 days x 2 sellers x Minimum/Maksimum
    assert min(p.obs_date for p in partial.prices) == date(2026, 9, 28)

    monkeypatch.setattr(ingest, "ENFORCE_ENTITLEMENT", False)  # only tests do this
    assert len(ingest.parse_stored(_stored(data, "monitoring_csv", midway), data).prices) == 58


def test_a_redelivered_2024_copy_is_held_back(engine: Any, store: LocalObjectStore, monkeypatch: Any) -> None:
    """README decision 13: the 2024 uzex.uz sugar file and its v1 derivative left the repository on 2026-12-03; their
    sha256 stay in ingest.QUARANTINED, so a copy delivered again is stored for verification but admits no record. The
    real bytes are no longer in the repository, so a synthetic file stands in under the same reason. Nothing is kept."""
    real = (
        "c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba",
        "1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b",
    )
    assert all("13-qaror" in ingest.QUARANTINED[h] for h in real)
    assert not [
        rel for spec in catalog.SOURCES for rel, _ in spec.reference_files if rel.startswith("uzex-shakar")
    ]
    data = SYNTHETIC.read_bytes().replace(b"\n", b"\r\n")  # its own sha256
    monkeypatch.setitem(ingest.QUARANTINED, hashlib.sha256(data).hexdigest(), ingest.QUARANTINED[real[0]])
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            row, created = ingest.register_file(
                conn,
                store,
                "uzex_monitoring",
                data=data,
                original_name="uzex-redelivered.csv",
                origin="upload",
            )
            out = ingest.ingest_file(conn, store, row.id)
            run = _run(conn, out["run_id"])
            assert created and out["file_status"] == "ingested"  # stored and listed, with the reason
            assert run.stats["quarantined"] == ingest.QUARANTINED[real[0]]
            assert run.stats["price_records"] == 0 and run.stats["read"] == 58
            parsed = ingest.parse_stored(ingest.get_file(conn, row.id), data)
            assert parsed.prices == [] and parsed.meta["quarantined_records"] == "58"
        finally:
            tx.rollback()

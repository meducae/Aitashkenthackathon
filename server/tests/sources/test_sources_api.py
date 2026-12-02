"""The /sources API: registry, uploads (duplicates, guards, permissions), runs, snapshots, inventory, quality, lineage."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import select, update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.ops.jobs import claim, run_one
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import ingest
from xray.settings import get_settings
from xray.warehouse.access import invalidate_cache, open_snapshot

BASE = "/api/v1/sources"
SUGAR_V1 = (get_settings().reference_dir / "uzex-shakar-2024.v1.csv").read_bytes()


def _objects() -> set[str]:
    root = get_settings().objects_dir
    return {p.name for p in root.rglob("*") if p.is_file()} if root.exists() else set()


def _drain(engine: Any, kinds: list[str]) -> list[str]:
    import xray.modules.sources.jobs  # noqa: F401  (registers the handlers)

    outcomes = []
    while (row := claim(engine, kinds)) is not None:
        outcomes.append(run_one(engine, row))
    return outcomes


@pytest.fixture(scope="module")
def seeded(engine: Any) -> Iterator[None]:
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
    with engine.begin() as conn:
        regulatory.load(conn, store, pages, rates)
        ingest.seed(conn, store, settings)
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    yield
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        if previous:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True))
    invalidate_cache()


def test_sources_list_and_detail(client: Any, users: Any, seeded: None) -> None:
    users.login(client, ["analyst"])
    sources = {s["id"]: s for s in client.get(BASE).json()}
    assert {
        "uzex_monitoring",
        "siat_3780",
        "cbu_rates",
        "price_observation_csv",
        "uzex_registry_sample",
    } <= set(sources)
    uzex = sources["uzex_monitoring"]
    assert uzex["provenance"] == "observed_public" and uzex["files_ingested"] >= 1
    assert uzex["file_kinds"][0]["mapping_version"] >= 1 and uzex["attribution"]
    assert uzex["freshness"]["expected_cadence"] == "P1D"
    assert (
        uzex["integration_state"] == "manual_upload"
        and "XRAY_ALLOW_NETWORK_SOURCES" in uzex["integration_note"]
    )
    assert client.get(f"{BASE}/uzex_monitoring").json()["id"] == "uzex_monitoring"
    assert client.get(f"{BASE}/no_such_source").status_code == 404
    files = client.get(f"{BASE}/uzex_monitoring/files").json()
    assert any(f["original_name"] == "uzex-shakar-2024.csv" and f["status"] == "ingested" for f in files)
    fresh = client.get(f"{BASE}/freshness").json()
    assert {f["source_id"]: f["status"] for f in fresh}["price_observation_csv"] == "static"
    fiscal = sources["soliq_fiscal"]  # a documented prerequisite, not an integration
    assert fiscal["integration_state"] == "awaiting_authorization" and fiscal["files_ingested"] == 0
    assert "01.F7" in fiscal["integration_note"] and fiscal["freshness"]["status"] == "never"


def test_upload_permissions_and_guards(client: Any, users: Any, seeded: None, monkeypatch: Any) -> None:
    users.login(client, ["analyst"])
    files = {"file": ("uzex-shakar-2024.v1.csv", SUGAR_V1, "text/csv")}
    assert client.post(f"{BASE}/price_observation_csv/files", files=files).status_code == 403
    users.login(client, ["data_operator"])
    before = _objects()
    r = client.post(
        f"{BASE}/uzex_registry_sample/files", files={"file": ("deals_2024.csv", b"a,b\n", "text/csv")}
    )
    assert r.status_code == 422 and r.json()["code"] == "registry_in_place"
    r = client.post(f"{BASE}/price_observation_csv/files", files=files)  # no data class declared
    assert r.status_code == 422 and r.json()["code"] == "data_class_required"
    r = client.post(
        f"{BASE}/price_observation_csv/files",
        files={"file": ("rasm.csv", b"\x89PNG\r\n\x1a\n\x00\x00\x00", "text/csv")},
        data={"data_class": "observed_public"},
    )
    assert r.status_code == 422 and r.json()["code"] == "format_mismatch"
    assert _objects() == before  # refused uploads are checked before anything is stored
    import xray.modules.sources.router as router_module

    small = get_settings().model_copy(update={"max_upload_mb": 0})
    monkeypatch.setattr(router_module, "get_settings", lambda: small)
    r = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_public"}
    )
    assert r.status_code == 413 and r.json()["code"] == "upload_too_large"


def test_upload_ingest_duplicate_and_run_detail(client: Any, users: Any, engine: Any, seeded: None) -> None:
    users.login(client, ["data_operator"])
    files = {"file": ("uzex-shakar-2024.v1.csv", SUGAR_V1, "text/csv")}
    first = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_public"}
    )
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["duplicate"] is False and body["job"]["kind"] == "source.ingest_file"
    assert body["file"]["data_class"] == "observed_public" and body["file"]["status"] == "received"
    assert _drain(engine, ["source.ingest_file"]) == ["succeeded"]
    runs = client.get(f"{BASE}/runs", params={"source_id": "price_observation_csv"}).json()
    run = runs["items"][0]
    assert run["status"] == "succeeded" and run["stats"]["accepted"] == 508 and run["triggered_by"]
    detail = client.get(f"{BASE}/runs/{run['id']}").json()
    assert detail["files"][0]["status"] == "ingested" and detail["errors"] == []
    assert detail["mapping"]["expected_columns"][0] == "date"

    again = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_public"}
    )
    assert again.status_code == 202 and again.json()["duplicate"] is True and again.json()["job"] is None
    dup = client.get(f"{BASE}/runs/{again.json()['run_id']}").json()
    assert dup["stats"]["skipped"] == 1 and dup["stats"]["duplicate_of"] == body["file"]["id"]
    other = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_authorized"}
    )
    assert other.status_code == 409 and other.json()["code"] == "data_class_conflict"


def test_malformed_workbook_is_rejected_cleanly(client: Any, users: Any, engine: Any, seeded: None) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "not a workbook")
    users.login(client, ["data_operator"])
    r = client.post(
        f"{BASE}/price_observation_csv/files",
        files={"file": ("narxlar.xlsx", buf.getvalue(), "application/octet-stream")},
        data={"data_class": "observed_authorized"},
    )
    assert r.status_code == 202, r.text
    assert _drain(engine, ["source.ingest_file"]) == ["succeeded"]
    files = client.get(f"{BASE}/price_observation_csv/files").json()
    assert next(f for f in files if f["id"] == r.json()["file"]["id"])["status"] == "rejected"
    runs = client.get(f"{BASE}/runs", params={"source_id": "price_observation_csv"}).json()["items"]
    detail = client.get(f"{BASE}/runs/{runs[0]['id']}").json()
    assert "bad_workbook" in str(detail["errors"]) + str(detail["error"]) + str(detail["stats"])


def test_upload_with_record_errors(client: Any, users: Any, engine: Any, seeded: None) -> None:
    users.login(client, ["data_operator"])
    body = (
        "date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row\n"
        "2026-11-02,Do‘kon,,sugar,1 kg,kg,retail_shelf,14900,,,a\n"
        "2026-11-02,Do‘kon,,sugar,1 kg,pud,retail_shelf,14900,,,b\n"
    ).encode()
    r = client.post(
        f"{BASE}/price_observation_csv/files",
        files={"file": ("dokon.csv", body, "text/csv")},
        data={"data_class": "observed_authorized"},
    )
    assert r.status_code == 202
    assert _drain(engine, ["source.ingest_file"]) == ["succeeded"]
    run = client.get(
        f"{BASE}/runs", params={"source_id": "price_observation_csv", "status": "partially_succeeded"}
    )
    detail = client.get(f"{BASE}/runs/{run.json()['items'][0]['id']}").json()
    assert [(e["record_ref"], e["code"]) for e in detail["errors"]] == [("3", "invalid_unit")]


def test_snapshot_build_promote_and_reads(client: Any, users: Any, engine: Any, seeded: None) -> None:
    users.login(client, ["analyst"])
    assert client.post(f"{BASE}/snapshots", json={"promote": True}).status_code == 403
    users.login(client, ["data_operator"])
    job = client.post(f"{BASE}/snapshots", json={"promote": True})
    assert job.status_code == 202 and job.json()["kind"] == "snapshot.build"
    assert client.post(f"{BASE}/snapshots", json={}).json()["job_id"] == job.json()["job_id"]  # one at a time
    assert _drain(engine, ["snapshot.build"]) == ["succeeded"]
    snaps = client.get(f"{BASE}/snapshots").json()
    current = next(s for s in snaps if s["is_current"])
    assert (
        current["status"] == "ready"
        and current["contract_version"]
        and current["tables"]["obs.price_observations"]
    )

    datasets = {d["dataset_id"]: d for d in client.get(f"{BASE}/datasets").json()}
    assert datasets["uzex_monitoring"]["calendar"]["basis"] == "weekday_rule"
    upload = next(d for d in datasets.values() if d["source_id"] == "price_observation_csv"
                  and d["data_class"] == "observed_public")  # fmt: skip
    assert upload["rows"] == 508 and upload["files"][0]["sha256"]

    quality = client.get(f"{BASE}/datasets/siat_3780/quality").json()
    assert quality["missing_published_values"] > 0 and quality["data_class"] == "aggregated_observations"
    assert any(p["table_name"] == "obs.price_observations" for p in quality["profiles"])
    assert client.get(f"{BASE}/datasets/nope/quality").status_code == 422

    users.login(client, ["analyst"])
    con = open_snapshot(current["id"], _snapshot_path(engine, current["id"]))
    obs_id = con.execute(
        "SELECT observation_id FROM obs.price_observations WHERE dataset_id = 'uzex_monitoring' ORDER BY 1 LIMIT 1"
    ).fetchone()[0]
    con.close()
    lineage = client.get(
        f"{BASE}/lineage", params={"dataset_id": "uzex_monitoring", "observation_id": obs_id}
    ).json()
    assert lineage["file"]["name"] == "uzex-shakar-2024.csv" and lineage["line"] >= 2
    assert lineage["raw"]["sana"] == lineage["obs_date"] and lineage["ingestion_runs"]

    r = client.post(
        f"{BASE}/quarantine/decisions",
        json={
            "dataset_id": "uzex_monitoring",
            "record_id": obs_id,
            "decision": "accept",
            "rationale": "tekshirildi",
        },
    )
    assert r.status_code == 403  # analysts do not decide
    users.login(client, ["data_operator"])
    r = client.post(
        f"{BASE}/quarantine/decisions",
        json={
            "dataset_id": "uzex_monitoring",
            "record_id": obs_id,
            "decision": "accept",
            "rationale": "tekshirildi",
        },
    )
    assert r.status_code == 422 and r.json()["code"] == "decisions_not_supported"

    promoted = client.post(f"{BASE}/snapshots/{current['id']}/promote")
    assert promoted.status_code == 200 and promoted.json()["is_current"]


def _snapshot_path(engine: Any, snapshot_id: str) -> str:
    with engine.connect() as conn:
        return str(
            conn.execute(select(ana.snapshots.c.path).where(ana.snapshots.c.id == snapshot_id)).scalar_one()
        )

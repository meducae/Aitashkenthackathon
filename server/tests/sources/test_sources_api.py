"""The /sources API: registry, uploads (duplicates, guards, permissions), runs, snapshots, inventory, quality, lineage."""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select, text, update

from xray.contracts.retail import DATASETS as RETAIL_DATASETS
from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE as FISCAL_DATASETS
from xray.modules.ops.jobs import claim, run_one
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import catalog, ingest, verify
from xray.modules.sources import service as sources_service
from xray.modules.sources.adapters.common import parse_decimal
from xray.settings import get_settings
from xray.warehouse.access import invalidate_cache, open_snapshot

BASE = "/api/v1/sources"
SYNTHETIC_V1 = (Path(__file__).parent / "fixtures" / "uzex-synthetic-monitoring.v1.csv").read_bytes()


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
def seeded(engine: Any, synthetic_monitoring: Any, narxstat_excerpts: Any) -> Iterator[None]:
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
        and "jonli yangilash o‘chirilgan" in uzex["integration_note"]
        and "XRAY_" not in uzex["integration_note"]  # plain Uzbek on /manbalar, no setting names
    )
    assert client.get(f"{BASE}/uzex_monitoring").json()["id"] == "uzex_monitoring"
    assert client.get(f"{BASE}/no_such_source").status_code == 404
    files = client.get(f"{BASE}/uzex_monitoring/files").json()
    assert any(
        f["original_name"] == "uzex-synthetic-monitoring.csv" and f["status"] == "ingested" for f in files
    )
    assert all(f["received_by"] is None for f in files if f["origin"] != "upload")  # nobody uploaded a seed
    fresh = client.get(f"{BASE}/freshness").json()
    for f in fresh:  # the stale note reads in words with a dd.mm.yyyy date, never «P7D» or an ISO date
        if f["status"] == "stale":
            assert re.fullmatch(
                r"Oxirgi kuzatuv \d{2}\.\d{2}\.\d{4}; kutilgan davriylik: [a-z‘ ]+\.", f["note"]
            ), f
    assert {f["source_id"]: f["status"] for f in fresh}["price_observation_csv"] == "static"
    fiscal = sources["soliq_fiscal"]  # a documented prerequisite, not an integration
    assert fiscal["integration_state"] == "awaiting_authorization" and fiscal["files_ingested"] == 0
    note = fiscal[
        "integration_note"
    ]  # the prerequisite in plain Uzbek, no internal GAPS references on screen
    assert "kirish huquqi" in note and "GAPS" not in note and fiscal["freshness"]["status"] == "never"


def test_upload_permissions_and_guards(
    client: Any, users: Any, engine: Any, seeded: None, monkeypatch: Any
) -> None:
    analyst = users.login(client, ["analyst"])
    files = {"file": ("uzex-synthetic-monitoring.v1.csv", SYNTHETIC_V1, "text/csv")}
    # analysts upload their own CSV v1 observations (observations.submit): past the permission to the next check
    r = client.post(f"{BASE}/price_observation_csv/files", files=files)
    assert r.status_code == 422 and r.json()["code"] == "data_class_required"
    # ... declaring only their own authorized observations or a synthetic test file: a public, aggregated or
    # estimated class would put the file in the real-data family, which needs sources.manage (xray-review U1)
    before = _objects()
    for data_class in ("observed_public", "aggregated_observations", "estimated_parameters"):
        r = client.post(f"{BASE}/price_observation_csv/files", files=files, data={"data_class": data_class})
        assert r.status_code == 403, (data_class, r.text)
        assert r.json()["code"] == "data_class_not_permitted"
    assert _objects() == before  # refused before anything is stored
    with engine.connect() as conn:
        denied = conn.execute(
            text(
                "SELECT resource_id, details->>'reason' FROM audit.events "
                "WHERE action = 'authz.denied' AND actor_username = :u"
            ),
            {"u": analyst["user"]["username"]},
        ).all()
    assert sorted(tuple(d) for d in denied) == [
        ("price_observation_csv:aggregated_observations", "data_class_not_permitted"),
        ("price_observation_csv:estimated_parameters", "data_class_not_permitted"),
        ("price_observation_csv:observed_public", "data_class_not_permitted"),
    ]
    import xray.modules.sources.router as router_module

    with monkeypatch.context() as m:  # the allowed classes pass to the next check; nothing is stored
        m.setattr(
            router_module, "get_settings", lambda: get_settings().model_copy(update={"max_upload_mb": 0})
        )
        for data_class in ("observed_authorized", "synthetic_evaluation"):
            r = client.post(
                f"{BASE}/price_observation_csv/files", files=files, data={"data_class": data_class}
            )
            assert r.status_code == 413 and r.json()["code"] == "upload_too_large", (data_class, r.text)
    # ... and nothing else (sources.manage)
    r = client.post(
        f"{BASE}/narxstat_weekly/files", files={"file": ("narxtahlil-2026-11-25.csv", b"x", "text/csv")}
    )
    assert r.status_code == 403 and r.json()["code"] == "permission_denied"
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
    small = get_settings().model_copy(update={"max_upload_mb": 0})
    monkeypatch.setattr(router_module, "get_settings", lambda: small)
    r = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_public"}
    )
    assert r.status_code == 413 and r.json()["code"] == "upload_too_large"


def test_upload_ingest_duplicate_and_run_detail(client: Any, users: Any, engine: Any, seeded: None) -> None:
    operator = users.login(client, ["data_operator"])
    files = {"file": ("uzex-synthetic-monitoring.v1.csv", SYNTHETIC_V1, "text/csv")}
    first = client.post(
        f"{BASE}/price_observation_csv/files", files=files, data={"data_class": "observed_public"}
    )
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["duplicate"] is False and body["job"]["kind"] == "source.ingest_file"
    assert body["file"]["data_class"] == "observed_public" and body["file"]["status"] == "received"
    assert body["file"]["received_by"] == operator["user"]["username"]
    listed = client.get(f"{BASE}/price_observation_csv/files").json()
    assert (
        next(f for f in listed if f["id"] == body["file"]["id"])["received_by"]
        == operator["user"]["username"]
    )
    assert _drain(engine, ["source.ingest_file"]) == ["succeeded"]
    runs = client.get(f"{BASE}/runs", params={"source_id": "price_observation_csv"}).json()
    run = runs["items"][0]
    assert run["status"] == "succeeded" and run["stats"]["accepted"] == 58 and run["triggered_by"]
    detail = client.get(f"{BASE}/runs/{run['id']}").json()
    assert detail["files"][0]["status"] == "ingested" and detail["errors"] == []
    assert detail["files"][0]["received_by"] == operator["user"]["username"]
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
    assert upload["rows"] == 58 and upload["files"][0]["sha256"]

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
    assert lineage["file"]["name"] == "uzex-synthetic-monitoring.csv" and lineage["line"] >= 2
    assert lineage["raw"]["sana"] == lineage["obs_date"] and lineage["ingestion_runs"]
    for dataset_id, observation_id in (("uzex_monitoring", "eski:id"), ("csv_0000dead", obs_id)):
        r = client.get(f"{BASE}/lineage", params={"dataset_id": dataset_id, "observation_id": observation_id})
        assert r.status_code == 404 and r.json()["code"] == "observation_not_in_snapshot", r.json()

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
    assert r.status_code == 404 and r.json()["code"] == "record_not_in_queue"  # no finding, nothing to decide
    r = client.post(
        f"{BASE}/quarantine/decisions",
        json={"dataset_id": "nope", "record_id": obs_id, "decision": "accept", "rationale": "tekshirildi"},
    )
    assert r.status_code == 422 and r.json()["code"] == "decisions_not_supported"

    promoted = client.post(f"{BASE}/snapshots/{current['id']}/promote")
    assert promoted.status_code == 200 and promoted.json()["is_current"]


def _current(engine: Any) -> tuple[str, str]:
    """The snapshot test_snapshot_build_promote_and_reads promoted (current until the module's teardown)."""
    with engine.connect() as conn:
        row = conn.execute(
            select(ana.snapshots.c.id, ana.snapshots.c.path).where(ana.snapshots.c.is_current)
        ).one()
    return str(row[0]), str(row[1])


def _cell_values(raw: dict[str, str]) -> set[Decimal]:
    values = set()
    for cell in raw.values():
        try:
            values.add(parse_decimal(cell).quantize(Decimal("0.0001")))
        except ValueError:
            continue
    return values


def test_every_csv_observation_points_at_the_row_that_holds_its_value(engine: Any, seeded: None) -> None:
    """Lineage of each public CSV observation returns its own raw row: uzex rows by contract, date, bound and value;
    SIAT rows by category code and month; uploaded rows by value."""
    snapshot_id, path = _current(engine)
    con = open_snapshot(snapshot_id, path)
    rows = con.execute(
        """SELECT o.dataset_id, o.observation_id, o.obs_date, o.price, o.price_type, o._line
           FROM obs.price_observations o JOIN meta.source_files f ON f.file_id = o._file_id
           WHERE f.name LIKE '%.csv' AND o.data_class IN ('observed_public', 'aggregated_observations')
           ORDER BY 1, 2"""
    ).fetchall()
    assert {r[0] for r in rows} >= {"uzex_monitoring", "siat_3780", "narxstat_weekly"}
    assert {r[4] for r in rows if r[0] == "uzex_monitoring"} == {"range_min", "range_max"}
    bound = {"range_min": "Minimum", "range_max": "Maksimum"}
    wrong = []
    lines: dict[str, tuple[int, dict[str, str] | None]] = {}
    with engine.connect() as conn:
        for dataset_id, observation_id, obs_date, price, price_type, line in rows:
            out = sources_service.lineage(conn, con, snapshot_id, dataset_id, observation_id)
            lines[observation_id] = (out.line, out.raw)
            raw = out.raw
            if out.line != line or raw is None:
                ok = False
            elif dataset_id == "uzex_monitoring":
                ok = (
                    raw["sana"] == obs_date.isoformat()
                    and raw["narx_turi"] == bound[price_type]
                    and parse_decimal(raw["narx"]).quantize(Decimal("0.0001")) == Decimal(price)
                    and f"contractid={observation_id.split(':')[0]}&" in raw["manba"]
                )
            elif (
                dataset_id == "narxstat_weekly"
            ):  # territory:code:week (Monday):price type; per kg/litr/m³/10 dona
                territory, code, week = observation_id.split(":")[:3]
                published = date.fromisoformat(raw["sana"])
                monday = published - timedelta(days=published.weekday())
                per = {"kg": Decimal("0.001"), "litr": Decimal(1), "m³": Decimal(1), "10 dona": Decimal(10)}
                ok = (
                    (raw["saoto"], raw["mahsulot_kodi"], monday.isoformat()) == (territory, code, week)
                    and obs_date == monday
                    and (parse_decimal(raw["narx_som"]) / per[raw["birlik"]]).quantize(Decimal("0.0001"))
                    == Decimal(price)
                )
            elif dataset_id == "siat_3780":  # a row per category, a column per month; prices are per kg there
                code, period = observation_id.split(":")[:2]
                cell = raw.get(f"{period[:4]}-M{period[5:7]}", "")
                ok = raw["Code"] == code and bool(cell) and parse_decimal(cell) > 0
            else:
                ok = Decimal(price) in _cell_values(raw)
            if not ok:
                wrong.append((dataset_id, observation_id, line, raw))
    con.close()
    assert not wrong, wrong[:3]

    # The shape that once sent lineage to a neighbouring date (xray-web's four cases in the real export): one
    # contract's minima, newest first, Minimum above Maksimum, around a weekend. On the synthetic fixture each minimum
    # resolves to its own line (fixtures/README.md).
    for day, line, value in (
        ("2026-10-01", 22, "12058000.00"),
        ("2026-10-02", 20, "12063000.00"),
        ("2026-10-05", 18, "12071000.00"),
        ("2026-10-06", 16, "12079000.00"),
    ):
        got_line, raw = lines[f"900101:{day}:range_min:range_min"]
        assert got_line == line and raw is not None
        assert (raw["sana"], raw["narx_turi"], raw["sotuvchi"], raw["narx"]) == (
            day,
            "Minimum",
            "S-01 (sintetik)",
            value,
        )


def test_reparse_proves_snapshot_rows_from_the_stored_raw_files(
    engine: Any, seeded: None, tmp_path: Any
) -> None:
    snapshot_id, path = _current(engine)
    con = open_snapshot(snapshot_id, path)
    # rows of the sources' adapters; other modules' hook datasets (retail exports, fiscal receipts) have their own
    refs = con.execute(
        "SELECT o.dataset_id, o.observation_id FROM obs.price_observations o JOIN meta.datasets d USING (dataset_id) "
        "WHERE o.data_class <> 'synthetic_evaluation' AND d.source_id IN (SELECT unnest(?)) "
        "AND o.dataset_id NOT IN (SELECT unnest(?)) ORDER BY 1, 2",
        [[s.id for s in catalog.SOURCES], [*RETAIL_DATASETS, *FISCAL_DATASETS.values()]],
    ).fetchall()
    factors = con.execute(
        "SELECT dataset_id, factor_id, obs_date FROM obs.factor_observations WHERE factor_id = 'usd_uzs' ORDER BY 3"
    ).fetchall()
    assert refs and factors
    with engine.connect() as conn:
        out = verify.reparse_observations(conn, con, refs)
        rates = verify.reparse_factors(conn, con, factors)
        assert len(out) == len(refs) and all(r.matches and r.error is None for r in out), [
            r for r in out if not r.matches
        ][:2]
        assert all(r.matches for r in rates), [r for r in rates if not r.matches][:2]
        maximum = next(
            r for r in out if r.dataset_id == "uzex_monitoring" and r.observation_id.endswith(":range_max")
        )
        assert maximum.parsed is not None and maximum.document is not None
        assert maximum.parsed["price"] == maximum.snapshot["price"] and maximum.parsed["raw_value"]
        assert (
            maximum.document.sha256
            == con.execute(
                "SELECT sha256 FROM meta.source_files WHERE file_id = ?", [maximum.document.file_id]
            ).fetchone()[0]
        )

        missing = verify.reparse_observations(conn, con, [("uzex_monitoring", "nope")])
        assert missing[0].error == "not_in_snapshot" and not missing[0].matches

        # Bytes that no longer match the recorded sha256 prove nothing: the record is not parsed.
        row = ingest.get_file(conn, UUID(maximum.document.file_id))
        assert (
            row.origin == "upload" and row.storage_key
        )  # the synthetic monitoring document, stored by sha256
        stored = LocalObjectStore(get_settings().objects_dir).path(row.storage_key)
        target = tmp_path / "tampered-store" / stored.relative_to(get_settings().objects_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(stored.read_bytes() + b"\n")
        tampered_store = LocalObjectStore(tmp_path / "tampered-store")
        changed = verify.reparse_observations(
            conn,
            con,
            [("uzex_monitoring", maximum.observation_id)],
            store=tampered_store,
            settings=get_settings(),
        )
        assert changed[0].error == "sha256_mismatch" and changed[0].parsed is None
    con.close()


def _snapshot_path(engine: Any, snapshot_id: str) -> str:
    with engine.connect() as conn:
        return str(
            conn.execute(select(ana.snapshots.c.path).where(ana.snapshots.c.id == snapshot_id)).scalar_one()
        )


def test_narxstat_weekly_rows_are_traceable_and_reproducible(engine: Any, seeded: None) -> None:
    """The person-downloaded narx.stat.uz files (here: the committed excerpts) end up as weekly district and region
    averages of class aggregated_observations; each row's lineage is its own ';' line, and a re-parse of the stored
    file reproduces every row."""
    snapshot_id, path = _current(engine)
    con = open_snapshot(snapshot_id, path)
    try:
        meta = con.execute(
            "SELECT provenance, observation_kind, notes FROM meta.datasets WHERE dataset_id = 'narxstat_weekly'"
        ).fetchone()
        assert meta is not None
        assert meta[:2] == ("aggregated_observations", "district_retail_prices")
        notes = " ".join(json.loads(meta[2]))
        assert "inson" in notes and "28 kun" in notes and "30 kunlik" in notes and "narx.stat.uz" in notes
        types = con.execute(
            """SELECT e.entity_type, o.price_type, count(*) FROM obs.price_observations o
               JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
               WHERE o.dataset_id = 'narxstat_weekly' GROUP BY 1, 2 ORDER BY 1"""
        ).fetchall()
        assert types == [
            ("district_aggregate", "district_average", 12),
            ("region_aggregate", "average_market", 4),
        ]
        series = con.execute(
            """SELECT obs_date, price, _line, observation_id FROM obs.price_observations
               WHERE dataset_id = 'narxstat_weekly' AND entity_id = 'narxstat:1726290' AND product_id = 'sugar'
               ORDER BY obs_date"""
        ).fetchall()
        assert [(r[0].isoformat(), r[1], r[2]) for r in series] == [
            ("2026-11-16", Decimal("13000000.0000"), 7),
            ("2026-11-23", Decimal("12916666.6667"), 7),
        ]
        refs = con.execute(
            "SELECT dataset_id, observation_id FROM obs.price_observations WHERE dataset_id = 'narxstat_weekly'"
        ).fetchall()
        with engine.connect() as conn:
            out = sources_service.lineage(conn, con, snapshot_id, "narxstat_weekly", series[-1][3])
            reparsed = verify.reparse_observations(conn, con, [(r[0], r[1]) for r in refs])
        assert out.line == 7 and out.raw is not None
        assert (out.raw["hudud"], out.raw["mahsulot"], out.raw["narx_som"]) == (
            "Yashnobod tumani", "Shakar", "12916.666666666666",
        )  # fmt: skip
        assert len(reparsed) == 16 and all(r.matches for r in reparsed)
        # 716 list: bread from first-grade flour and fresh milk are labelled needs_review, never monitored as its goods
        monitored = con.execute(
            "SELECT product_id FROM obs.monitored_products WHERE registry_id = 'essential_goods'"
        ).fetchall()
        assert {"bread", "milk_fresh"}.isdisjoint({m[0] for m in monitored})
        assert "milk_packaged" in {m[0] for m in monitored}
    finally:
        con.close()

"""verify-upload against ingest and the snapshot build. The synthetic fixture (a test fixture, not data) is uploaded as a
source file, ingested and built into a real snapshot; verify-upload computes the same file in memory. Both must give
the same dataset id, observations (matched by file line), entities and codes, product keys, trading calendar, and the
same episodes and signals with the same cited lines. The one deliberate difference is the observation id itself:
`line:<n>` in verify-upload, the record key in the build (upload.py docstring)."""

from __future__ import annotations

import hashlib
from typing import Any

import duckdb
import pytest
from surveillance_helpers import NO_RATES, synthetic_fixture_bytes

from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import Provenance
from xray.modules.regulatory.service import monitored_products
from xray.modules.sources import ingest
from xray.modules.surveillance import data, upload
from xray.modules.surveillance.rules import default_rules
from xray.modules.surveillance.service import compute_dataset
from xray.settings import get_settings
from xray.warehouse.build import build_snapshot
from xray.warehouse.build.observed import upload_dataset_id

DATA_CLASS = Provenance.synthetic_evaluation

OBSERVATIONS = (
    "SELECT _line, obs_date, freq, entity_id, owner_id, product_id, product_key, spec_label, market_type, region_id, "
    "price_type, price, unit, quantity, data_class, reliability_state, eligible "
    "FROM obs.price_observations WHERE dataset_id = ? ORDER BY _line"
)
ENTITIES = "SELECT * EXCLUDE (dataset_id) FROM obs.entities WHERE dataset_id = ? ORDER BY entity_id"
PRODUCT_KEYS = "SELECT * FROM norm.product_keys WHERE dataset_id = ? ORDER BY product_key"
CALENDAR = (
    "SELECT c.calendar_id, c.cal_date, c.is_trading_day, c.basis FROM obs.trading_calendar c "
    "JOIN meta.datasets d ON d.calendar_id = c.calendar_id WHERE d.dataset_id = ? ORDER BY c.cal_date"
)
DATASET = (
    "SELECT dataset_id, source_id, provenance, observation_kind, coverage_start, coverage_end, rows, calendar_id "
    "FROM meta.datasets WHERE dataset_id = ?"
)


@pytest.fixture(scope="module")
def stored(engine) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """The fixture through the real pipeline: register, ingest, build (not promoted)."""
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    raw = synthetic_fixture_bytes()
    with engine.begin() as conn:
        ingest.seed(conn, store, settings)
        row, created = ingest.register_file(
            conn,
            store,
            "price_observation_csv",
            data=raw,
            original_name="synthetic_sugar_v1.csv",
            origin="upload",
            data_class=DATA_CLASS.value,
        )
        if created or row.status == "received":
            ingest.ingest_file(conn, store, row.id)
        monitored = monitored_products(conn)
    built = build_snapshot(engine, promote=False, settings=settings)
    return {"raw": raw, "received_on": row.received_at.date(), "monitored": monitored, "path": built.path}


def _rows(con: duckdb.DuckDBPyConnection, sql: str, dataset_id: str) -> list[tuple[Any, ...]]:
    return con.execute(sql, [dataset_id]).fetchall()


def _findings(con: duckdb.DuckDBPyConnection, dataset_id: str) -> tuple[set[Any], set[Any]]:
    """Episodes and signals, with every cited observation as its file line."""
    lines = dict(
        con.execute(
            "SELECT observation_id, _line FROM obs.price_observations WHERE dataset_id = ?", [dataset_id]
        ).fetchall()
    )
    meta = data.require_dataset(con, dataset_id)
    comp = compute_dataset(con, meta, default_rules(), NO_RATES, market_signals=False)
    episodes = {
        (e.series_key, e.entity_id, e.entity_label, e.before_date, e.start_date, e.end_date, e.before_price,
         e.end_price, e.increases, e.missing_trading_days, e.status, tuple(lines[i] for i in e.observation_ids))
        for e in comp.episodes()
    }  # fmt: skip
    signals = {
        (s.signal_key, s.kind, s.series_key, s.start_date, s.end_date, s.priority_tier,
         tuple(lines[i] for i in s.evidence_ids))
        for s in comp.signals
    }  # fmt: skip
    return episodes, signals


def test_verify_upload_keys_the_file_as_ingest_and_build_do(stored) -> None:  # type: ignore[no-untyped-def]
    raw = stored["raw"]
    up = upload.parse_upload(raw, DATA_CLASS, stored["received_on"])
    dataset_id = upload_dataset_id(hashlib.sha256(raw).hexdigest())
    assert up.dataset.dataset_id == dataset_id and up.rejected == [] and len(up.records) == 68
    memory = upload.load_into_duckdb(up, stored["monitored"])
    snapshot = duckdb.connect(stored["path"], read_only=True)
    try:
        for sql in (OBSERVATIONS, ENTITIES, PRODUCT_KEYS, CALENDAR, DATASET):
            built, verified = _rows(snapshot, sql, dataset_id), _rows(memory, sql, dataset_id)
            assert built and built == verified, sql
        codes = {r[0] for r in _rows(memory, ENTITIES, dataset_id)}
        assert codes and all(c.startswith("E-") for c in codes)  # synthetic: codes, never the sellers' names
        assert {
            i for (i,) in memory.execute("SELECT observation_id FROM obs.price_observations").fetchall()
        } == {f"line:{n}" for n in range(2, 70)}
        built_episodes, built_signals = _findings(snapshot, dataset_id)
        memory_episodes, memory_signals = _findings(memory, dataset_id)
        assert len(built_episodes) == 9 and built_episodes == memory_episodes  # test_surveillance_recompute
        assert built_signals and built_signals == memory_signals
    finally:
        snapshot.close()
        memory.close()


def test_the_endpoint_reports_the_same_findings(stored) -> None:  # type: ignore[no-untyped-def]
    """verify_upload's response carries the in-memory findings: the signal keys match the snapshot's."""
    raw = stored["raw"]
    dataset_id = upload_dataset_id(hashlib.sha256(raw).hexdigest())
    out = upload.verify_upload(
        raw,
        DATA_CLASS,
        default_rules(),
        NO_RATES,
        received_on=stored["received_on"],
        monitored=stored["monitored"],
    )
    snapshot = duckdb.connect(stored["path"], read_only=True)
    try:
        _, built_signals = _findings(snapshot, dataset_id)
    finally:
        snapshot.close()
    assert {s.signal_key for s in out.signals} == {s[0] for s in built_signals}
    assert out.episodes_total == 9 and out.rows_accepted == 68

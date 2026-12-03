"""Snapshot builder over the committed reference files and the synthetic monitoring fixture: datasets, classes, calendars, factors, determinism, promotion.
The organizer-registry reconciliation is in test_reconciliation.py (marked `dataset`)."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest
from sqlalchemy import select, update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import ingest
from xray.settings import get_settings
from xray.warehouse.build import build_snapshot
from xray.warehouse.contract import contract_tables

PRICE_CSV = (get_settings().reference_dir / "examples" / "price-observations-v1.csv").read_bytes()
SYNTHETIC = Path(__file__).parent / "fixtures" / "uzex-synthetic-monitoring.csv"
REAL_2024_SHA256 = (
    "c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba",
    "1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b",
)


@pytest.fixture(scope="module")
def settings() -> Any:
    return get_settings().model_copy(update={"registry_dir": None})


@pytest.fixture(scope="module")
def inputs(engine: Any, settings: Any, synthetic_monitoring: Any) -> None:
    store = LocalObjectStore(settings.objects_dir)
    pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
    with engine.begin() as conn:
        regulatory.load(conn, store, pages, rates)
        ingest.seed(conn, store, settings)
        row, created = ingest.register_file(
            conn,
            store,
            "price_observation_csv",
            data=PRICE_CSV,
            original_name="price-observations-v1.csv",
            origin="upload",
            data_class="observed_authorized",
        )
        if created or row.status == "received":
            ingest.ingest_file(conn, store, row.id)


@pytest.fixture(scope="module")
def built(engine: Any, inputs: None, settings: Any) -> Any:
    return build_snapshot(engine, promote=False, settings=settings)


def _q(path: str, sql: str, *params: Any) -> list[tuple[Any, ...]]:
    con = duckdb.connect(path, read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def test_datasets_and_classes(built: Any) -> None:
    datasets = {d["dataset_id"]: d for d in built.datasets}
    assert {"uzex_monitoring", "siat_3780", "narxtahlil_districts", "cbu_rates", "cbu_base_rate"} <= set(
        datasets
    )
    assert "uzex_registry_sample" not in datasets  # no registry directory in this build
    upload = next(d for d in datasets.values() if d["dataset_id"].startswith("csv_"))
    assert upload["class"] == "observed_authorized" and upload["rows"] == 5
    assert (
        upload["calendar_id"] == f"{upload['dataset_id']}:weekdays"
    )  # a sample of sellers: weekday_rule (2.3.0)
    assert (
        datasets["uzex_monitoring"]["class"] == "observed_public"
        and datasets["uzex_monitoring"]["rows"] == 58  # the synthetic fixture; the 2024 export is quarantined
    )
    assert datasets["siat_3780"]["class"] == "aggregated_observations"
    rows = _q(
        built.path,
        "SELECT dataset_id, count(DISTINCT data_class) FROM obs.price_observations GROUP BY 1 HAVING count(DISTINCT "
        "data_class) > 1",
    )
    assert rows == []
    assert _q(built.path, "SELECT count(*) FROM obs.price_observations WHERE price <= 0")[0][0] == 0


def test_uzex_sugar_series_and_calendar(built: Any) -> None:
    series = _q(
        built.path,
        "SELECT entity_id, price_type, count(*) FROM obs.price_observations WHERE dataset_id = 'uzex_monitoring' "
        "GROUP BY 1, 2 ORDER BY 1, 2",
    )
    assert len(series) == 4 and sum(s[2] for s in series) == 58
    cal_id = _q(built.path, "SELECT calendar_id FROM meta.datasets WHERE dataset_id = 'uzex_monitoring'")[0][
        0
    ]
    assert cal_id == "uzex_monitoring:weekdays"
    days = _q(
        built.path,
        "SELECT basis, count(*) FILTER (WHERE is_trading_day), count(*) FROM obs.trading_calendar "
        "WHERE calendar_id = ? GROUP BY 1",
        cal_id,
    )
    assert (days[0][0], days[0][1], days[0][2]) == ("weekday_rule", 20, 26)  # 21.09–16.10.2026
    # every observed day is a trading day; weekdays without a row are trading days too (missing, not closed)
    assert (
        _q(
            built.path,
            "SELECT count(*) FROM (SELECT DISTINCT obs_date FROM obs.price_observations WHERE dataset_id = "
            "'uzex_monitoring') o LEFT JOIN obs.trading_calendar c ON c.calendar_id = ? AND c.cal_date = o.obs_date "
            "WHERE NOT coalesce(c.is_trading_day, false)",
            cal_id,
        )[0][0]
        == 0
    )
    entities = _q(
        built.path,
        "SELECT display_label, real_identity FROM obs.entities WHERE dataset_id = 'uzex_monitoring'",
    )
    assert sorted(entities) == [("S-01 (sintetik)", True), ("S-02 (sintetik)", True)]


def test_factors_are_official_and_separate(built: Any) -> None:
    rows = {
        r[0]: r[1:]
        for r in _q(
            built.path,
            "SELECT dataset_id, factor_id, data_class, count(*) FROM obs.factor_observations GROUP BY 1, 2, 3",
        )
    }
    assert rows["cbu_rates"][:2] == ("usd_uzs", "observed_public")
    assert rows["cbu_base_rate"][:2] == ("cbu_base_rate", "observed_public")
    rate = _q(
        built.path,
        "SELECT value FROM obs.factor_observations WHERE factor_id = 'cbu_base_rate' AND obs_date = DATE '2025-03-24'",
    )
    assert rate == [(14.0,)]


def test_siat_missing_cells_stay_in_ref(built: Any) -> None:
    missing = _q(
        built.path,
        "SELECT count(*) FROM ref.observations o JOIN ref.series s USING (series_id) "
        "WHERE s.dataset_id = 'siat_3780' AND o.is_missing AND o.value IS NULL",
    )[0][0]
    assert missing > 0
    assert (
        _q(built.path, "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'siat_3780'")[0][0]
        == 5481
    )


def test_lineage_points_to_stored_files(built: Any) -> None:
    orphans = _q(
        built.path,
        "SELECT count(*) FROM obs.price_observations o LEFT JOIN meta.source_files f ON f.file_id = o._file_id "
        "WHERE f.file_id IS NULL AND o.dataset_id NOT IN (SELECT dataset_id FROM meta.dataset_demo)",
    )[0][0]
    assert orphans == 0
    # generated demo rows (decision 53) have no file: their lineage is the generator in meta.dataset_demo
    unlisted = _q(
        built.path,
        "SELECT count(*) FROM obs.price_observations WHERE _file_id IS NULL "
        "AND dataset_id NOT IN (SELECT dataset_id FROM meta.dataset_demo)",
    )[0][0]
    assert unlisted == 0


def test_same_inputs_same_tables(engine: Any, built: Any, settings: Any) -> None:
    again = build_snapshot(engine, promote=False, settings=settings)

    def digest(path: str) -> dict[str, Any]:
        con = duckdb.connect(path, read_only=True)
        try:
            return {
                t: con.execute(f"SELECT count(*), coalesce(sum(hash(x)), 0) FROM {t} x").fetchone()
                for t in contract_tables()
                if t != "meta.snapshot"
            }
        finally:
            con.close()

    assert digest(built.path) == digest(again.path)
    assert again.snapshot_id != built.snapshot_id


def test_promote_sets_current(engine: Any, inputs: None, settings: Any) -> None:
    from xray.warehouse.access import current_snapshot, invalidate_cache

    with engine.connect() as conn:
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    result = build_snapshot(engine, promote=True, settings=settings)
    try:
        assert current_snapshot()[0] == result.snapshot_id
        with engine.connect() as conn:
            row = conn.execute(select(ana.snapshots).where(ana.snapshots.c.id == result.snapshot_id)).one()
        assert row.status == "ready" and row.is_current and row.bytes == result.bytes
        assert row.inputs["inputs_sha256"]
    finally:
        with engine.begin() as conn:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
            if previous:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        invalidate_cache()


def test_quarantined_and_out_of_window_rows_never_reach_a_snapshot(
    engine: Any, inputs: None, settings: Any, monkeypatch: Any
) -> None:
    """A quarantined document (by sha256) is stored but contributes nothing; the dataset says which file was held back,
    how many records and why. tuman-kuzatuv.csv (a bot-closed source) is quarantined for real; the synthetic monitoring
    file stands in for the 2024 export (README decision 13). Other sources are untouched."""
    sha = hashlib.sha256(SYNTHETIC.read_bytes()).hexdigest()
    monkeypatch.setitem(ingest.QUARANTINED, sha, "Karantin (test): sintetik hujjat.")
    held = build_snapshot(engine, promote=False, settings=settings)
    assert _q(
        held.path, "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'uzex_monitoring'"
    ) == [(0,)]
    assert _q(
        held.path, "SELECT count(*) FROM ref.observations WHERE series_id LIKE 'uzex_monitoring:%'"
    ) == [(0,)]
    notes = " ".join(
        json.loads(
            _q(held.path, "SELECT notes FROM meta.datasets WHERE dataset_id = 'uzex_monitoring'")[0][0]
        )
    )
    assert "uzex-synthetic-monitoring.csv: 58 ta yozuv kiritilmadi. Karantin (test)" in notes
    assert (
        _q(held.path, "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'siat_3780'")[0][0] > 0
    )
    assert _q(
        held.path, "SELECT sha256 FROM meta.source_files WHERE name = 'uzex-synthetic-monitoring.csv'"
    ) == [(sha,)]  # still listed
    # the 2024 export and its v1 derivative stay quarantined in code
    assert all("13-qaror" in ingest.QUARANTINED[h] for h in REAL_2024_SHA256)
    # tuman-kuzatuv.csv cites a robots-disallowed narxtahlil.uz /api/ path with no record of a person downloading it
    assert _q(
        held.path, "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'narxtahlil_districts'"
    ) == [(0,)]
    district_notes = " ".join(
        json.loads(
            _q(held.path, "SELECT notes FROM meta.datasets WHERE dataset_id = 'narxtahlil_districts'")[0][0]
        )
    )
    assert (
        "tuman-kuzatuv.csv: 81 ta yozuv kiritilmadi. Karantin:" in district_notes
        and "robots.txt" in district_notes
    )


def test_siat_sugar_is_the_source_line_converted_to_its_catalogue_unit(built: Any) -> None:
    """Pinned against data/reference/siat-3780-2026-11-16.csv line 42 («073,Shakar», 2026-M10 = 12211.0). The dataset
    states 'O‘lchov birligi: 1 kg so‘mda', so 12 211 so‘m/kg is stored exactly as 12 211 000 in sugar's catalogue unit,
    so‘m/t, and labelled so: neither a ×1000 slip nor a wrong label."""
    import csv

    path = get_settings().reference_dir / "siat-3780-2026-11-16.csv"
    with path.open(encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        line = next(r for r in reader if r[0] == "073")
    assert reader.line_num == 42 and line[1] == "Shakar" and line[header.index("2026-M10")] == "12211.0"
    stored = _q(
        built.path,
        "SELECT price, unit, price_unit_label FROM obs.price_observations "
        "WHERE dataset_id = 'siat_3780' AND product_id = 'sugar' AND obs_date = DATE '2026-10-01'",
    )
    assert stored == [(Decimal("12211000"), "t", "so‘m/t")]

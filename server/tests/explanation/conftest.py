"""Snapshots of the price explanation and local market tests (own files: DuckDB keeps one configuration per file)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from xray.modules.market_dna.testing import (
    build_dna_world,
    build_reference_snapshot,
    build_twin_world,
    snapshot_before_2_4_0,
)
from xray.warehouse.access import AnalyticsContextImpl, fixture_context
from xray.warehouse.testing import build_fixture_snapshot

REFERENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"


def _open(path: Path, snapshot_id: str) -> Iterator[AnalyticsContextImpl]:
    context = fixture_context(str(path), snapshot_id=snapshot_id)
    yield context
    context.close()


@pytest.fixture(scope="session")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("explanation_world") / "world.duckdb"
    build_dna_world(path)
    yield from _open(path, "snp_explanation_world")


@pytest.fixture(scope="session")
def world_two_units(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The DNA world with one of R1's rows labelled in another price unit."""
    import duckdb

    path = tmp_path_factory.mktemp("explanation_two_units") / "world.duckdb"
    build_dna_world(path)
    con = duckdb.connect(str(path))
    con.execute(
        "UPDATE obs.price_observations SET price_unit_label = 'so‘m/kg' WHERE observation_id = (SELECT min(observation_id)"
        " FROM obs.price_observations WHERE entity_id = 'R1' AND price_value > 0)"
    )
    con.close()
    yield from _open(path, "snp_explanation_two_units")


@pytest.fixture(scope="session")
def twin(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("explanation_twin") / "twin.duckdb"
    build_twin_world(path)
    yield from _open(path, "snp_explanation_twin")


@pytest.fixture(scope="session")
def fixture(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("explanation_fixture") / "fixture.duckdb"
    build_fixture_snapshot(path)
    yield from _open(path, "snp_explanation_fixture")


@pytest.fixture(scope="session")
def reference(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("explanation_reference") / "reference_snapshot.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    yield from _open(path, "snp_explanation_reference")


@pytest.fixture(scope="session")
def reference_with_sources(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The reference snapshot with obs.observation_evidence (contract 2.4.0) rows for Yashnobod only, Chilonzor's middle
    week removed (a gap), and Yashnobod stored as narx.stat.uz stores it: published in so‘m/kg (the last sugar week
    as the source's text 12916.666666666666), normalized to so‘m/t in the snapshot."""
    import duckdb

    path = tmp_path_factory.mktemp("explanation_sources") / "reference_sources.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    con = duckdb.connect(str(path))
    # rows for Yashnobod only: the other districts state no evidence
    con.execute(
        "INSERT INTO obs.observation_evidence (dataset_id, observation_id, source_column, source_sheet, source_url,"
        " soato) SELECT dataset_id, observation_id, 'Шакар', 'Toshkent',"
        " 'https://example.invalid/' || CAST(obs_date AS VARCHAR), '1726277' FROM obs.price_observations"
        " WHERE dataset_id = 'ref_narxtahlil' AND district = 'Yashnobod'"
    )
    yashnobod = "dataset_id = 'ref_narxtahlil' AND district = 'Yashnobod'"
    con.execute(
        f"UPDATE obs.price_observations SET price = price * 1000, price_unit_label = 'so‘m/t' WHERE {yashnobod}"
    )
    con.execute("UPDATE ref.series SET unit = 'so‘m/kg' WHERE series_id LIKE 'narxtahlil:yashnobod:%'")
    last_sugar = f"{yashnobod} AND product_id = 'sugar' AND obs_date = DATE '2026-11-23'"
    con.execute(f"UPDATE obs.price_observations SET price = 12916666.6667 WHERE {last_sugar}")
    con.execute(
        "UPDATE ref.observations SET raw_value = '12916.666666666666', value = 12916.6667"
        f" WHERE _line = (SELECT _line FROM obs.price_observations WHERE {last_sugar})"
    )
    con.execute(
        "DELETE FROM obs.price_observations WHERE dataset_id = 'ref_narxtahlil' AND district = 'Chilonzor'"
        " AND obs_date = DATE '2026-11-16'"
    )
    con.close()
    yield from _open(path, "snp_explanation_sources")


@pytest.fixture(scope="session")
def narxstat_shaped(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The reference snapshot shaped like narxstat_weekly: beside the district rows (district_average), region rows
    of the same product as average_market with no district (the dataset's primary type is the region level)."""
    import duckdb

    path = tmp_path_factory.mktemp("explanation_narxstat") / "narxstat_shaped.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    con = duckdb.connect(str(path))
    con.execute(
        "INSERT INTO obs.entities SELECT * REPLACE ('narx-toshkent' AS entity_id, 'Toshkent shahri (o‘rtacha)'"
        " AS display_label, 'region_aggregate' AS entity_type, NULL AS district) FROM obs.entities"
        " WHERE dataset_id = 'ref_narxtahlil' AND entity_id = 'narx-yashnobod'"
    )
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (observation_id || ':viloyat' AS observation_id,"
        " 'narx-toshkent' AS entity_id, NULL AS district, 'average_market' AS price_type)"
        " FROM obs.price_observations WHERE dataset_id = 'ref_narxtahlil' AND district = 'Yashnobod'"
    )
    con.close()
    yield from _open(path, "snp_explanation_narxstat")


@pytest.fixture(scope="session")
def reference_before_evidence(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The reference snapshot as built before contract 2.4.0: no obs.observation_evidence table."""
    import duckdb

    path = tmp_path_factory.mktemp("explanation_pre240") / "reference_pre240.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    con = duckdb.connect(str(path))
    snapshot_before_2_4_0(con)
    con.close()
    yield from _open(path, "snp_explanation_pre240")


@pytest.fixture(scope="session")
def reference_duplicates(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The reference snapshot with Yashnobod's last sugar week observed twice (a second row of the same unit) and
    Mirobod's middle sugar week on a source line shared by two ref rows (a wide source line)."""
    import duckdb

    path = tmp_path_factory.mktemp("explanation_duplicates") / "reference_duplicates.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    con = duckdb.connect(str(path))
    last = "dataset_id = 'ref_narxtahlil' AND product_id = 'sugar' AND obs_date = DATE '2026-11-23'"
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (observation_id || ':2' AS observation_id,"
        f" _line + 1000 AS _line) FROM obs.price_observations WHERE {last} AND district = 'Yashnobod'"
    )
    con.execute(
        "INSERT INTO ref.observations SELECT * REPLACE (series_id || ':wide' AS series_id) FROM ref.observations"
        " WHERE _line = (SELECT _line FROM obs.price_observations WHERE dataset_id = 'ref_narxtahlil'"
        " AND product_id = 'sugar' AND obs_date = DATE '2026-11-16' AND district = 'Mirobod')"
    )
    con.close()
    yield from _open(path, "snp_explanation_duplicates")

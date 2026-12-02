"""Snapshots of the price explanation and local market tests (own files: DuckDB keeps one configuration per file)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from xray.modules.market_dna.testing import build_dna_world, build_reference_snapshot, build_twin_world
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

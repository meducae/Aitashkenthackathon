"""Surveillance test fixtures: the shared synthetic fixture snapshot (ground truth in xray.warehouse.testing)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from xray.modules.surveillance import data
from xray.modules.surveillance.rules import RuleSet, default_rules
from xray.warehouse.testing import TRUTH, build_fixture_snapshot


@pytest.fixture(scope="session")
def surveillance_snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("surveillance") / "fixture.duckdb"
    build_fixture_snapshot(path)
    return path


@pytest.fixture(scope="session")
def observed_snapshot(surveillance_snapshot: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Test-only copy of the fixture whose daily dataset is relabelled observed_public, to exercise rules that apply
    only to observed data (the 716 sharp swing). Sugar is a verified Registry B product in the fixture."""
    path = tmp_path_factory.mktemp("surveillance_observed") / "observed.duckdb"
    shutil.copyfile(surveillance_snapshot, path)
    c = duckdb.connect(str(path))
    try:
        c.execute(
            "UPDATE meta.datasets SET provenance = 'observed_public' WHERE dataset_id = ?",
            [TRUTH.daily_dataset],
        )
        c.execute(
            "UPDATE obs.price_observations SET data_class = 'observed_public' WHERE dataset_id = ?",
            [TRUTH.daily_dataset],
        )
    finally:
        c.close()
    return path


@pytest.fixture()
def observed_con(observed_snapshot: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    c = duckdb.connect(str(observed_snapshot), read_only=True)
    try:
        yield c
    finally:
        c.close()


@pytest.fixture()
def observed_meta(observed_con: duckdb.DuckDBPyConnection) -> data.DatasetMeta:
    return data.require_dataset(observed_con, TRUTH.daily_dataset)


@pytest.fixture()
def con(surveillance_snapshot: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    c = duckdb.connect(str(surveillance_snapshot), read_only=True)
    try:
        yield c
    finally:
        c.close()


@pytest.fixture()
def rules() -> RuleSet:
    return default_rules()


@pytest.fixture()
def daily_meta(con: duckdb.DuckDBPyConnection) -> data.DatasetMeta:
    return data.require_dataset(con, TRUTH.daily_dataset)

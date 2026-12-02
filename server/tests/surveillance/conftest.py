"""Surveillance test fixtures: the shared synthetic fixture snapshot (ground truth in xray.warehouse.testing)."""

from __future__ import annotations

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

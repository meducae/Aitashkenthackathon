"""Fixtures of the statistical-services tests: the shared synthetic snapshot and a context over it."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from xray.contracts.results import AnalyticResult
from xray.warehouse.access import AnalyticsContextImpl, fixture_context
from xray.warehouse.testing import TRUTH, FixtureTruth, build_fixture_snapshot

DATASET = TRUTH.dataset_id


@pytest.fixture(scope="session")
def truth() -> FixtureTruth:
    return TRUTH


@pytest.fixture(scope="session")
def stats_snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("stats_snapshot") / "fixture.duckdb"
    build_fixture_snapshot(path)
    return path


@pytest.fixture(scope="session")
def ctx(stats_snapshot: Path) -> Iterator[AnalyticsContextImpl]:
    context = fixture_context(str(stats_snapshot))
    yield context
    context.close()


def _assert_wire_clean(result: AnalyticResult) -> dict:
    """The result serializes to strict JSON (no NaN or infinity) and every row matches its columns."""
    body = result.model_dump(mode="json")
    json.dumps(body, allow_nan=False)
    for t in result.tables:
        assert t.row_count >= len(t.rows)
        for row in t.rows:
            assert len(row) == len(t.columns)
    return body


@pytest.fixture(scope="session")
def wire_clean() -> Callable[[AnalyticResult], dict]:
    return _assert_wire_clean


@pytest.fixture()
def mutated(stats_snapshot: Path, tmp_path: Path) -> Iterator[Callable[[str], AnalyticsContextImpl]]:
    """A copy of the fixture snapshot changed by SQL (several statements separated by ';'), opened read-only."""
    import shutil

    import duckdb

    opened: list[AnalyticsContextImpl] = []

    def make(sql: str) -> AnalyticsContextImpl:
        path = tmp_path / f"mutated_{len(opened)}.duckdb"
        shutil.copy(stats_snapshot, path)
        con = duckdb.connect(str(path))
        con.execute(sql)
        con.close()
        context = fixture_context(str(path))
        opened.append(context)
        return context

    yield make
    for context in opened:
        context.close()

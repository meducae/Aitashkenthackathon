"""Snapshots of the international benchmark tests (own files: DuckDB keeps one configuration per file)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from xray.modules.intl.testing import SNAPSHOT_ID, build_world
from xray.warehouse.access import AnalyticsContextImpl, fixture_context


def _open(path: Path) -> Iterator[AnalyticsContextImpl]:
    context = fixture_context(str(path), snapshot_id=SNAPSHOT_ID)
    yield context
    context.close()


@pytest.fixture(scope="session")
def intl_world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("intl_world") / "world.duckdb"
    build_world(path)
    yield from _open(path)


@pytest.fixture(scope="session")
def intl_world_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("intl_world_api") / "world.duckdb"
    build_world(path)
    return path


@pytest.fixture(scope="session")
def no_intl_layer(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """A snapshot built before the intl layer existed."""
    path = tmp_path_factory.mktemp("intl_none") / "world.duckdb"
    build_world(path, intl_layer=False)
    yield from _open(path)


@pytest.fixture(scope="session")
def demo_only(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """No verified foreign file in the build: every comparison comes from the demo dataset."""
    path = tmp_path_factory.mktemp("intl_demo_only") / "world.duckdb"
    build_world(path, kz=False)
    yield from _open(path)


@pytest.fixture(scope="session")
def near_name(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The sugar match names an item one character away from the published one ("Сахар песок")."""
    path = tmp_path_factory.mktemp("intl_near_name") / "world.duckdb"
    build_world(path, match_overrides={"sugar": {"foreign_item": "Сахар песок"}})
    yield from _open(path)


@pytest.fixture(scope="session")
def far_sugar(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """October sugar in Tashkent at 30 000 so‘m/kg against Astana's 10 606.24: a deviation the review should see."""
    path = tmp_path_factory.mktemp("intl_far_sugar") / "world.duckdb"
    build_world(path, domestic={"sugar": {date(2026, 10, 1): Decimal("30000000")}})
    yield from _open(path)

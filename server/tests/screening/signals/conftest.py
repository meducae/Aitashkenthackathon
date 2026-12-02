"""Fixtures for the signals tests: the shared synthetic fixture snapshot (ground truth in xray.warehouse.testing)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from xray.warehouse.access import AnalyticsContextImpl, fixture_context
from xray.warehouse.testing import build_fixture_snapshot


@pytest.fixture(scope="session")
def signals_snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("signals") / "fixture.duckdb"
    build_fixture_snapshot(path)
    return path


@pytest.fixture()
def sync_ctx(signals_snapshot: Path) -> Iterator[AnalyticsContextImpl]:
    """Offline context: verified ownership is injected (none), so no PostgreSQL is needed."""
    ctx = fixture_context(str(signals_snapshot))
    ctx.extras["ownership_links"] = []
    try:
        yield ctx
    finally:
        ctx.close()

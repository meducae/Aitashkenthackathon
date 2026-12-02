"""Snapshots of the Market DNA tests: the shared daily fixture, the DNA world with known parameters and the real
public reference files of data/reference loaded into the observation layer."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from xray.contracts.dna import DnaEstimateRequest
from xray.modules.market_dna.estimate import ProfileDraft
from xray.modules.market_dna.service import estimate_profiles
from xray.modules.market_dna.testing import (
    add_posted_copy,
    build_dna_world,
    build_reference_snapshot,
    build_twin_world,
)
from xray.warehouse.access import AnalyticsContextImpl, fixture_context
from xray.warehouse.testing import build_fixture_snapshot

REFERENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"


def _open(path: Path, snapshot_id: str) -> Iterator[AnalyticsContextImpl]:
    context = fixture_context(str(path), snapshot_id=snapshot_id)
    yield context
    context.close()


@pytest.fixture(scope="session")
def fixture_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_fixture") / "fixture.duckdb"
    build_fixture_snapshot(path)
    yield from _open(path, "snp_dna_fixture")


@pytest.fixture(scope="session")
def posted_daily_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The shared daily fixture plus its range_min rows copied as initial_offered: a daily posted series."""
    path = tmp_path_factory.mktemp("dna_posted") / "posted.duckdb"
    build_fixture_snapshot(path)
    add_posted_copy(path, "fixture_uzex_daily", "range_min", "initial_offered")
    yield from _open(path, "snp_dna_posted")


@pytest.fixture(scope="session")
def world_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_world") / "world.duckdb"
    build_dna_world(path)
    yield from _open(path, "snp_dna_world")


@pytest.fixture(scope="session")
def twin_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_twin") / "twin.duckdb"
    build_twin_world(path)
    yield from _open(path, "snp_dna_twin")


@pytest.fixture(scope="session")
def reference_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_reference") / "reference_snapshot.duckdb"  # not "ref": a schema name
    build_reference_snapshot(path, REFERENCE_DIR)
    yield from _open(path, "snp_dna_reference")


Profiles = dict[tuple[str, str], ProfileDraft]


def _estimate(ctx: AnalyticsContextImpl, dataset_id: str, **kw: object) -> Profiles:
    drafts, _ = estimate_profiles(ctx, DnaEstimateRequest(dataset_id=dataset_id, **kw))  # type: ignore[arg-type]
    return {(d.entity.entity_id, d.price_type): d for d in drafts}


@pytest.fixture(scope="session")
def world_profiles(world_ctx: AnalyticsContextImpl) -> Profiles:
    return _estimate(world_ctx, "dna_world")


@pytest.fixture(scope="session")
def daily_profiles(fixture_ctx: AnalyticsContextImpl) -> Profiles:
    return _estimate(fixture_ctx, "fixture_uzex_daily")


@pytest.fixture(scope="session")
def posted_daily_profiles(posted_daily_ctx: AnalyticsContextImpl) -> Profiles:
    return _estimate(posted_daily_ctx, "fixture_uzex_daily")


@pytest.fixture(scope="session")
def estimate() -> Callable[..., Profiles]:
    return _estimate

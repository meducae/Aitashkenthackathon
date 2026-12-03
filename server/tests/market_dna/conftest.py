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


def _build_history(path: Path, *, evidence: bool) -> None:
    """The daily fixture with its range_min rows copied as initial_offered (a posted series), and on that copy:
    E1, E3 and E4 also rise 8 % on E2's rise day (1 April 2025); E1 on promo 3-5 March (no before and after, unknown
    on 10 March); a documented supplier event on E1's first rise (2.4.0 event columns); the snapshot built two days
    after the last observation (not stale); E5, a store with no rows. Without `evidence`, the snapshot predates
    contract 2.4.0: no obs.observation_evidence table."""
    import duckdb

    build_fixture_snapshot(path)
    add_posted_copy(path, "fixture_uzex_daily", "range_min", "initial_offered")
    con = duckdb.connect(str(path))
    posted = "dataset_id = 'fixture_uzex_daily' AND price_type = 'initial_offered'"
    con.execute(
        "UPDATE obs.price_observations SET price = price * 1.08, price_value = price_value * 1.08"
        f" WHERE {posted} AND entity_id IN ('E1', 'E3', 'E4') AND obs_date >= DATE '2025-04-01'"
    )
    con.execute(f"UPDATE obs.price_observations SET promo = 'no' WHERE {posted} AND entity_id = 'E1'")
    con.execute(
        f"UPDATE obs.price_observations SET promo = '-5%' WHERE {posted} AND entity_id = 'E1'"
        " AND obs_date BETWEEN DATE '2025-03-03' AND DATE '2025-03-05'"
    )
    con.execute(
        f"UPDATE obs.price_observations SET promo = 'unknown' WHERE {posted} AND entity_id = 'E1'"
        " AND obs_date = DATE '2025-03-10'"
    )
    if evidence:  # one evidence row: every other observation states no event
        con.execute(
            "INSERT INTO obs.observation_evidence (dataset_id, observation_id, event_type, event_note, event_source)"
            " SELECT dataset_id, observation_id, 'supplier_price', 'Yetkazib beruvchi narxi 1 % oshdi',"
            f" 'Faktura 12 (sinov)' FROM obs.price_observations WHERE {posted} AND entity_id = 'E1'"
            " AND obs_date = DATE '2025-02-17'"
        )
    else:
        snapshot_before_2_4_0(con)
    con.execute("UPDATE meta.snapshot SET built_at = TIMESTAMPTZ '2025-06-25 10:00:00+05'")
    con.execute(  # a store with no rows of this product
        "INSERT INTO obs.entities SELECT * REPLACE ('E5' AS entity_id, 'E5' AS display_label, 'E5' AS owner_id)"
        " FROM obs.entities WHERE dataset_id = 'fixture_uzex_daily' AND entity_id = 'E1'"
    )
    con.close()


@pytest.fixture(scope="session")
def history_ctx(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_history") / "history.duckdb"
    _build_history(path, evidence=True)
    yield from _open(path, "snp_dna_history")


@pytest.fixture(scope="session")
def history_truncated(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The history fixture without anything observed from 2 April 2025: what a snapshot held when, with no stated
    lag, daily rows were known up to 1 April (price rows of every unit and the dataset's own factor rows)."""
    import duckdb

    path = tmp_path_factory.mktemp("dna_history_truncated") / "history.duckdb"
    _build_history(path, evidence=True)
    con = duckdb.connect(str(path))
    con.execute("DELETE FROM obs.price_observations WHERE obs_date >= DATE '2025-04-02'")
    con.execute("DELETE FROM obs.factor_observations WHERE obs_date >= DATE '2025-04-02'")
    con.close()
    yield from _open(path, "snp_dna_history_truncated")


@pytest.fixture(scope="session")
def history_gap(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The history fixture with E1's posted row of 12 March 2025 removed: one unobserved trading day."""
    import duckdb

    path = tmp_path_factory.mktemp("dna_history_gap") / "history.duckdb"
    _build_history(path, evidence=True)
    con = duckdb.connect(str(path))
    con.execute(
        "DELETE FROM obs.price_observations WHERE dataset_id = 'fixture_uzex_daily' AND price_type = 'initial_offered'"
        " AND entity_id = 'E1' AND obs_date = DATE '2025-03-12'"
    )
    con.close()
    yield from _open(path, "snp_dna_history_gap")


@pytest.fixture(scope="session")
def history_published(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    """The history fixture with a stated same-day release (meta.dataset_publication, lag 0) and its price file
    received on 24 June 2025 (meta.source_file_receipts)."""
    import duckdb

    path = tmp_path_factory.mktemp("dna_history_published") / "history.duckdb"
    _build_history(path, evidence=True)
    con = duckdb.connect(str(path))
    con.execute(
        "INSERT INTO meta.dataset_publication VALUES ('fixture_uzex_daily', 0, 'stated', 'sinov jadvali')"
    )
    con.execute(
        "INSERT INTO meta.source_file_receipts VALUES ('fixture_daily', TIMESTAMPTZ '2025-06-24 09:00:00+05', 'sinov')"
    )
    con.close()
    yield from _open(path, "snp_dna_history_published")


@pytest.fixture(scope="session")
def history_before_evidence(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path = tmp_path_factory.mktemp("dna_history_pre240") / "history.duckdb"
    _build_history(path, evidence=False)
    yield from _open(path, "snp_dna_history_pre240")

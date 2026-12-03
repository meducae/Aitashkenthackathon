"""Scenario worlds for the hypothesis engine (own files: DuckDB keeps one configuration per file)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import pytest

from xray.contracts.hypotheses import EventOriginRef, HypothesisEvaluation
from xray.modules.hypotheses import asof, context, engine, events
from xray.modules.hypotheses.evaluators.base import RecordIn
from xray.modules.hypotheses.registry import load_registry
from xray.modules.hypotheses.testing import EventSpec, build_hypothesis_world
from xray.modules.market_dna.testing import build_reference_snapshot

REFERENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


@dataclass
class Evaluated:
    event: events.NormalizedEvent
    result: engine.EngineResult

    def get(self, hypothesis_id: str) -> HypothesisEvaluation:
        return next(e for e in self.result.evaluations if e.hypothesis_id == hypothesis_id)


def evaluate_spec(
    path: Path,
    spec: EventSpec,
    *,
    dataset_id: str = "hyp_world",
    records: tuple[RecordIn, ...] = (),
    as_of: date | None = None,
    mode: str = "synthetic_evaluation",
    run_id: str = "run-1",
    hypothesis_ids: tuple[str, ...] = (),
    ownership_links: list[tuple[str, str, str]] | None = None,
    alter_view: Callable[[asof.AsOfView], None] | None = None,
) -> Evaluated:
    con = duckdb.connect(str(path), read_only=True)
    row = con.execute(
        "SELECT DISTINCT product_id FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
        [dataset_id, spec.product_key],
    ).fetchone()
    con.close()
    assert row is not None
    view_as_of = as_of or spec.end + timedelta(days=8)
    view = asof.build_view(
        str(path),
        "snp-test",
        view_as_of,
        str(row[0]),
        observation_end=spec.end,
        ownership_links=ownership_links,
    )
    try:
        if alter_view is not None:
            alter_view(view)
        src = events.ResolvedSource(
            origin=EventOriginRef(origin="analyst_interval"),
            event_type="analyst_interval",
            dataset_id=dataset_id,
            product_key=spec.product_key,
            price_type=spec.price_type,
            entity_ids=list(spec.entity_ids),
            observation_start=spec.start,
            observation_end=spec.end,
            mode=mode,
        )
        normalized = events.normalize(view.context, src, event_id="event-1", case_id="case-1")
        ctx = context.build_context(
            view, normalized.event, normalized.observation_ids, list(records), "run-key"
        )
        result = engine.evaluate(
            ctx,
            load_registry(),
            hypothesis_ids=list(hypothesis_ids),
            run_id=run_id,
            case_id="case-1",
            now=NOW,
        )
    finally:
        view.close()
    return Evaluated(normalized, result)


def _world(factory: pytest.TempPathFactory, name: str, **kwargs: object) -> Path:
    path = factory.mktemp(f"hyp_{name}") / "world.duckdb"
    build_hypothesis_world(path, **kwargs)  # type: ignore[arg-type]
    return path


@pytest.fixture(scope="session")
def world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _world(tmp_path_factory, "independent")


@pytest.fixture(scope="session")
def lagged_world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _world(tmp_path_factory, "lagged", fx="lagged")


@pytest.fixture(scope="session")
def co_move_world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _world(tmp_path_factory, "co_move", fx="co_move")


@pytest.fixture(scope="session")
def noisy_world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _world(tmp_path_factory, "noisy", noise=0.04)


@pytest.fixture(scope="session")
def future_world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _world(tmp_path_factory, "future", future_weeks=10)


@pytest.fixture(scope="session")
def reference(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("hyp_reference") / "reference.duckdb"
    build_reference_snapshot(path, REFERENCE_DIR)
    return path


@pytest.fixture(scope="session")
def evaluate() -> Callable[..., Evaluated]:
    return evaluate_spec

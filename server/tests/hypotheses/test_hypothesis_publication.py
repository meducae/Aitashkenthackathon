"""Availability through xray.warehouse.asof (data 2.4.0): the view applies meta.dataset_publication's lag kind, and
a lower bound or an unknown lag is retrospective (scenario 13, one definition for every loader)."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pytest

from xray.modules.hypotheses import asof
from xray.modules.hypotheses.testing import EVENTS


@pytest.fixture(scope="module")
def own_world(world: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A writable copy of the session's world (publication rows change per test)."""
    path = tmp_path_factory.mktemp("publication") / "world.duckdb"
    shutil.copyfile(world, path)
    return path


def _set_publication(path: Path, lag_days: int | None, lag_kind: str | None) -> None:
    con = duckdb.connect(str(path))
    try:
        con.execute("DELETE FROM meta.dataset_publication")
        if lag_kind is not None:
            con.execute(
                "INSERT INTO meta.dataset_publication VALUES ('hyp_world', ?, ?, 'test')",
                [lag_days, lag_kind],
            )
    finally:
        con.close()


def _probe(path: Path) -> tuple[str, date]:
    """The event's product and its last observation date on or before the event end."""
    spec = EVENTS["common_shock"]
    con = duckdb.connect(str(path), read_only=True)
    try:
        row = con.execute(
            "SELECT any_value(product_id), max(obs_date) FROM obs.price_observations"
            " WHERE dataset_id = 'hyp_world' AND product_key = ? AND obs_date <= ?",
            [spec.product_key, spec.end],
        ).fetchone()
    finally:
        con.close()
    assert row is not None and row[1] is not None
    return str(row[0]), row[1]


def _view(path: Path) -> tuple[int, str | None]:
    product_id, last = _probe(path)
    view = asof.build_view(str(path), "snp-test", last, product_id)
    try:
        row = view.con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'hyp_world' AND obs_date = ?",
            [last],
        ).fetchone()
        assert row is not None
        return int(row[0]), view.publication("hyp_world").retrospective_reason
    finally:
        view.close()


def test_a_stated_lag_makes_same_day_rows_available(own_world: Path) -> None:
    _set_publication(own_world, 0, "stated")
    count, reason = _view(own_world)
    assert count > 0
    assert reason is None


def test_an_unknown_lag_waits_for_the_period_end(own_world: Path) -> None:
    _set_publication(own_world, None, None)  # no row reads as unknown, never as 0
    count, reason = _view(own_world)
    assert count == 0
    assert reason == asof.PERIOD_END_REASON_UZ


def test_a_lower_bound_is_retrospective(own_world: Path) -> None:
    _set_publication(own_world, 0, "lower_bound")
    count, reason = _view(own_world)
    assert count == 0  # the period end still decides: max(bound, period end)
    assert reason == asof.LOWER_BOUND_REASON_UZ


def test_an_evaluation_names_the_availability_it_relied_on(own_world: Path, evaluate: Any) -> None:
    """Retrospective reasons come from what the evaluation read: none under a stated lag, the period-end fallback
    under an unknown one."""
    spec = EVENTS["common_shock"]
    _set_publication(own_world, 0, "stated")
    stated = evaluate(own_world, spec, hypothesis_ids=("H07",)).get("H07")
    _set_publication(own_world, None, None)
    unknown = evaluate(own_world, spec, hypothesis_ids=("H07",)).get("H07")
    assert not any(r.startswith("hyp_world:") for r in stated.retrospective_reasons_uz)
    assert f"hyp_world: {asof.PERIOD_END_REASON_UZ}" in unknown.retrospective_reasons_uz
    assert unknown.retrospective

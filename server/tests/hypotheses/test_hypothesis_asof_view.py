"""The as-of view after the contract re-check (xray-review N1-N5, N8): the view holds only the tables it fills and
every reused method runs on it; drivers end with the event; the data context's as-of is the run's; ownership links are
frozen per run; a record entered after as_of is retrospective; dependence within one hypothesis."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pytest

from xray.contracts.hypotheses import LocationRecord
from xray.core.schemas import Provenance
from xray.modules.hypotheses import asof, engine
from xray.modules.hypotheses.context import linked_units
from xray.modules.hypotheses.evaluators.base import Draft, Link, Outcome, RecordIn, estimate_class, evaluated
from xray.modules.hypotheses.testing import EVENTS, location_rows
from xray.modules.screening.signals.ownership import fetch_links
from xray.modules.screening.stats.obs_series import EntityInfo, output_context, require_dataset

Evaluate = Callable[..., Any]
ALL_EVENTS = sorted(EVENTS)


def _product(path: Path, product_key: str) -> str:
    con = duckdb.connect(str(path), read_only=True)
    try:
        row = con.execute(
            "SELECT DISTINCT product_id FROM obs.price_observations WHERE product_key = ?", [product_key]
        ).fetchone()
    finally:
        con.close()
    assert row is not None
    return str(row[0])


def _tables(con: duckdb.DuckDBPyConnection) -> set[str]:
    rows = con.execute(
        "SELECT table_schema || '.' || table_name FROM information_schema.tables"
        " WHERE table_catalog = 'memory' AND table_type = 'BASE TABLE'"
    ).fetchall()
    return {str(r[0]) for r in rows}


def test_view_holds_only_the_tables_it_fills(world: Path) -> None:
    spec = EVENTS["common_shock"]
    view = asof.build_view(
        str(world), "snp-test", spec.end + timedelta(days=8), _product(world, spec.product_key)
    )
    try:
        assert _tables(view.con) <= asof.COPIED
        for missing in ("ana.seller_week", "norm.deals", "ref.series", "reg.reference_rates"):
            with pytest.raises(
                duckdb.CatalogException
            ):  # a reader of an unfilled table fails, never falls back
                view.con.execute(f"SELECT count(*) FROM {missing}")
    finally:
        view.close()


@pytest.mark.parametrize("name", ALL_EVENTS)
def test_every_reused_method_runs_on_the_view_alone(world: Path, evaluate: Evaluate, name: str) -> None:
    run = evaluate(world, EVENTS[name])
    failed = [e.hypothesis_id for e in run.result.evaluations if e.evaluation_status == "FAILED"]
    assert failed == []


def test_a_missing_table_fails_loudly(world: Path, evaluate: Evaluate) -> None:
    def drop_supply(view: Any) -> None:
        view.con.execute("DROP TABLE obs.supply_observations")

    run = evaluate(world, EVENTS["auction"], alter_view=drop_supply, hypothesis_ids=("H04",))
    assert run.get("H04").evaluation_status == "FAILED"


def test_drivers_end_with_the_event(future_world: Path) -> None:
    spec = EVENTS["common_shock"]
    late = spec.end + timedelta(days=90)
    view = asof.build_view(
        str(future_world),
        "snp-test",
        late,
        _product(future_world, spec.product_key),
        observation_end=spec.end,
    )
    try:
        for table, column in (
            ("obs.price_observations", "obs_date"),
            ("obs.factor_observations", "obs_date"),
            ("obs.supply_observations", "obs_date"),
            ("obs.trading_calendar", "cal_date"),
        ):
            row = view.con.execute(f"SELECT max({column}) FROM {table}").fetchone()
            assert row is not None
            assert row[0] is None or row[0] <= spec.end, table
        row = view.con.execute("SELECT max(obs_date) FROM obs.factor_observations").fetchone()
        assert row is not None and row[0] is not None  # the drivers are there, only cut
    finally:
        view.close()


def test_data_context_as_of_is_the_runs(world: Path) -> None:
    spec = EVENTS["common_shock"]
    as_of = spec.end + timedelta(days=8)
    view = asof.build_view(str(world), "snp-test", as_of, _product(world, spec.product_key))
    try:
        info = require_dataset(view.con, "hyp_world")
        data_context = output_context(view.con, info, "snp-test", [])
        assert data_context.as_of == datetime.combine(as_of, time.min, UTC)
    finally:
        view.close()


def test_ownership_links_are_frozen_in_the_view(world: Path) -> None:
    spec = EVENTS["common_shock"]
    links = [("300000002", "300000001", "subsidiary")]
    view = asof.build_view(
        str(world), "snp-test", spec.end, _product(world, spec.product_key), ownership_links=links
    )
    try:  # the screening's loader takes the frozen links and never queries ref.ownership_links
        assert fetch_links(view.context, date(2020, 1, 1), date(2030, 1, 1)) == (links, None)
    finally:
        view.close()


def test_frozen_links_merge_only_real_identity_entities() -> None:
    def info(entity_id: str, owner: str | None, real: bool) -> EntityInfo:
        return EntityInfo("d", entity_id, "store", entity_id, owner, False, None, None, real)

    known = {
        "a": info("a", "300000001", True),
        "b": info("b", "300000002", True),
        "c": info("c", "300000003", True),
        "s": info("s", "300000001", False),  # a coded seller never matches a real link
    }
    units = linked_units(known, [("300000002", "300000001", "subsidiary")])
    assert units["a"] == units["b"]
    assert "c" not in units and "s" not in units


def test_a_record_entered_after_as_of_is_retrospective(world: Path, evaluate: Evaluate) -> None:
    spec = EVENTS["local"]
    as_of = spec.end + timedelta(days=8)
    rows = tuple(LocationRecord(**r) for r in location_rows())

    def record(entered_on: date) -> RecordIn:
        return RecordIn(
            "rec-loc",
            Provenance.synthetic_evaluation,
            ("H09",),
            rows,
            True,
            "Joylashuvlar",
            entered_on=entered_on,
        )

    first = evaluate(world, spec, as_of=as_of, records=(record(as_of),), hypothesis_ids=("H09",)).get("H09")
    second = evaluate(
        world, spec, as_of=as_of, records=(record(as_of + timedelta(1)),), hypothesis_ids=("H09",)
    )
    assert not any(r.startswith("rec-loc:") for r in first.retrospective_reasons_uz)
    h09 = second.get("H09")
    assert h09.evaluation_status == first.evaluation_status == "EVALUATED"
    assert h09.retrospective
    assert any(r.startswith("rec-loc:") for r in h09.retrospective_reasons_uz)
    assert second.result.retrospective_reasons_uz == h09.retrospective_reasons_uz
    assert h09.result_sha256 != first.result_sha256


def test_links_of_one_hypothesis_through_a_common_source_are_dependent(
    world: Path, evaluate: Evaluate, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stub(ctx: Any, version: Any) -> Outcome:
        cls = estimate_class(ctx.data_class)
        drafts = [
            Draft("model", "analytic_result", cls, "Model", {"n": 1}),
            Draft("a", "analytic_result", cls, "A", {"x": 1.0}, derived_from=["model"]),
            Draft("b", "analytic_result", cls, "B", {"y": 2.0}, derived_from=["model"]),
            Draft("c", "analytic_result", cls, "C", {"z": 3.0}),
        ]
        links = [Link("a", "SUPPORTS"), Link("b", "CONSISTENT_WITH"), Link("c", "SUPPORTS")]
        return evaluated("SUPPORTING_EVIDENCE", "stub", [], drafts=drafts, links=links)

    monkeypatch.setitem(engine.EVALUATORS, "H08", stub)
    h08 = evaluate(world, EVENTS["branches"], hypothesis_ids=("H08",)).get("H08")
    by_title = {link.evidence_id: link for link in (*h08.supporting_evidence, *h08.consistent_evidence)}
    assert len(by_title) == 3
    dependent = [link for link in by_title.values() if not link.independent]
    assert len(dependent) == 2  # a and b come from one model run: one source, not two confirmations
    assert all(link.dependent_via == dependent[0].dependent_via != [] for link in dependent)
    assert all(link.shared_with == [] for link in dependent)  # dependence inside one hypothesis
    independent = [link for link in by_title.values() if link.independent]
    assert len(independent) == 1 and independent[0].dependent_via == []


def test_a_failed_view_build_closes_its_in_memory_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing file fails at ATTACH, an empty one in the copy; both close the in-memory database."""
    real_connect = duckdb.connect
    empty = tmp_path / "empty.duckdb"
    real_connect(str(empty)).close()
    opened: list[Any] = []

    class Spy:
        def __init__(self) -> None:
            self.con = real_connect()
            self.closed = False
            opened.append(self)

        def close(self) -> None:
            self.closed = True
            self.con.close()

        def __getattr__(self, name: str) -> Any:
            return getattr(self.con, name)

    monkeypatch.setattr(asof.duckdb, "connect", lambda *_, **__: Spy())
    for path in (tmp_path / "missing.duckdb", empty):
        with pytest.raises(duckdb.Error):
            asof.build_view(str(path), "snp", date(2025, 1, 1), "p")
    assert len(opened) == 2 and all(spy.closed for spy in opened)

"""Read-only analyst tools over existing services (directive 09 §14), on the run's pinned snapshot:

* local markets: the district services of explanation.local_markets, offered only when the snapshot has district
  observations and the caller has market.read;
* the conditional price scenario of simulation.price_scenario, offered only with per-seller observed prices; it runs
  in a read-only transaction, so it can store nothing;
* the price explanation: the engine called directly (never service.create), so a question stores no explanation run;
  every number in its result is the engine's own;
* a unit's price decision history (market_dna.history), every number the service's own;
* a unit's stored Market DNA profiles (market_dna.service), one result per profile, saying when a profile was
  estimated on another snapshot.
Each tool returns the service's own result, so the analyst shows exactly what the service's screen shows."""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import duckdb
import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, func, select

from xray.contracts.dna import (
    DecisionHistoryQuery,
    DistrictObservationsQuery,
    DnaEstimateRequest,
    ExplanationRequest,
    MarketsQuery,
)
from xray.contracts.results import AnalyticResult
from xray.contracts.tools import ToolContext, ToolSpec
from xray.core.errors import NotFound
from xray.core.schemas import Page, Provenance
from xray.modules.analyst.dna_result import KIND as HISTORY_KIND
from xray.modules.analyst.dna_result import PARALLEL_NOTE_UZ, PROFILE_KIND
from xray.modules.analyst.explanation_result import KIND as EXPLANATION_KIND
from xray.modules.analyst.tools import (
    NOT_IN_FINAL,
    SNAPSHOT_PURE_TOOLS,
    ToolEnv,
    ToolUnavailable,
    all_tools,
    build_registry,
)
from xray.modules.explanation.engine import explain, pct
from xray.modules.explanation.local_markets import (
    KIND_COMPETITORS,
    KIND_LIST,
    KIND_OBSERVATIONS,
    district_observations,
    geographic_markets,
    market_id,
)
from xray.modules.market_dna.history import decision_history
from xray.modules.market_dna.testing import NARX, build_dna_world, build_reference_snapshot
from xray.modules.market_dna.testing import TRUTH as WORLD
from xray.modules.simulation.price_scenario import KIND as SCENARIO_KIND
from xray.modules.simulation.price_scenario import PriceScenarioRequest, price_scenario
from xray.warehouse.testing import build_fixture_snapshot

REFERENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"
LOCAL = ("list_geographic_markets", "compare_district_prices", "get_district_price_observations")
MIROBOD = market_id("toshkent_shahri", "Mirobod")


@pytest.fixture(scope="module")
def snapshots(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("analyst_local_markets")
    paths = {
        "world": base / "world.duckdb",
        "reference": base / "reference.duckdb",
        "plain": base / "plain.duckdb",
        "no_base": base / "no_base.duckdb",
    }
    build_dna_world(paths["world"])
    build_reference_snapshot(paths["reference"], REFERENCE_DIR)
    build_fixture_snapshot(paths["plain"])  # no district observations; per-seller exchange bounds
    build_fixture_snapshot(paths["no_base"])
    con = duckdb.connect(str(paths["no_base"]))
    con.execute(
        "DELETE FROM obs.price_observations WHERE price_type IN ('range_min', 'range_max', 'retail_shelf')"
    )
    con.close()
    return paths


@pytest.fixture()
def tool_context(engine, snapshots: dict[str, Path]) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    envs: list[ToolEnv] = []

    def make(name: str, permissions: tuple[str, ...] = ("market.read",)) -> ToolContext:
        env = ToolEnv(f"snp_analyst_lm_{name}", str(snapshots[name]), engine)
        envs.append(env)
        return ToolContext(
            user_id=str(uuid4()),
            permissions=frozenset(permissions),
            snapshot_id=env.snapshot_id,
            session_state={},
            extras={"env": env},
        )

    yield make
    for env in envs:
        env.close()


def spec(name: str) -> ToolSpec[Any]:
    return next(s for s, _ in all_tools() if s.name == name)


@contextmanager
def postgres_connections() -> Iterator[list[str]]:
    """Every Postgres connection opened meanwhile (Engine.begin opens through Engine.connect)."""
    opened: list[str] = []
    connect = Engine.connect

    def spy(self: Engine) -> Any:
        opened.append(str(self.url.database))
        return connect(self)

    Engine.connect = spy  # type: ignore[method-assign]
    try:
        yield opened
    finally:
        Engine.connect = connect  # type: ignore[method-assign]


def run(ctx: ToolContext, name: str, **args: Any) -> AnalyticResult:
    """Run a tool; a tool cached per snapshot (SNAPSHOT_PURE_TOOLS) must not open a Postgres connection."""
    tool = spec(name)
    model = tool.input_model.model_validate(args)
    if name not in SNAPSHOT_PURE_TOOLS:
        return tool.run(ctx, model)
    with postgres_connections() as opened:
        out = tool.run(ctx, model)
    assert not opened, f"{name} is cached per snapshot but read Postgres"
    return out


def run_all(ctx: ToolContext, name: str, **args: Any) -> list[AnalyticResult]:
    """A tool that may return one result per data class or profile."""
    out: Any = run(ctx, name, **args)
    return out if isinstance(out, list) else [out]


def rows(result: AnalyticResult, table: str) -> list[dict[str, Any]]:
    found = next(t for t in result.tables if t.name == table)
    names = [c.name for c in found.columns]
    return [dict(zip(names, r, strict=True)) for r in found.rows]


def test_a_class_without_datasets_answers_with_the_classes_there_are(tool_context: Any) -> None:
    # the public demo's catalogue call failed as a tool error when the model asked for a class the snapshot lacked
    out = run_all(tool_context("world"), "list_available_datasets", data_class="observed_authorized")
    assert out and all(r.context.provenance.value != "observed_authorized" for r in out)
    for result in out:
        assert any("sinfidagi to‘plam joriy snapshotda yo‘q" in note for note in result.quality.limitations)
    plain = run_all(tool_context("world"), "list_available_datasets")
    assert all(not r.quality.limitations for r in plain)  # an unfiltered catalogue carries no such note


def test_offered_only_with_district_observations_and_market_read(tool_context: Any) -> None:
    offered = {s.name for s in build_registry(tool_context("world"))}
    assert set(LOCAL) <= offered
    assert not set(LOCAL) & {s.name for s in build_registry(tool_context("plain"))}
    assert not set(LOCAL) & {s.name for s in build_registry(tool_context("world", ("analyst.use",)))}
    for name in LOCAL:
        assert spec(name).permission == "market.read"


def test_the_markets_tool_returns_the_service_result(tool_context: Any) -> None:
    ctx = tool_context("world")
    result = run(ctx, "list_geographic_markets", dataset_id=WORLD.dataset_id)
    expected = geographic_markets(ctx.extras["env"].analytics(ctx), MarketsQuery(dataset_id=WORLD.dataset_id))
    assert result.kind == KIND_LIST
    assert result.context.provenance == Provenance.synthetic_evaluation
    assert rows(result, "markets") == rows(expected, "markets")
    assert {r["district"] for r in rows(result, "markets")} == {"Mirobod", "Chilonzor", "Yashnobod"}
    assert result.quality.limitations == expected.quality.limitations


def test_district_comparison_takes_a_market_id_from_the_listing(tool_context: Any) -> None:
    ctx = tool_context("reference")
    listed = {r["market_id"] for r in rows(run(ctx, "list_geographic_markets"), "markets")}
    assert MIROBOD in listed
    rice = (
        ctx.extras["env"]
        .duck()
        .execute(
            "SELECT product_key FROM obs.price_observations WHERE dataset_id = ? AND product_id = 'rice' LIMIT 1",
            [NARX],
        )
        .fetchone()
    )
    assert rice is not None
    result = run(ctx, "compare_district_prices", market_id=MIROBOD, product_key=rice[0])
    assert result.kind == KIND_COMPETITORS
    assert (
        result.context.provenance == Provenance.aggregated_observations
    )  # district averages, never a seller
    assert all(p["districts_observed"] == 3 for p in rows(result, "periods"))
    with pytest.raises(NotFound):  # reported to the model as a failed call with the service's own message
        run(ctx, "compare_district_prices", market_id="toshkent_shahri.yoq-tuman", product_key=rice[0])


def test_district_observations_match_the_service_on_real_reference_data(tool_context: Any) -> None:
    ctx = tool_context("reference")
    sugar = (
        ctx.extras["env"]
        .duck()
        .execute(
            "SELECT DISTINCT product_key FROM obs.price_observations WHERE product_id = 'sugar' AND dataset_id = ?",
            [NARX],
        )
        .fetchone()
    )
    assert sugar is not None
    result = run(ctx, "get_district_price_observations", product_key=sugar[0])
    expected = district_observations(
        ctx.extras["env"].analytics(ctx), DistrictObservationsQuery(product_key=sugar[0])
    )
    assert result.kind == KIND_OBSERVATIONS
    assert rows(result, "observations") == rows(expected, "observations") != []


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("compare_district_prices", {"market_id": "x" * 161}),
        ("compare_district_prices", {"market_id": MIROBOD, "district": "Mirobod"}),  # unknown field
        ("get_district_price_observations", {}),  # product_key is required
        ("list_geographic_markets", {"region_id": "r" * 81}),
    ],
)
def test_inputs_are_strict_and_bounded(name: str, args: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        spec(name).input_model.model_validate(args)


# ------------------------------------------------------------------------------------------------ price scenario


def test_the_scenario_is_not_offered_to_the_model_in_the_final(tool_context: Any) -> None:
    # docs/PRODUCT.md: the one-month scenario is development-only, so the registry the runner hands the model (and
    # the only tools it executes) leaves it out even with per-seller prices; its availability rule stays for later
    plain = tool_context("plain")
    assert "simulate_price_scenario" in NOT_IN_FINAL
    assert "simulate_price_scenario" not in {s.name for s in build_registry(plain)}
    assert spec("simulate_price_scenario").available(plain)
    assert not spec("simulate_price_scenario").available(tool_context("no_base"))
    assert (
        spec("simulate_price_scenario").input_model is PriceScenarioRequest
    )  # the service's own strict contract


def test_the_scenario_tool_returns_the_service_result(tool_context: Any) -> None:
    ctx = tool_context("plain")
    env = ctx.extras["env"]
    found = (
        env.duck()
        .execute(
            "SELECT dataset_id, product_key FROM obs.price_observations WHERE price_type = 'range_min'"
            " AND entity_id IS NOT NULL GROUP BY 1, 2 ORDER BY count(DISTINCT entity_id) DESC LIMIT 1"
        )
        .fetchone()
    )
    assert found is not None
    args = {
        "dataset_id": found[0],
        "product_key": found[1],
        "price_type": "range_min",
        "fx_pct": 10.0,
        "local_cost_pct": 2.0,
        "import_share_pct": 40.0,
    }
    result = run(ctx, "simulate_price_scenario", **args)
    with env.pg() as conn:
        expected = price_scenario(env.analytics(ctx), conn, PriceScenarioRequest.model_validate(args))
    assert result.kind == SCENARIO_KIND
    assert result.context.provenance == Provenance.synthetic_evaluation  # the base dataset's class is carried
    assert [t.name for t in result.tables] == [t.name for t in expected.tables]
    for table in result.tables:
        assert rows(result, table.name) == rows(expected, table.name)
    assert result.facts == expected.facts


def test_the_scenario_keeps_its_contract_rules() -> None:
    model = spec("simulate_price_scenario").input_model
    base = {"dataset_id": "d", "product_key": "p", "price_type": "range_min"}
    with pytest.raises(ValidationError):
        model.model_validate({**base, "internal_pct": 5.0})  # a seller's own change needs the chosen seller
    with pytest.raises(ValidationError):
        model.model_validate({**base, "fx_pct": 900.0})
    with pytest.raises(ValidationError):
        model.model_validate({**base, "price_type": "exchange_quote"})


# ------------------------------------------------------------------------------------------- price explanation


def facts_of(result: AnalyticResult) -> dict[str, Any]:
    return {f.name: f.value for f in result.facts}


def test_the_explanation_tool_reports_the_engine_and_stores_nothing(tool_context: Any, engine) -> None:  # type: ignore[no-untyped-def]
    from xray.db.schema import ana

    ctx = tool_context("world")
    args = {
        "dataset_id": WORLD.dataset_id,
        "product_key": WORLD.retail_key,
        "entity_id": WORLD.idiosyncratic_entity,
        "event_start": WORLD.idiosyncratic_week,
        "event_end": WORLD.idiosyncratic_week + timedelta(days=6),
    }
    with engine.connect() as conn:
        runs_before = conn.execute(select(func.count()).select_from(ana.explanation_runs)).scalar_one()
    result = run(ctx, "explain_price_change", **args)
    with engine.connect() as conn:
        assert (
            conn.execute(select(func.count()).select_from(ana.explanation_runs)).scalar_one() == runs_before
        )

    out = explain(ctx.extras["env"].analytics(ctx), ExplanationRequest.model_validate(args)).out
    assert result.kind == EXPLANATION_KIND and result.context == out.context
    facts = facts_of(result)
    assert facts["observed_change_pct"] == out.observed_change_pct
    assert facts["expected_change_pct"] == out.expected_change_pct
    assert facts["residual_change_pct"] == out.residual_change_pct
    assert facts["decomposition_valid"] is out.decomposition_valid
    assert out.prediction_interval is not None
    assert (facts["expected_low_pct"], facts["expected_high_pct"]) == (
        out.prediction_interval.ci_low,
        out.prediction_interval.ci_high,
    )

    factors = {r["factor"]: r for r in rows(result, "factors")}
    assert set(factors) == {f.factor for f in out.factors}
    for f in out.factors:
        row = factors[f.factor]
        assert (row["evidence_state"], row["contribution_pct"]) == (f.evidence_state, f.contribution_pct)
        if f.interval is not None:  # log-point bounds through the engine's own pct()
            assert (row["contribution_low_pct"], row["contribution_high_pct"]) == (
                pct(f.interval.ci_low),
                pct(f.interval.ci_high),
            )

    path = rows(result, "path")
    assert len(path) == len(out.path) > 1 and out.base_price is not None
    for row, step in zip(path, out.path, strict=True):
        assert row["period"] == step.period and row["observations"] == step.n_obs
        if step.observed_log is not None:  # the contract's mapping: price = base_price · e^log
            assert row["observed_price"] == round(out.base_price * math.exp(step.observed_log), 2)
    assert result.quality.limitations == out.limitations
    assert result.method.method_id == "price_explanation" and result.method.version == out.model_version


def test_the_explanation_input_is_strict_and_bounded() -> None:
    model = spec("explain_price_change").input_model
    base = {"dataset_id": "d", "product_key": "p", "event_start": "2024-01-01", "event_end": "2024-01-07"}
    assert model.model_validate(base).drivers == [
        "usd_uzs",
        "wholesale_price",
        "seasonality",
        "common_market_shock",
    ]
    for bad in ({"drivers": ["weather"]}, {"signal_id": "s"}, {"entity_id": "e" * 121}, {"event_end": None}):
        with pytest.raises(ValidationError):
            model.model_validate({**base, **bad})


# ------------------------------------------------------------------------------------------- decision history


def test_the_decision_history_tool_reports_the_service(tool_context: Any) -> None:
    ctx = tool_context("world")
    args = {"dataset_id": WORLD.dataset_id, "entity_id": "R1", "product_key": WORLD.retail_key}
    result = run(ctx, "get_price_decision_history", **args)
    out = decision_history(ctx.extras["env"].analytics(ctx), DecisionHistoryQuery.model_validate(args))
    assert result.kind == HISTORY_KIND and result.context == out.context
    decisions = rows(result, "decisions")
    assert len(decisions) == len(out.decisions) > 0
    for row, d in zip(decisions, out.decisions, strict=True):
        assert (
            row["obs_date"],
            row["previous_price"],
            row["price"],
            row["change_pct"],
            row["direction"],
        ) == (
            d.obs_date,
            d.previous_price,
            d.price,
            d.change_pct,
            d.direction,
        )
        assert row["observation_ids"] == ", ".join(r.observation_id for r in d.rows)
    facts = facts_of(result)
    for name in ("observations", "changes", "ups", "downs", "up_frequency", "typical_step_pct", "stale"):
        assert facts[name] == getattr(out, name)
    if out.parallel_moves:  # a chance-tested question, said so beside the table
        assert len(rows(result, "parallel_moves")) == len(out.parallel_moves)
        assert PARALLEL_NOTE_UZ in result.quality.limitations
    assert set(out.limitations) <= set(result.quality.limitations)
    assert result.method.version == out.model_version


def test_the_decision_history_input_is_strict_and_bounded() -> None:
    model = spec("get_price_decision_history").input_model
    base = {"dataset_id": "d", "entity_id": "e", "product_key": "p"}
    model.model_validate(base)
    for bad in ({"entity_id": None}, {"window": 4}, {"product_key": "p" * 121}):
        with pytest.raises(ValidationError):
            model.model_validate({**base, **bad})


# ------------------------------------------------------------------------------------------- stored DNA profiles

ESTIMATED_ON = "snp_analyst_dna_estimated"  # not the run's snapshot: the result must say so
# The DNA tables are append-only (a trigger refuses DELETE), so this module's profiles stay for the rest of the run;
# a dataset id of its own keeps them out of every other test's listings.
PROFILE_DATASET = "analyst_tools_dna_world"


def test_the_profile_tool_is_offered_only_with_stored_profiles(
    tool_context: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xray.modules.market_dna import service

    def page(total: int) -> Any:
        return lambda conn, **kw: Page(items=[], total=total, limit=1, offset=0)

    monkeypatch.setattr(service, "list_profiles", page(0))
    assert "get_market_dna_profile" not in {s.name for s in build_registry(tool_context("world"))}
    monkeypatch.setattr(service, "list_profiles", page(3))
    assert "get_market_dna_profile" in {s.name for s in build_registry(tool_context("world"))}


@pytest.fixture(scope="module")
def stored_profiles(engine, snapshots: dict[str, Path]) -> Iterator[list[str]]:  # type: ignore[no-untyped-def]
    """R1's profiles estimated on the DNA world and stored as a job would, under this module's own dataset id."""
    import dataclasses

    from xray.modules.market_dna import service
    from xray.warehouse.access import AnalyticsContextImpl

    env = ToolEnv("snp_analyst_lm_world", str(snapshots["world"]), engine)
    ctx = AnalyticsContextImpl(
        snapshot_id=env.snapshot_id,
        path=str(snapshots["world"]),
        user_id=str(uuid4()),
        permissions=frozenset(),
    )
    ctx._cursor = env.duck()
    drafts, _ = service.estimate_profiles(
        ctx, DnaEstimateRequest(dataset_id=WORLD.dataset_id, entity_id=["R1"])
    )
    assert drafts
    own = [
        dataclasses.replace(d, dataset=dataclasses.replace(d.dataset, dataset_id=PROFILE_DATASET))
        for d in drafts
    ]
    with engine.begin() as conn:
        ids = service.store_profiles(conn, own, ESTIMATED_ON)
    env.close()
    yield [str(i) for i in ids]


def test_the_profile_tool_returns_each_stored_profile(
    tool_context: Any, engine, stored_profiles: list[str]
) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.market_dna import service

    ctx = tool_context("world")
    results = run_all(ctx, "get_market_dna_profile", entity_id="R1", dataset_id=PROFILE_DATASET)
    with engine.connect() as conn:
        profiles = service.entity_profiles(conn, "R1", PROFILE_DATASET)
    assert len(results) == len(profiles) >= 1
    for result, profile in zip(results, profiles, strict=True):
        assert result.kind == PROFILE_KIND and result.context == profile.context
        table = rows(result, "parameters")
        assert [(r["parameter_id"], r["value"], r["status"]) for r in table] == [
            (p.parameter_id, p.value, p.status) for p in profile.parameters
        ]
        assert any(ESTIMATED_ON in text for text in result.quality.limitations)  # another snapshot, said so
    one = profiles[0]
    narrowed = run_all(
        ctx, "get_market_dna_profile", entity_id="R1", dataset_id=PROFILE_DATASET, product_key=one.product_key
    )
    assert {r.params["product_key"] for r in narrowed} == {one.product_key}
    with pytest.raises(ToolUnavailable, match="saqlangan DNA profili yo‘q"):
        run_all(ctx, "get_market_dna_profile", entity_id="R-yoq")


# ------------------------------------------------------------------------------------------- cached tools


def test_cached_tools_read_only_the_snapshot(tool_context: Any) -> None:
    """The tools the runner reuses across runs (SNAPSHOT_PURE_TOOLS) on the plain fixture snapshot; run() fails any
    that opens a Postgres connection. The local-market, explanation and decision-history tools are checked the same
    way by their tests above. Price synchronization is kept out of the list: it reads ownership links."""
    ctx = tool_context("plain")
    found = (
        ctx.extras["env"]
        .duck()
        .execute("SELECT product_key, count(*) FROM norm.deals GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 1")
        .fetchone()
    )
    deals = {"dataset_id": "fixture_registry", "product_key": [found[0]]}
    series = {"dataset_id": "fixture_uzex_daily", "product_key": "sugar~fx000003", "price_type": "range"}
    checked = {
        "list_available_datasets": {"query": "sugar"},
        "get_observed_price_series": {**series, "freq": "week"},
        "get_economic_factor_series": {
            "factor_id": "usd_uzs",
            "dataset_id": "fixture_registry",
            "freq": "month",
        },
        "detect_price_anomalies": deals,
        "detect_structural_changes": deals,
    }
    for name, args in checked.items():
        assert run_all(ctx, name, **args), name
    covered = set(checked) | set(LOCAL) | {"explain_price_change", "get_price_decision_history"}
    assert covered == SNAPSHOT_PURE_TOOLS
    sync = spec("analyze_price_synchronization")
    with postgres_connections() as opened:
        sync.run(ctx, sync.input_model.model_validate(deals))
    assert opened and "analyze_price_synchronization" not in SNAPSHOT_PURE_TOOLS

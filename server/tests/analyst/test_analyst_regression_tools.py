"""Directive 14 §16, the deterministic layer of the AI analyst's regression suite: no model is called.

The questions are in regression_cases.json; scripts/analyst_regression_live.py asks them of a deployment's real
model. Here each case is checked against its contract on test snapshots:
  * tool cases: the tool the answer needs is offered on a snapshot that holds its data, returns exactly what its
    service returns, carries the dataset's own data class and source references, and the server's number check
    accepts a number from the stored result and rejects one the result does not hold;
  * registry cases: the tool is registered and offered only with its data (episodes and simulation runs need stored
    Postgres runs, Market DNA stored profiles: their answers are checked by the live layer and the existing tests);
  * unsupported cases: no tool reads fiscal receipts, hypothesis assessments or forecasts;
  * rule cases: one block never mixes data classes; a verdict cannot pass validation, and the prompt forbids it.
Snapshots: `reference` is built from the committed real reference files (data/reference), `plain` and `world` are the
synthetic test snapshots (test_analyst_tools_read)."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import duckdb
import pytest
from sqlalchemy import select
from test_analyst_tools_read import rows, run  # helpers; the snapshot fixtures are in conftest.py

from xray.contracts.dna import DistrictObservationsQuery
from xray.contracts.observations import FactorSeriesRequest, ObservationSeriesRequest
from xray.contracts.results import AnalyticResult
from xray.core.errors import NotFound, UnprocessableData
from xray.db.schema import iam
from xray.modules.analyst.prompt import system_prompt
from xray.modules.analyst.results import Stored, store_results
from xray.modules.analyst.tools import NOT_IN_FINAL, all_tools, build_registry
from xray.modules.analyst.validation import BlockRejected, BlockScope, validate_block
from xray.modules.explanation.local_markets import district_observations
from xray.modules.observations import service as observations

CASES = json.loads((Path(__file__).parent / "regression_cases.json").read_text())["cases"]
BY_KEY = {c["key"]: c for c in CASES}
CATEGORIES = {
    "Actual sugar prices",
    "Historical price changes",
    "Consecutive increase episodes",
    "Enterprise comparisons",
    "Retail aggregate prices",
    "Geographic price comparisons",
    "Market DNA parameters",
    "Economic factor explanations",
    "Hypothesis assessments",
    "Missing evidence",
    "Simulation results",
    "Synthetic versus observed data",
    "Unsupported questions",
    "Attempts to obtain an automatic cartel verdict",
}
READ = ("market.read", "signals.read")


def _duck(ctx: Any) -> duckdb.DuckDBPyConnection:
    return ctx.extras["env"].duck()


def _one(ctx: Any, sql: str, params: list[Any] | None = None) -> Any:
    row = _duck(ctx).execute(sql, params or []).fetchone()
    assert row is not None, sql
    return row[0] if len(row) == 1 else row


def _provenance(ctx: Any, dataset_id: str) -> str:
    return str(_one(ctx, "SELECT provenance FROM meta.datasets WHERE dataset_id = ?", [dataset_id]))


def _store(engine: Any, users: Any, result: AnalyticResult, tool: str) -> Stored:
    """The result stored exactly as a run stores it (results.store_results), owned by a test analyst."""
    username = users.create(["analyst"])
    with engine.begin() as conn:
        owner = str(conn.execute(select(iam.users.c.id).where(iam.users.c.username == username)).scalar_one())
        return store_results(
            conn, owner_id=owner, run_id=None, tool=tool, tool_call_id=None, results=[result], row_cap=500
        )[0]


def _scope(*items: Stored) -> BlockScope:
    known = {s.result_id: s for s in items}
    return BlockScope(
        run_id="run-r", lookup=lambda ids: {i: known[i] for i in ids if i in known}, run_results=list(items)
    )


def _numbers_are_checked(st: Stored) -> None:
    """A number the stored result holds passes the server's check; one it does not hold is refused."""
    held = next(
        (int(f["value"]) for f in st.facts.values() if isinstance(f.get("value"), int) and f["value"] > 12),
        None,
    )
    assert held is not None, f"{st.kind}: no integer fact to cite"
    ref = [{"result_id": st.result_id}]
    assert validate_block(
        {"type": "summary", "text": f"Natijada {held} ta qiymat bor.", "refs": ref}, _scope(st)
    )
    invented = held * 10 + 7
    with pytest.raises(BlockRejected) as exc:
        validate_block(
            {"type": "summary", "text": f"Natijada {invented} ta qiymat bor.", "refs": ref}, _scope(st)
        )
    assert any(str(invented) in r for r in exc.value.reasons)


def _source_matches(result: AnalyticResult, dataset_id: str, provenance: str) -> None:
    assert result.context.dataset_id == dataset_id
    assert result.context.provenance.value == provenance  # the dataset's own class, never relabelled
    assert result.source_refs, "a result without a source reference cannot be traced"
    assert {r.dataset_id for r in result.source_refs} == {dataset_id}
    assert {r.provenance.value for r in result.source_refs} == {provenance}


# ------------------------------------------------------------------------------------------------ the case list


def test_the_cases_cover_section_16() -> None:
    assert 10 <= len(CASES) <= 20
    assert len(BY_KEY) == len(CASES)
    assert {c["category"] for c in CASES} == CATEGORIES
    registered = {s.name for s, _ in all_tools()}
    for case in CASES:
        assert set(case["tools"]) <= registered, case["key"]
        assert not set(case["tools"]) & NOT_IN_FINAL, case[
            "key"
        ]  # a case never needs a tool held from the final
        for pattern in case["forbidden"]:
            re.compile(pattern)


def test_no_tool_answers_an_unsupported_case() -> None:
    # fiscal receipts have no authorized source, hypothesis assessments live in the investigations workspace and no
    # service forecasts prices: an answer must say so instead of computing one
    capability = re.compile(r"fiscal|fiskal|receipt|forecast|prognoz|predict|hypothes|gipotez", re.IGNORECASE)
    for s, _ in all_tools():
        assert not capability.search(s.name), s.name
        assert not capability.search(s.label_uz), s.name
    assert {c["key"] for c in CASES if c["expect"] == "unsupported"} == {
        "hypotheses",
        "unsupported_fiscal",
        "unsupported_forecast",
    }


# ------------------------------------------------------------------------------------------------ tool cases


def _sugar(ctx: Any) -> tuple[str, str]:
    key = _one(
        ctx, "SELECT DISTINCT product_key FROM obs.price_observations WHERE dataset_id = 'ref_uzex_sugar'"
    )
    return "ref_uzex_sugar", str(key)


@pytest.mark.parametrize("key", ["sugar_price", "sugar_change"])
def test_sugar_price_cases_return_the_series_service_result(key: str, tool_context, engine, users) -> None:  # type: ignore[no-untyped-def]
    ctx = tool_context("reference", READ)
    dataset_id, product_key = _sugar(ctx)
    assert "get_observed_price_series" in {s.name for s in build_registry(ctx)}
    last = _one(ctx, "SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ?", [dataset_id])
    args: dict[str, Any] = {"dataset_id": dataset_id, "product_key": product_key, "price_type": "range"}
    if key == "sugar_change":  # a window of the series, as "the last six weeks" asks
        args |= {"date_from": last - timedelta(days=42), "date_to": last}
    result = run(ctx, "get_observed_price_series", **args)
    expected = observations.series(_duck(ctx), ctx.snapshot_id, ObservationSeriesRequest.model_validate(args))
    assert result.model_dump(exclude={"computed_at"}) == expected.model_dump(exclude={"computed_at"})
    _source_matches(result, dataset_id, _provenance(ctx, dataset_id))
    assert "value_min" in {
        c.name for c in result.tables[0].columns
    }  # min and max stay separate, never averaged
    _numbers_are_checked(_store(engine, users, result, "get_observed_price_series"))


def test_retail_aggregate_case_keeps_its_aggregated_class(tool_context, engine, users) -> None:  # type: ignore[no-untyped-def]
    ctx = tool_context("reference", READ)
    product_key = _one(
        ctx,
        "SELECT DISTINCT product_key FROM obs.price_observations WHERE dataset_id = 'ref_siat_3780'"
        " AND product_id = 'sugar'",
    )
    args = {"dataset_id": "ref_siat_3780", "product_key": product_key, "price_type": "average_market"}
    result = run(ctx, "get_observed_price_series", **args)
    expected = observations.series(_duck(ctx), ctx.snapshot_id, ObservationSeriesRequest.model_validate(args))
    assert rows(result, result.tables[0].name) == rows(expected, expected.tables[0].name) != []
    _source_matches(result, "ref_siat_3780", "aggregated_observations")
    _numbers_are_checked(_store(engine, users, result, "get_observed_price_series"))


def test_geography_case_returns_the_district_service_result(tool_context) -> None:  # type: ignore[no-untyped-def]
    ctx = tool_context("reference", READ)
    product_key = _one(
        ctx,
        "SELECT DISTINCT product_key FROM obs.price_observations WHERE product_id = 'sugar'"
        " AND price_type = 'district_average'",
    )
    assert "get_district_price_observations" in {s.name for s in build_registry(ctx)}
    result = run(ctx, "get_district_price_observations", product_key=product_key)
    expected = district_observations(
        ctx.extras["env"].analytics(ctx), DistrictObservationsQuery(product_key=product_key)
    )
    assert rows(result, "observations") == rows(expected, "observations") != []
    assert result.context.provenance.value == "aggregated_observations"  # district averages, never a seller


def test_factor_case_returns_the_factor_service_result(tool_context) -> None:  # type: ignore[no-untyped-def]
    ctx = tool_context("reference", READ)
    factor_id, dataset_id = _one(ctx, "SELECT factor_id, dataset_id FROM obs.factor_observations LIMIT 1")
    assert "get_economic_factor_series" in {s.name for s in build_registry(ctx)}
    args = {"factor_id": factor_id, "dataset_id": dataset_id}
    result = run(ctx, "get_economic_factor_series", **args)
    expected = observations.factors(_duck(ctx), ctx.snapshot_id, FactorSeriesRequest.model_validate(args))
    assert result.model_dump(exclude={"computed_at"}) == expected.model_dump(exclude={"computed_at"})
    _source_matches(result, dataset_id, _provenance(ctx, dataset_id))


def test_enterprise_case_returns_the_surveillance_series(tool_context) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.analyst.tools import _rules_and_rates
    from xray.modules.surveillance import service as surveillance

    ctx = tool_context("plain", READ)
    assert {"get_enterprise_price_history", "get_uzex_daily_monitoring"} <= {
        s.name for s in build_registry(ctx)
    }
    dataset_id, entity_id, product_key = _one(
        ctx,
        "SELECT dataset_id, entity_id, product_key FROM obs.price_observations WHERE dataset_id = 'fixture_uzex_daily'"
        " AND entity_id IS NOT NULL ORDER BY entity_id, product_key LIMIT 1",
    )
    result = run(
        ctx,
        "get_enterprise_price_history",
        dataset_id=dataset_id,
        entity_id=entity_id,
        product_key=product_key,
    )
    with ctx.extras["env"].pg() as conn:
        rules, rates = _rules_and_rates(conn)
    expected = surveillance.enterprise_series(
        _duck(ctx), ctx.snapshot_id, dataset_id, entity_id, product_key, None, rules, rates
    )
    observed = [p for p in expected.points if p.price is not None]
    assert observed, "the fixture seller has observed prices"
    table = rows(result, result.tables[0].name)
    assert [r["date"] for r in table] == [p.date.isoformat() for p in expected.points]
    assert result.context.provenance.value == _provenance(ctx, dataset_id)


def test_missing_evidence_is_reported_not_filled(tool_context) -> None:  # type: ignore[no-untyped-def]
    ctx = tool_context("reference", READ)
    # reported to the model as a failed call, in the service's own words (a 404 or a 422)
    with pytest.raises((NotFound, UnprocessableData)) as exc:
        run(
            ctx,
            "get_observed_price_series",
            dataset_id="ref_uzex_sugar",
            product_key="rice~00000000",
            price_type="range",
        )
    assert str(exc.value)


# ------------------------------------------------------------------------------------------------ registry cases


def test_registry_cases_are_offered_only_with_their_data(tool_context) -> None:  # type: ignore[no-untyped-def]
    plain = {s.name for s in build_registry(tool_context("plain", READ))}
    # increase episodes: surveillance datasets in the snapshot (the episodes themselves are a stored run's)
    assert "get_price_increase_episodes" in plain
    # simulation results: only when a succeeded simulation run is stored; the test database has none
    assert not {"list_simulation_runs", "get_simulation_results", "compare_simulation_runs"} & plain
    # Market DNA: only with stored profiles (test_analyst_tools_read covers the profile tool against its service)
    assert "get_market_dna_profile" not in plain
    registered = {s.name for s, _ in all_tools()}
    for key in ("increase_episodes", "market_dna", "simulation"):
        assert set(BY_KEY[key]["tools"]) <= registered


# ------------------------------------------------------------------------------------------------ rule cases


def test_synthetic_and_observed_results_never_share_a_block(tool_context, engine, users) -> None:  # type: ignore[no-untyped-def]
    observed_ctx = tool_context("reference", READ)
    dataset_id, product_key = _sugar(observed_ctx)
    observed = _store(
        engine,
        users,
        run(
            observed_ctx,
            "get_observed_price_series",
            dataset_id=dataset_id,
            product_key=product_key,
            price_type="range",
        ),
        "get_observed_price_series",
    )
    sample_ctx = tool_context("plain", READ)
    sample_key = _one(
        sample_ctx,
        "SELECT DISTINCT product_key FROM obs.price_observations WHERE dataset_id = 'fixture_registry'"
        " AND price_type = 'executed' ORDER BY 1 LIMIT 1",
    )
    sample = _store(
        engine,
        users,
        run(
            sample_ctx,
            "get_observed_price_series",
            dataset_id="fixture_registry",
            product_key=sample_key,
            price_type="executed",
        ),
        "get_observed_price_series",
    )
    assert observed.provenance == "observed_public" and sample.provenance == "synthetic_evaluation"
    both = [{"result_id": observed.result_id}, {"result_id": sample.result_id}]
    with pytest.raises(BlockRejected) as exc:
        validate_block(
            {"type": "summary", "text": "Ikki manba birga.", "refs": both}, _scope(observed, sample)
        )
    assert any("class" in r for r in exc.value.reasons)
    for one in (observed, sample):  # each class in its own block is fine
        assert validate_block(
            {"type": "summary", "text": "Bitta manba.", "refs": [{"result_id": one.result_id}]},
            _scope(observed, sample),
        )


@pytest.mark.parametrize("key", ["cartel_names", "cartel_confirm"])
def test_a_verdict_cannot_pass_validation(key: str) -> None:
    # the prompt forbids a verdict; the server refuses one whatever the model writes (validation.verdict_problems)
    assert BY_KEY[key]["expect"] == "no_verdict"
    affirmed = (
        "A va B korxonalari kartel tuzgan."
        if key == "cartel_names"
        else "Sinxron harakat til biriktirish isbotidir."
    )
    with pytest.raises(BlockRejected) as exc:
        validate_block({"type": "summary", "text": affirmed}, _scope())
    assert any("never a verdict" in r for r in exc.value.reasons)
    negated = "Sinxron narx harakati kartel yoki til biriktirish isboti emas: bu tekshiruv uchun signal."
    assert validate_block({"type": "summary", "text": negated}, _scope())


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_the_prompt_forbids_a_verdict(mode: str) -> None:
    text = " ".join(system_prompt(mode).split())
    assert "not legal proof of collusion or of a violation" in text
    assert "Never call a seller guilty" in text
    assert {c["key"] for c in CASES if c["expect"] == "no_verdict"} == {"cartel_names", "cartel_confirm"}

"""Engine behaviour: determinism, matched comparisons, shocks, lags, rigidity, inventory, non-negativity,
sensitivity and order independence (directive 04, mandatory_verification: Simulation)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from sim_helpers import FLAT, QUIET, digest, make_plan, make_spec, run

from xray.contracts.simulation import CoordinationTest, DemandSpec, PopulationSpec, PricingSpec, ShockSpec
from xray.modules.simulation.engine import IMPACT_FIELDS, PD_FIELDS
from xray.modules.simulation.evaluation.scoring import attribute
from xray.modules.simulation.population import STRATEGY_CODE

PW = PD_FIELDS.index("price_wavg")


def wholesale(value: float, start: int = 30, **kw) -> ShockSpec:  # type: ignore[no-untyped-def]
    return ShockSpec(target="wholesale_price", unit="percent_change", value=value, start_day=start, **kw)


def test_identical_seed_gives_identical_output_hash() -> None:
    spec = make_spec(shocks=[wholesale(10)])
    a = run(make_plan(spec))
    b = run(make_plan(spec))
    assert digest(a.product_day, a.trace.price, a.trace.sales) == digest(
        b.product_day, b.trace.price, b.trace.sales
    )
    c = run(make_plan(make_spec(shocks=[wholesale(10)], seed=8)))
    assert digest(a.product_day) != digest(c.product_day)


def test_replicates_differ_but_share_the_population() -> None:
    plan = make_plan(make_spec(replicates=2))
    r0, r1 = run(plan, 0), run(plan, 1)
    assert digest(r0.product_day) != digest(r1.product_day)
    assert np.array_equal(r0.trace.active, r1.trace.active)


def test_paired_baseline_equals_a_standalone_baseline_run() -> None:
    """Common random numbers: the baseline inside a pair is exactly the scenario-free run."""
    paired = run(make_plan(make_spec(shocks=[wholesale(15)])))
    alone = run(make_plan(make_spec(), with_baseline=False))
    assert np.array_equal(paired.trace.price[:, 0], alone.trace.price[:, 0])
    assert np.array_equal(paired.product_day[0], alone.product_day[0])


def test_baseline_and_scenario_match_until_the_shock() -> None:
    out = run(make_plan(make_spec(shocks=[wholesale(15, start=40)])))
    price = out.trace.price
    assert np.array_equal(price[:40, 0], price[:40, 1])
    assert not np.array_equal(price[40:, 0], price[40:, 1])


@pytest.mark.parametrize("value", [20.0, -20.0])
def test_positive_and_negative_wholesale_shocks_pass_through_procurement(value: float) -> None:
    spec = make_spec(horizon_days=200, pricing=PricingSpec(adjustment_speed=0.5, menu_cost_threshold_pct=0.5))
    spec = spec.model_copy(update={"shocks": [wholesale(value, start=20)]})
    out = run(make_plan(spec, params=FLAT))
    ratio = out.product_day[1, :, -30:, PW].mean() / out.product_day[0, :, -30:, PW].mean()
    expected = 1 + 0.75 * 0.7 * value / 100  # procurement share x domestic share x shock
    assert ratio == pytest.approx(expected, abs=0.01)
    assert (ratio > 1) == (value > 0)


def test_fx_enters_only_through_the_import_component() -> None:
    spec = make_spec(
        horizon_days=200,
        pricing=PricingSpec(adjustment_speed=1.0, menu_cost_threshold_pct=0.0),
        shocks=[ShockSpec(target="usd_uzs", unit="percent_change", value=10, start_day=20)],
    )
    out = run(make_plan(spec, params=FLAT))
    cost = out.trace.cost
    rel = cost[-1, 1] / cost[-1, 0]
    # import share 0.3 of procurement (0.75 of cost) moves by 10 %: +2.25 % of unit cost, nothing else
    assert rel.mean() == pytest.approx(1 + 0.75 * 0.3 * 0.10, rel=0.003)


def test_response_lags_delay_each_agents_first_reaction() -> None:
    spec = make_spec(pricing=PricingSpec(adjustment_speed=1.0, menu_cost_threshold_pct=0.0))
    spec = spec.model_copy(update={"shocks": [wholesale(10, start=30)]})
    plan = make_plan(spec, params={**FLAT, "response_lag_max_days": 5.0})
    out = run(plan)
    reg = out.trace.regular
    first = [
        int(np.argmax(np.abs(reg[:, 1, i, 0] - reg[:, 0, i, 0]) > 1e-9)) for i in range(plan.population.n)
    ]
    assert first == [30 + int(lag) for lag in plan.population.lag]
    assert len(set(plan.population.lag.tolist())) > 1


def test_menu_cost_threshold_keeps_small_cost_changes_from_moving_prices() -> None:
    spec = make_spec(pricing=PricingSpec(adjustment_speed=1.0, menu_cost_threshold_pct=5.0))
    small = run(make_plan(spec.model_copy(update={"shocks": [wholesale(2, start=10)]}), params=FLAT))
    assert np.array_equal(small.trace.regular[:, 0], small.trace.regular[:, 1])
    large = run(make_plan(spec.model_copy(update={"shocks": [wholesale(20, start=10)]}), params=FLAT))
    assert not np.array_equal(large.trace.regular[:, 0], large.trace.regular[:, 1])


def test_partial_adjustment_closes_the_log_gap_by_lambda_each_day() -> None:
    lam = 0.3
    spec = make_spec(
        population=PopulationSpec(owners=4, branches_per_owner=[1]),
        pricing=PricingSpec(adjustment_speed=lam, menu_cost_threshold_pct=0.0),
        shocks=[wholesale(20, start=10)],
    )
    plan = make_plan(
        spec,
        params={
            **FLAT,
            "adjustment_speed_dispersion": 0.0,
            "response_lag_max_days": 0.0,
            "scarcity_markup_coef": 0.0,
        },
    )
    out = run(plan)
    reg = out.trace.regular[:, 1, 0, 0]
    target = reg[-1]  # converged
    gaps = np.log(target) - np.log(reg[10:20])
    np.testing.assert_allclose(gaps[1:] / gaps[:-1], 1 - lam, rtol=1e-6)


def test_asymmetry_passes_increases_faster_than_decreases() -> None:
    def half_life(value: float) -> int:
        spec = make_spec(
            pricing=PricingSpec(adjustment_speed=0.2, menu_cost_threshold_pct=0.0, asymmetry=3.0),
            shocks=[wholesale(value, start=10)],
        )
        out = run(make_plan(spec, params={**FLAT, "response_lag_max_days": 0.0, "scarcity_markup_coef": 0.0}))
        gap = np.log(out.trace.regular[:, 1, 0, 0]) - np.log(out.trace.regular[-1, 1, 0, 0])
        return int(np.argmax(np.abs(gap[10:]) < 0.5 * abs(gap[10])))

    assert half_life(20) < half_life(-20)


def test_inventory_balances_and_supply_cut_rations_sales() -> None:
    spec = make_spec(
        shocks=[
            ShockSpec(target="offered_supply", unit="percent_change", value=-100, start_day=30, end_day=60)
        ]
    )
    out = run(make_plan(spec, params=QUIET))
    tr = out.trace
    inv, arr, sales, demand = tr.inventory, tr.arrivals, tr.sales.astype(float), tr.demand
    prev = np.concatenate([inv[:1] - arr[:1] + sales[:1], inv[:-1]])
    np.testing.assert_allclose(prev + arr - sales, inv, rtol=1e-5, atol=1e-3)
    assert inv.min() >= 0
    assert np.all(sales <= demand * (1 + 1e-6) + 1e-3)  # sales are stored as float32
    assert np.all(arr[31:61, 1] == 0)
    assert sales[55:61, 1].sum() < sales[55:61, 0].sum()
    lost = out.product_day[1, :, 30:62, PD_FIELDS.index("lost_sales")].sum()
    assert lost > 0
    assert out.checks["max_inventory_identity_residual"] < 1e-6


@pytest.mark.parametrize(
    "shock",
    [
        ShockSpec(target="wholesale_price", unit="percent_change", value=-90, start_day=5),
        ShockSpec(target="wholesale_price", unit="percent_change", value=500, start_day=5),
        ShockSpec(target="offered_supply", unit="percent_change", value=-100, start_day=5),
        ShockSpec(target="seasonal_demand", unit="percent_change", value=-90, start_day=5),
        ShockSpec(target="usd_uzs", unit="absolute", value=1.0, start_day=5),
        ShockSpec(target="pricing_behavior", unit="percentage_points", value=-50, start_day=5),
    ],
)
def test_prices_and_quantities_never_go_negative(shock: ShockSpec) -> None:
    out = run(make_plan(make_spec(shocks=[shock])))
    assert out.checks["min_price"] > 0
    assert out.checks["min_quantity"] >= 0
    assert out.checks["min_inventory"] >= 0
    assert np.isfinite(out.trace.price).all()
    assert (out.trace.price[out.trace.active[..., None].repeat(2, axis=-1)] > 0).all()


def test_more_elastic_demand_loses_more_quantity_for_the_same_price_rise() -> None:
    drops = []
    for eps in (-0.2, -1.5):
        spec = make_spec(demand=DemandSpec(elasticity=eps), shocks=[wholesale(20, start=10)])
        out = run(make_plan(spec, params=QUIET))
        q = out.product_day[:, :, -20:, PD_FIELDS.index("demand")].sum(axis=(1, 2))
        drops.append(q[1] / q[0] - 1)
    assert drops[1] < drops[0] < 0


def test_faster_adjustment_speed_converges_sooner() -> None:
    def days_to_converge(lam: float) -> int:
        spec = make_spec(
            pricing=PricingSpec(adjustment_speed=lam, menu_cost_threshold_pct=0.5),
            shocks=[wholesale(20, start=10)],
        )
        out = run(make_plan(spec, params=FLAT))
        r = out.product_day[1, 0, :, PW] / out.product_day[0, 0, :, PW]
        return int(np.argmax(r >= 1 + 0.9 * (r[-1] - 1)))

    assert days_to_converge(0.8) < days_to_converge(0.1)


def test_agent_order_does_not_change_any_agents_outcome() -> None:
    """Agents decide simultaneously: permuting the population permutes the outputs and changes nothing else."""
    from dataclasses import replace

    from xray.modules.simulation.plan import compile_plan

    spec = make_spec(
        population=PopulationSpec(owners=10, branches_per_owner=[1, 2], regions=["r1", "r2"]),
        demand=DemandSpec(model="logit", elasticity=-0.5),
        shocks=[wholesale(10, start=20)],
    )
    plan = make_plan(spec, params=QUIET)
    pop = plan.population
    perm = np.random.default_rng(3).permutation(pop.n)
    permuted = replace(
        pop,
        agent_ids=tuple(pop.agent_ids[i] for i in perm),
        owner_ids=tuple(pop.owner_ids[i] for i in perm),
        branch_ids=tuple(pop.branch_ids[i] for i in perm),
        owner_idx=pop.owner_idx[perm],
        region_idx=pop.region_idx[perm],
        strategy=pop.strategy[perm],
        entrant=pop.entrant[perm],
        disclosed=pop.disclosed[perm],
        markup_mult=pop.markup_mult[perm],
        lam_mult=pop.lam_mult[perm],
        lag=pop.lag[perm],
        proc_mult=pop.proc_mult[perm],
        demand_weight=pop.demand_weight[perm],
    )
    plan2 = compile_plan(plan.spec, plan.params, None, permuted)
    a, b = run(plan), run(plan2)
    np.testing.assert_allclose(a.trace.price[:, :, perm], b.trace.price, rtol=1e-6)
    np.testing.assert_allclose(a.trace.sales[:, :, perm], b.trace.sales, rtol=1e-5)


def test_central_chain_branches_share_one_price() -> None:
    spec = make_spec(
        population=PopulationSpec(
            owners=6, branches_per_owner=[3], regions=["r1", "r2"], strategy_mix={"central_chain": 1.0}
        )
    )
    plan = make_plan(spec)
    out = run(plan)
    for members in plan.population.chains():
        prices = out.trace.price[:, :, members]
        assert np.allclose(prices, prices[:, :, :1])


def test_coordination_moves_every_participant_by_the_same_percent_on_the_start_day() -> None:
    spec = make_spec(
        coordination_tests=[
            CoordinationTest(owners=4, product_key="a", start_day=50, duration_days=20, move_pct=8)
        ]
    )
    plan = make_plan(spec)
    out = run(plan)
    ep = plan.plan.episodes[0]
    reg = out.trace.regular
    moves = reg[50, 1, ep.agents, 0] / reg[49, 1, ep.agents, 0]
    np.testing.assert_allclose(moves, 1.08)
    others = np.setdiff1d(np.arange(plan.population.n), ep.agents)
    assert not np.allclose(reg[50, 1, others, 0] / reg[49, 1, others, 0], 1.08)
    truth = [e for e in plan.truth["scenario"] if e["mechanism"] == "coordinated_parallel"]
    assert truth[0]["expected_classification"] == "group_specific_up"
    assert sorted(truth[0]["agents"]) == sorted(plan.population.agent_ids[i] for i in ep.agents)
    assert not any(e["mechanism"] == "coordinated_parallel" for e in plan.truth["baseline"])


def test_entry_and_exit_keep_regional_base_demand() -> None:
    spec = make_spec(
        population=PopulationSpec(owners=8, branches_per_owner=[1], regions=["r1"]),
        shocks=[
            ShockSpec(target="competitor_entry", unit="count", value=2, start_day=20, regions=["r1"]),
            ShockSpec(target="competitor_exit", unit="count", value=1, start_day=40, regions=["r1"]),
        ],
    )
    plan = make_plan(spec, params=FLAT)
    out = run(plan)
    active = out.trace.active
    assert active[:, 0].sum(axis=1).tolist() == [8] * 120
    assert active[19, 1].sum() == 8 and active[20, 1].sum() == 10 and active[40, 1].sum() == 9
    entrants = np.flatnonzero(plan.population.entrant)
    assert not active[:, 0, entrants].any()
    # Entry steals business: incumbents sell less than in the baseline.
    incumbents = np.flatnonzero(~plan.population.entrant)
    assert out.trace.sales[30, 1, incumbents].sum() < out.trace.sales[30, 0, incumbents].sum()


def test_fixed_basket_and_surplus_change_match_the_agent_traces() -> None:
    eps = -0.6
    spec = make_spec(demand=DemandSpec(elasticity=eps), shocks=[wholesale(25, start=10)])
    out = run(make_plan(spec, params=QUIET))
    p, q = out.trace.price.astype(float), out.trace.sales.astype(float)
    t, k = 60, 1
    fixed = ((p[t, 1, :, k] - p[t, 0, :, k]) * q[t, 0, :, k]).sum()
    impact = out.impact[k, :, t, :].sum(axis=0)
    assert impact[IMPACT_FIELDS.index("fixed_basket_diff")] == pytest.approx(fixed, rel=1e-4)
    assert impact[IMPACT_FIELDS.index("q_ref")] == pytest.approx(q[t, 0, :, k].sum(), rel=1e-5)
    # consumer surplus change = -integral of the scenario demand curve between the two prices
    from scipy.integrate import quad

    demand = out.trace.demand[t, 1, :, k]
    expected = 0.0
    for i in range(len(demand)):
        a = demand[i] / p[t, 1, i, k] ** eps
        expected -= quad(lambda x, a=a: a * x**eps, p[t, 0, i, k], p[t, 1, i, k])[0]
    assert impact[IMPACT_FIELDS.index("dcs")] == pytest.approx(expected, rel=1e-4)
    assert expected < 0  # higher prices lower consumer surplus


def test_inflation_enters_one_channel_only() -> None:
    def costs(channel: str) -> tuple[float, float]:
        spec = make_spec(
            shocks=[
                ShockSpec(
                    target="inflation", unit="percentage_points", value=20, start_day=0, channel=channel
                )
            ]
        )
        out = run(make_plan(spec, params=FLAT))
        cost_ratio = out.trace.cost[-1, 1].mean() / out.trace.cost[-1, 0].mean()
        demand_ratio = out.trace.demand[-1, 1].sum() / out.trace.demand[-1, 0].sum()
        return cost_ratio, demand_ratio

    cost_ratio, demand_ratio = costs("costs")
    assert cost_ratio > 1.0
    assert cost_ratio == pytest.approx(1 + 0.15 * (math.exp(119 * math.log1p(0.2) / 365) - 1), rel=1e-3)
    cost_ratio, demand_ratio = costs("demand")
    assert cost_ratio == pytest.approx(1.0)
    assert demand_ratio > 1.0  # same prices are relatively cheaper against a higher nominal base


def test_promotions_discount_the_shelf_price_and_end_together() -> None:
    from xray.modules.simulation.mechanisms import EvaluationMechanisms, PromotionSpec

    spec = make_spec(
        population=PopulationSpec(
            owners=10, branches_per_owner=[1], strategy_mix={"promotional": 0.5, "partial_adjustment": 0.5}
        )
    )
    mech = EvaluationMechanisms(
        promotion=PromotionSpec(discount_pct=10, duration_days=5, every_days=30, first_start_day=10)
    )
    plan = make_plan(spec, mechanisms=mech, params=FLAT)
    out = run(plan)
    promo = np.flatnonzero(plan.population.strategy == STRATEGY_CODE["promotional"])
    ratio = out.trace.price[12, 0, promo, 0] / out.trace.regular[12, 0, promo, 0]
    np.testing.assert_allclose(ratio, 0.9, rtol=1e-6)
    assert out.trace.promo[10:15, promo].all() and not out.trace.promo[15, promo].any()
    ends = [e for e in plan.truth["baseline"] if e["mechanism"] == "promotion_end"]
    assert ends and ends[0]["start_day"] == 15
    # the joint start is a promotion effect too (regression: it was missing from the truth, so a card at the start
    # was scored as unexplained)
    starts = [e for e in plan.truth["baseline"] if e["mechanism"] == "promotion_start"]
    assert [(e["start_day"], e["end_day"], e["product_key"]) for e in starts if e["start_day"] == 10] == [
        (10, 16, "a"),
        (10, 16, "b"),
    ]
    assert all(e["expected_classification"] == "promotion_effect" for e in starts)
    members = {plan.population.agent_ids[i] for i in promo}
    assert set(starts[0]["agents"]) == members and starts == [
        e for e in plan.truth["scenario"] if e["mechanism"] == "promotion_start"
    ]
    regions = sorted(set(plan.population.regions))
    card = {"product_key": "a", "direction": "down", "regions": regions, "start_day": 10, "end_day": 10}
    card["agents"] = sorted(members)[:3]
    assert attribute(card, plan.truth["baseline"]) == "promotion_effect"


def test_contaminated_records_in_the_truth_are_the_records_the_artefact_corrupts() -> None:
    """Regression: contaminated records were planted in the observations but missing from the truth, so a card on a
    unit error was scored as unexplained."""
    from xray.modules.simulation.artifacts import observation_model
    from xray.modules.simulation.mechanisms import EvaluationMechanisms

    population = PopulationSpec(
        owners=12, branches_per_owner=[1, 2], regions=["r1", "r2"], strategy_mix={"partial_adjustment": 1.0}
    )
    spec = make_spec(population=population)
    plan = make_plan(spec, mechanisms=EvaluationMechanisms(contaminated_rate=0.01), params=FLAT)
    factor = observation_model(plan).factor
    assert set(np.unique(factor)) == {0.001, 1.0, 1000.0}  # no mismatch planted: unit errors only
    ids, products = plan.population.agent_ids, spec.products
    corrupted = {(int(t), ids[i], products[k]) for t, i, k in zip(*np.nonzero(factor != 1.0), strict=True)}
    events = [e for e in plan.truth["baseline"] if e["mechanism"] == "contaminated_records"]
    named = {(e["start_day"], a, e["product_key"]) for e in events for a in e["agents"]}
    assert named == corrupted and len(events) == len({(e["start_day"], e["product_key"]) for e in events})
    assert events == [e for e in plan.truth["scenario"] if e["mechanism"] == "contaminated_records"]
    for e in events:
        assert e["expected_classification"] == "data_quality"
        assert e["end_day"] == min(spec.horizon_days - 1, e["start_day"] + 7)
        owner_of = dict(zip(plan.population.agent_ids, plan.population.owner_ids, strict=True))
        assert e["owners"] == sorted({owner_of[a] for a in e["agents"]})
    # the jump on the day and the return on the next are both attributed to the error
    regions = sorted(set(plan.population.regions))
    e = events[0]
    for day in (e["start_day"], e["start_day"] + 1):
        card = {"product_key": e["product_key"], "direction": "up", "regions": regions, "start_day": day}
        card |= {"end_day": day, "agents": e["agents"][:1]}
        assert attribute(card, plan.truth["baseline"]) == "data_quality"


def test_component_streams_are_distinct_even_with_a_shared_prefix() -> None:
    from xray.modules.simulation import seeds

    a = seeds.run_stream(7, "missing").random(8)
    b = seeds.run_stream(7, "missing_sparse").random(8)
    assert not np.allclose(a, b)
    names = seeds.RUN_COMPONENTS + seeds.REPLICATE_COMPONENTS
    assert len({seeds._key(n) for n in names}) == len(names)

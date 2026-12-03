"""The vectorised market engine (directive 04, market_digital_twin). State is arrays over variants x agents x
products (S x N x K), stepped once per day. No agent objects and no per-agent Python loop: every agent decides
simultaneously from the previous day's state, so iteration order cannot matter.

Daily schedule (fixed):
   1 external factors   USD/UZS, general price level (cost and demand bases), fuel and transport index
   2 wholesale          domestic wholesale index (jump process + seasonality + drift), import component in UZS
   3 costs              C = procurement + distribution + operating (each external factor enters exactly one term)
   4 inventory          yesterday's orders arrive, limited by the replenishment capacity (offered supply)
   5 demand             expected demand at reference prices -> target inventory
   6 pricing policy     log P* = log C(seen with the agent's lag) + log(1 + markup + scarcity) + idiosyncratic noise;
                        central chains price at the head office's target; coordination episodes raise the target
   7 adjustment         log P = log P_prev + lambda (asymmetric) x (log P* - log P_prev), applied only when the
                        move exceeds the menu-cost threshold; followers copy the leader's change after their lag;
                        a coordination episode starts with the same simultaneous move by every participant;
                        promotions discount the shelf price
   8 allocation         constant-elasticity (or logit) demand at shelf prices; sales = min(demand, inventory)
   9 inventory/finance  inventory falls by sales; orders restore the target (arrive tomorrow)
  10 persist            daily aggregates for every replicate; agent-level traces for observation replicates
  11 detectors          run by the evaluation pipeline over the persisted observations after the run (a detector
                        result for day d uses only observations up to d, so running after the loop is equivalent)
  12 truth              the planned mechanisms' truth events are written with the run (plan.py)

Prices and quantities are never negative: prices are exponentials of finite logs, quantities are clipped at zero, and
the checks returned with every replicate assert it."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from xray.modules.simulation.plan import RunPlan
from xray.modules.simulation.seeds import replicate_stream

ENGINE_VERSION = "sim-engine.3"  # 3: region cost level (location_dispersion_sd; at 0 identical to 2); 2: random-stream keys from sha256 of the whole component name

PD_FIELDS = (
    "n_active",
    "price_mean",
    "price_wavg",
    "price_p10",
    "price_p50",
    "price_p90",
    "sales",
    "demand",
    "lost_sales",
    "expenditure",
    "cost_mean",
    "inventory",
    "price_changes",
    "promo_agents",
    "regular_mean",
    # cost components (so'm per unit, mean over active agents; they sum to cost_mean)
    "cost_procurement",
    "cost_distribution",
    "cost_operating",
)
RD_FIELDS = ("n_active", "price_mean", "sales", "demand", "expenditure")
IMPACT_FIELDS = (
    "n_paired",
    "q_ref",
    "fixed_basket_diff",
    "exp_baseline",
    "exp_scenario",
    "q_baseline",
    "q_scenario",
    "dcs",
)
FACTOR_FIELDS = ("usd_uzs", "price_level_cost", "price_level_demand", "fuel_index")

Progress = Callable[[int, int], None]  # (replicate, day)


@dataclass
class AgentTrace:
    price: np.ndarray  # (T, S, N, K) float32 shelf price
    sales: np.ndarray  # (T, S, N, K) float32
    active: np.ndarray  # (T, S, N) bool
    promo: np.ndarray  # (T, N) bool
    regular: np.ndarray | None = None  # full-state extras (tests): (T, S, N, K)
    inventory: np.ndarray | None = None
    arrivals: np.ndarray | None = None
    cost: np.ndarray | None = None
    demand: np.ndarray | None = None


@dataclass
class ReplicateOutput:
    replicate: int
    product_day: np.ndarray  # (S, K, T, len(PD_FIELDS))
    region_day: np.ndarray  # (S, K, Rg, T, len(RD_FIELDS))
    impact: np.ndarray | None  # (K, Rg, T, len(IMPACT_FIELDS)) when a baseline is paired
    factors: np.ndarray  # (S, T, len(FACTOR_FIELDS))
    wholesale: np.ndarray  # (S, K, T) wholesale index
    trace: AgentTrace | None
    checks: dict[str, float]


def external_paths(plan: RunPlan, replicate: int) -> dict[str, np.ndarray]:
    """Baseline external paths of one replicate (shared by every variant: common random numbers)."""
    p, spec = plan.params, plan.spec
    t_count, k_count = plan.T, plan.K
    seed = spec.seed
    days = np.arange(t_count)

    def walk(component: str, drift: float, sd: float) -> np.ndarray:
        z = replicate_stream(seed, replicate, component).standard_normal(t_count)
        steps = drift + sd * z
        steps[0] = 0.0
        return np.exp(np.cumsum(steps))

    fx = p["fx_initial_level"] * walk(
        "fx", math.log1p(p["fx_drift_annual_pct"] / 100.0) / 365.0, p["fx_vol_daily_pct"] / 100.0
    )
    fuel = walk("fuel", 0.0, p["fuel_vol_daily_pct"] / 100.0)
    imp = walk("import", 0.0, p["import_price_vol_daily_pct"] / 100.0)
    rng_w = replicate_stream(seed, replicate, "wholesale")
    happens = rng_w.random((t_count, k_count)) < p["wholesale_change_prob_daily"]
    sizes = rng_w.standard_normal((t_count, k_count)) * (p["wholesale_change_sd_pct"] / 100.0)
    steps = np.where(happens, sizes, 0.0)
    steps[0] = 0.0
    x = np.cumsum(steps, axis=0)
    doy = np.array([(spec.start_date + timedelta(days=int(d))).timetuple().tm_yday for d in days])
    amp = p["seasonal_amplitude_pct"] / 100.0
    season = amp * np.sin(2 * math.pi * (doy - p["seasonal_peak_day_of_year"]) / 365.25 + math.pi / 2)
    season = season - season[0]
    general = np.exp(days * math.log1p(p["inflation_annual_pct"] / 100.0) / 365.0)
    domestic = general[:, None] * np.exp(x + season[:, None])  # (T, K)
    return {"fx": fx, "fuel": fuel, "import": imp, "general": general, "domestic": domestic}


def simulate_replicate(
    plan: RunPlan,
    replicate: int,
    *,
    trace: bool = False,
    full_state: bool = False,
    progress: Progress | None = None,
) -> ReplicateOutput:
    spec, p, pop, paths, mech = plan.spec, plan.params, plan.population, plan.paths, plan.plan
    t_count, k_count, n, s_count = plan.T, plan.K, pop.n, len(plan.variants)
    rg = len(pop.regions)
    ext = external_paths(plan, replicate)
    rng_price = replicate_stream(spec.seed, replicate, "pricing")
    rng_demand = replicate_stream(spec.seed, replicate, "demand")

    # ---- constants
    markup0 = spec.pricing.markup
    sp, sd, so = p["cost_share_procurement"], p["cost_share_distribution"], p["cost_share_operating"]
    levels = np.array([plan.params.price_level(k) for k in spec.products])
    c_scale = levels / (1.0 + markup0)  # (K,) cost scale so the mean initial price is the level
    markup = markup0 * pop.markup_mult  # (N, K)
    lam_i = np.clip(spec.pricing.adjustment_speed * pop.lam_mult, 1e-6, 1.0)  # (N,)
    asym = spec.pricing.asymmetry
    threshold = math.log1p(spec.pricing.menu_cost_threshold_pct / 100.0)
    eps = spec.demand.elasticity
    logit = spec.demand.model == "logit"
    beta = p["logit_price_sensitivity"]
    sig_idio = p["idiosyncratic_price_sd_pct"] / 100.0
    sig_d = p["demand_noise_sd"]
    kappa = p["scarcity_markup_coef"]
    cover = p["inventory_cover_days"]
    capacity = p["replenishment_capacity"]
    m_share = p["import_share"]
    tau0 = p["tariff_rate_pct"] / 100.0
    fx0 = p["fx_initial_level"]
    lags = pop.lag
    ring_len = int(lags.max()) + 1
    onehot = np.zeros((n, rg))
    onehot[np.arange(n), pop.region_idx] = 1.0
    chains = pop.chains()
    chain_order = np.concatenate(chains) if chains else np.zeros(0, dtype=int)
    chain_starts = np.cumsum([0] + [len(c) for c in chains[:-1]]) if chains else np.zeros(0, dtype=int)
    chain_sizes = np.array([len(c) for c in chains], dtype=float)
    promo_on = mech.promo_on if mech.promo_on is not None else np.zeros((t_count, n), dtype=bool)
    shelf_factor = 1.0 - mech.promo_discount * promo_on  # (T, N)
    # per-agent cost multipliers: the region's cost level (location_dispersion_sd), times idiosyncratic jumps
    idio = np.repeat(pop.location_mult[:, None], k_count, axis=1)
    jumps = list(mech.jumps)
    jump_pos = 0
    leader_log = np.zeros((t_count, s_count, k_count)) if mech.leader is not None else None

    # ---- initial state (steady state at day-0 conditions)
    base_q = p["base_demand_per_agent"] * pop.demand_weight  # (N, K)
    cost0 = c_scale[None, :] * (sp * pop.proc_mult + sd + so) * idio  # (N, K), at the region's cost level
    p_init = cost0 * (1.0 + markup)
    for (
        members
    ) in chains:  # a central chain prices uniformly: its branches start at the chain's price (the steady
        # state of the averaged log target), the geometric mean of their own; they differ only by their regions' cost
        # levels, so with location_dispersion_sd 0 they are equal and nothing changes
        if np.ptp(p_init[members], axis=0).any():
            p_init[members] = np.exp(np.log(p_init[members]).mean(axis=0))
    reg = np.broadcast_to(p_init, (s_count, n, k_count)).copy()
    p_ref = reg.copy()  # demand reference prices (entrants get theirs at entry)
    q0w = np.broadcast_to(base_q, (s_count, n, k_count)).copy()
    inventory = cover * q0w
    order = np.zeros((s_count, n, k_count))
    ring = np.broadcast_to(cost0, (ring_len, s_count, n, k_count)).copy()
    active = (paths.active_from <= 0) & (paths.active_to > 0)
    q0w *= active[:, :, None]
    inventory *= active[:, :, None]

    # ---- outputs
    pdays = np.zeros((s_count, k_count, t_count, len(PD_FIELDS)))
    rdays = np.zeros((s_count, k_count, rg, t_count, len(RD_FIELDS)))
    impact = np.zeros((k_count, rg, t_count, len(IMPACT_FIELDS))) if s_count == 2 else None
    factors = np.zeros((s_count, t_count, len(FACTOR_FIELDS)))
    wholesale = np.zeros((s_count, k_count, t_count))
    tr: AgentTrace | None = None
    if trace:
        shape = (t_count, s_count, n, k_count)
        tr = AgentTrace(
            price=np.zeros(shape, dtype=np.float32),
            sales=np.zeros(shape, dtype=np.float32),
            active=np.zeros((t_count, s_count, n), dtype=bool),
            promo=promo_on.copy(),
        )
        if full_state:
            tr.regular = np.zeros(shape)
            tr.inventory = np.zeros(shape)
            tr.arrivals = np.zeros(shape)
            tr.cost = np.zeros(shape)
            tr.demand = np.zeros(shape)
    min_price, min_qty, min_inv, max_resid = math.inf, math.inf, math.inf, 0.0
    changes_total = np.zeros(s_count)
    agent_days = np.zeros(s_count)

    for t in range(t_count):
        # 1 external factors
        fx = ext["fx"][t] * paths.fx_mult[:, t]
        fx = np.where(np.isnan(paths.fx_abs[:, t]), fx, paths.fx_abs[:, t])  # (S,)
        g_cost = ext["general"][t] * np.exp(paths.infl_cost[:, t])
        g_dem = ext["general"][t] * np.exp(paths.infl_demand[:, t])
        fuel = ext["fuel"][t] * paths.fuel_mult[:, t]
        # 2 wholesale
        domestic = ext["domestic"][t][None, :] * paths.wholesale_mult[:, :, t]  # (S, K)
        imp = (
            (fx / fx0)[:, None]
            * ext["import"][t]
            * paths.import_mult[:, :, t]
            * (1.0 + tau0 + paths.tariff_add[:, :, t] / 100.0)
            / (1.0 + tau0)
        )
        w_index = (1.0 - m_share) * domestic + m_share * imp  # (S, K)
        # 3 costs
        while jump_pos < len(jumps) and jumps[jump_pos][0] <= t:
            _, ji, jk, pct = jumps[jump_pos]
            idio[ji, jk] *= 1.0 + pct / 100.0
            jump_pos += 1
        cost = (
            c_scale[None, None, :]
            * (
                sp * w_index[:, None, :] * pop.proc_mult[None]
                + sd * fuel[:, None, None]
                + so * g_cost[:, None, None]
            )
            * idio[None]
        )
        ring[t % ring_len] = cost
        # structural changes (entry and exit) take effect at the start of the day
        new_active = (paths.active_from <= t) & (paths.active_to > t)
        if t > 0 and not np.array_equal(new_active, active):
            _restructure(new_active, active, q0w, base_q, onehot, reg, p_ref, inventory, cover, g_dem)
        active = new_active
        act3 = active[:, :, None]
        # 4 inventory: yesterday's orders arrive within the replenishment capacity
        cap = capacity * q0w * paths.supply_mult[:, :, t][:, None, :]
        arrivals = np.minimum(order, cap) * act3
        inv_before = inventory
        inventory = inventory + arrivals
        # 5 expected demand at reference prices
        dem_idx = paths.demand_mult[:, :, t][:, None, :] * np.transpose(
            paths.local_mult[:, :, pop.region_idx, t], (0, 2, 1)
        )
        expected = q0w * dem_idx
        target_inv = cover * expected
        # 6 pricing policy
        seen = ring[(t - lags) % ring_len, :, np.arange(n), :]  # (N, S, K)
        seen = np.transpose(seen, (1, 0, 2))
        with np.errstate(divide="ignore", invalid="ignore"):
            scarcity = kappa * np.clip(1.0 - np.where(target_inv > 0, inventory / target_inv, 1.0), 0.0, 1.0)
        mu = markup[None] + paths.markup_add[:, t][:, None, None] + scarcity
        z_price = rng_price.standard_normal((n, k_count))
        log_target = np.log(seen) + np.log1p(np.maximum(mu, -0.99)) + sig_idio * z_price[None]
        start_moves: list[tuple[int, np.ndarray, int, float]] = []
        for ep in mech.episodes:
            if ep.start <= t <= ep.end:
                log_target[ep.variant, ep.agents, ep.product] += math.log1p(ep.move_pct / 100.0)
                if t == ep.start:
                    start_moves.append((ep.variant, ep.agents, ep.product, ep.move_pct))
        if len(chain_order):
            sums = np.add.reduceat(log_target[:, chain_order, :], chain_starts, axis=1)
            means = sums / chain_sizes[None, :, None]
            log_target[:, chain_order, :] = np.repeat(means, chain_sizes.astype(int), axis=1)
        # 7 adjustment
        log_prev = np.log(reg)
        gap = log_target - log_prev
        lam_v = np.where(
            np.isnan(paths.lam_abs[:, t])[:, None],
            lam_i[None, :],
            np.clip(paths.lam_abs[:, t][:, None] * pop.lam_mult[None, :], 1e-6, 1.0),
        )  # (S, N)
        lam_eff = np.where(gap > 0, np.minimum(1.0, lam_v[:, :, None] * asym), lam_v[:, :, None])
        step = lam_eff * gap
        moved = np.abs(step) >= threshold
        log_new = np.where(moved, log_prev + step, log_prev)
        if leader_log is not None and mech.followers is not None:
            lag_f = mech.follower_lag
            if t - lag_f - 1 >= 0:
                delta = leader_log[t - lag_f] - leader_log[t - lag_f - 1]  # (S, K)
                copy = np.abs(delta) > 1e-12
                f = mech.followers
                copied = log_prev[:, f, :] + delta[:, None, :]
                log_new[:, f, :] = np.where(copy[:, None, :], copied, log_new[:, f, :])
                moved[:, f, :] = np.where(copy[:, None, :], True, moved[:, f, :])
        for variant, agents, product, pct in start_moves:
            log_new[variant, agents, product] = log_prev[variant, agents, product] + math.log1p(pct / 100.0)
            moved[variant, agents, product] = True
        reg = np.exp(log_new)
        if leader_log is not None and mech.leader is not None:
            leader_log[t] = log_new[:, mech.leader, :]
        shelf = reg * shelf_factor[t][None, :, None]
        # 8 allocation
        rel = shelf / (p_ref * g_dem[:, None, None])
        noise = np.exp(sig_d * rng_demand.standard_normal((n, k_count)) - 0.5 * sig_d * sig_d)[None]
        if logit:
            notional = _logit_demand(shelf, rel, expected, act3, onehot, eps, beta) * noise
        else:
            notional = expected * np.power(rel, eps) * noise
        notional = notional * act3
        sales = np.minimum(notional, inventory)
        # 9 inventory and finance
        inventory = inventory - sales
        order = np.maximum(0.0, target_inv - inventory) * act3
        resid = float(np.max(np.abs(inv_before + arrivals - sales - inventory))) if n else 0.0
        max_resid = max(max_resid, resid)
        # 10 persist
        act_f = act3.astype(float)
        n_act = active.sum(axis=1).astype(float)  # (S,)
        with np.errstate(divide="ignore", invalid="ignore"):
            price_sum = (shelf * act_f).sum(axis=1)  # (S, K)
            sales_sum = sales.sum(axis=1)
            spend = (shelf * sales).sum(axis=1)
            pd = pdays[:, :, t, :]
            pd[:, :, 0] = n_act[:, None]
            pd[:, :, 1] = price_sum / n_act[:, None]
            pd[:, :, 2] = np.where(sales_sum > 0, spend / sales_sum, np.nan)
            pd[:, :, 3:6] = np.moveaxis(_percentiles(shelf, active), 0, -1)
            pd[:, :, 6] = sales_sum
            pd[:, :, 7] = notional.sum(axis=1)
            pd[:, :, 8] = (notional - sales).sum(axis=1)
            pd[:, :, 9] = spend
            pd[:, :, 10] = (cost * act_f).sum(axis=1) / n_act[:, None]
            pd[:, :, 11] = inventory.sum(axis=1)
            pd[:, :, 12] = (moved & act3).sum(axis=1)
            pd[:, :, 13] = (promo_on[t][None, :] & active).sum(axis=1)[:, None]
            pd[:, :, 14] = (reg * act_f).sum(axis=1) / n_act[:, None]
            idio_act = idio[None] * act_f  # (S, N, K)
            idio_mean = idio_act.sum(axis=1) / n_act[:, None]  # (S, K)
            pd[:, :, 15] = (
                c_scale[None, :]
                * sp
                * w_index
                * (pop.proc_mult[None] * idio_act).sum(axis=1)
                / n_act[:, None]
            )
            pd[:, :, 16] = c_scale[None, :] * sd * fuel[:, None] * idio_mean
            pd[:, :, 17] = c_scale[None, :] * so * g_cost[:, None] * idio_mean
            per_region = np.stack(
                [
                    act_f.repeat(k_count, axis=2),
                    shelf * act_f,
                    sales,
                    notional,
                    shelf * sales,
                ],
                axis=-1,
            )  # (S, N, K, F)
            rsum = np.einsum("snkf,nr->skrf", per_region, onehot)
            rsum[..., 1] = np.where(rsum[..., 0] > 0, rsum[..., 1] / rsum[..., 0], np.nan)
            rdays[:, :, :, t, :] = rsum
        if impact is not None:
            paired = (active[0] & active[1]).astype(float)[:, None]  # (N, 1)
            d_price = shelf[1] - shelf[0]
            if logit:
                dcs = np.full((n, k_count), np.nan)
            else:
                with np.errstate(divide="ignore", invalid="ignore"):
                    a_coef = np.where(shelf[1] > 0, notional[1] / np.power(shelf[1], eps), 0.0)
                    if abs(eps + 1.0) < 1e-12:
                        dcs = -a_coef * np.log(shelf[1] / shelf[0])
                    else:
                        dcs = (
                            -a_coef * (np.power(shelf[1], eps + 1) - np.power(shelf[0], eps + 1)) / (eps + 1)
                        )
            parts = (
                np.stack(
                    [
                        np.ones((n, k_count)),
                        sales[0],
                        d_price * sales[0],
                        shelf[0] * sales[0],
                        shelf[1] * sales[1],
                        sales[0],
                        sales[1],
                        np.nan_to_num(dcs),
                    ],
                    axis=-1,
                )
                * paired[:, :, None]
            )
            impact[:, :, t, :] = np.einsum("nkf,nr->krf", parts, onehot)
            if logit:
                impact[:, :, t, 7] = np.nan
        factors[:, t, 0] = fx
        factors[:, t, 1] = g_cost
        factors[:, t, 2] = g_dem
        factors[:, t, 3] = fuel
        wholesale[:, :, t] = w_index
        changes_total += (moved & act3).sum(axis=(1, 2))
        agent_days += n_act * k_count
        if active.any():
            min_price = min(min_price, float(shelf[act3.repeat(k_count, axis=2)].min()))
        min_qty = min(min_qty, float(sales.min()), float(notional.min()))
        min_inv = min(min_inv, float(inventory.min()))
        if tr is not None:
            tr.price[t] = shelf
            tr.sales[t] = sales
            tr.active[t] = active
            if full_state:
                assert tr.regular is not None and tr.inventory is not None and tr.arrivals is not None
                assert tr.cost is not None and tr.demand is not None
                tr.regular[t] = reg
                tr.inventory[t] = inventory
                tr.arrivals[t] = arrivals
                tr.cost[t] = cost
                tr.demand[t] = notional
        if progress is not None and (t % 30 == 29 or t == t_count - 1):
            progress(replicate, t + 1)

    checks = {
        "min_price": min_price,
        "min_quantity": min_qty,
        "min_inventory": min_inv,
        "max_inventory_identity_residual": max_resid,
        **{
            f"price_change_frequency_{v}": float(changes_total[i] / agent_days[i]) if agent_days[i] else 0.0
            for i, v in enumerate(plan.variants)
        },
    }
    if not (min_price > 0 and min_qty >= 0 and min_inv >= -1e-9):
        raise AssertionError(f"negative or zero price/quantity: {checks}")
    return ReplicateOutput(
        replicate=replicate,
        product_day=pdays,
        region_day=rdays,
        impact=impact,
        factors=factors,
        wholesale=wholesale,
        trace=tr,
        checks=checks,
    )


def _percentiles(shelf: np.ndarray, active: np.ndarray) -> np.ndarray:
    """(3, S, K) 10th, 50th and 90th percentile of shelf prices across active agents."""
    if active.all():
        return np.percentile(shelf, [10, 50, 90], axis=1)
    masked = np.where(active[:, :, None], shelf, np.nan)
    out = np.full((3, shelf.shape[0], shelf.shape[2]), np.nan)
    for s in range(shelf.shape[0]):
        if active[s].any():
            out[:, s, :] = np.nanpercentile(masked[s], [10, 50, 90], axis=0)
    return out


def _logit_demand(
    shelf: np.ndarray,
    rel: np.ndarray,
    expected: np.ndarray,
    act3: np.ndarray,
    onehot: np.ndarray,
    eps: float,
    beta: float,
) -> np.ndarray:
    """Regional category demand with constant elasticity at the regional mean price, split by logit shares."""
    act_f = act3.astype(float)
    count = np.einsum("snk,nr->skr", act_f.repeat(shelf.shape[2], axis=2), onehot)  # (S, K, Rg)
    with np.errstate(divide="ignore", invalid="ignore"):
        log_p = np.log(shelf)
        mean_log = np.einsum("snk,nr->skr", log_p * act_f, onehot) / np.maximum(count, 1)
        mean_rel = np.einsum("snk,nr->skr", np.log(rel) * act_f, onehot) / np.maximum(count, 1)
        total = np.einsum("snk,nr->skr", expected * act_f, onehot) * np.exp(eps * mean_rel)
        mean_log_n = np.einsum("skr,nr->snk", mean_log, onehot)
        weight = expected * np.exp(-beta * (log_p - mean_log_n)) * act_f
        denom = np.einsum("snk,nr->skr", weight, onehot)
        share = weight / np.maximum(np.einsum("skr,nr->snk", denom, onehot), 1e-300)
        return share * np.einsum("skr,nr->snk", total, onehot)


def _restructure(
    new_active: np.ndarray,
    old_active: np.ndarray,
    q0w: np.ndarray,
    base_q: np.ndarray,
    onehot: np.ndarray,
    reg: np.ndarray,
    p_ref: np.ndarray,
    inventory: np.ndarray,
    cover: float,
    g_dem: np.ndarray,
) -> None:
    """Entry and exit keep each region's base demand: an exiting agent's customers move to the remaining agents of
    its region (pro rata); an entrant takes the regional average share from the incumbents (business stealing).
    An entrant starts at the regional median regular price with a full target inventory."""
    region_of = onehot.argmax(axis=1)
    for s in range(new_active.shape[0]):
        exits = np.flatnonzero(old_active[s] & ~new_active[s])
        entries = np.flatnonzero(~old_active[s] & new_active[s])
        for i in exits:
            region = region_of[i]
            peers = np.flatnonzero(new_active[s] & (region_of == region))
            if len(peers):
                total = q0w[s, peers].sum(axis=0)
                share = np.where(total > 0, q0w[s, peers] / np.where(total > 0, total, 1.0), 1.0 / len(peers))
                q0w[s, peers] += share * q0w[s, i]
            q0w[s, i] = 0.0
            inventory[s, i] = 0.0
        for i in entries:
            region = region_of[i]
            peers = np.flatnonzero(old_active[s] & new_active[s] & (region_of == region))
            if len(peers):
                total = q0w[s, peers].sum(axis=0)
                entrant_q = total / len(peers)
                q0w[s, peers] *= total / (total + entrant_q)
                q0w[s, i] = entrant_q
                reg[s, i] = np.median(reg[s, peers], axis=0)
            else:
                q0w[s, i] = base_q[i]
            p_ref[s, i] = reg[s, i] / g_dem[s]
            inventory[s, i] = cover * q0w[s, i]

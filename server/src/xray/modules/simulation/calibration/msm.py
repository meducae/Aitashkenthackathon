"""The district price dispersion of one region against the calibrated model.

narx.stat.uz publishes district averages, not store prices. The district cost level (location_dispersion_sd) is
estimated directly from the price level a district shares across categories (targets.district_level): in the model a
region's cost multiplier passes one-for-one into its stores' prices (cost-plus rule), so that moment maps to the
parameter without a simulation; tests/simulation/test_location.py checks the mapping through the engine. Markup and
procurement dispersion stay stated assumptions (STATED_ASSUMPTIONS): no store-level prices in the snapshot identify
them.

The coefficient of variation across districts (targets.district_dispersion) is a check, not a fit: the model runs at
the calibrated parameters on CHECK_REPLICATES independent seeds (one virtual region per observed district, a stated
number of stores per district), and the observed CV is placed against the range the model gives (cv_check). In the
real district averages most of the CV is a persistent category-specific district deviation, which a district cost
level cannot produce; in the model it comes only from store-level dispersion averaged over a district's stores, both
stated assumptions (docs/simulation/CALIBRATION.md)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import numpy as np

from xray.contracts.simulation import PopulationSpec, ScenarioSpecV1
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.parameters import ResolvedParameters, resolve
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import build_population

# Plausible bound for the cost level of the districts of one region, a stated assumption (not estimated): sd 0.15 puts
# the 5th and 95th percentile districts at 0.78 and 1.28 times the region's level, the dearer about 1.6 times the
# cheaper for the same staples. A wider gap between neighbouring districts of one region is one that households and
# traders bridge by buying in the next district, so it does not persist as a cost level. Every region's estimate on
# the narx.stat.uz snapshot of 2026-12-02 lies well inside it (docs/simulation/CALIBRATION.md).
LOCATION_LIMIT = 0.15
STATED_ASSUMPTIONS = ("markup_dispersion_sd", "procurement_dispersion_sd")
CHECK_REPLICATES = 8
HORIZON_DAYS = 84
QUIET_EXTERNAL = {"fx_vol_daily_pct": 0.0, "fuel_vol_daily_pct": 0.0, "import_price_vol_daily_pct": 0.0}


def simulated_dispersion(
    base: ResolvedParameters,
    *,
    regions: int,
    agents_per_region: int,
    seed: int,
) -> float:
    """Median over weeks of the cross-region coefficient of variation of region mean shelf prices, at `base` (external
    factors held still, so the moment is the cross-section)."""
    records = [dict(r) for r in base.records]
    for r in records:
        if r["name"] in QUIET_EXTERNAL:
            r["value"] = QUIET_EXTERNAL[r["name"]]
    params = resolve(records)
    spec = ScenarioSpecV1(
        name="calibration: district dispersion",
        products=["x"],
        start_date=date(2025, 1, 6),
        horizon_days=HORIZON_DAYS,
        population=PopulationSpec(
            owners=regions * agents_per_region,
            branches_per_owner=[1],
            regions=[f"d{i}" for i in range(regions)],
        ),
        seed=seed,
        replicates=1,
    )
    population = build_population(spec, params, None)
    plan = compile_plan(spec, params, None, population, with_baseline=False)
    trace = simulate_replicate(plan, 0, trace=True).trace
    assert trace is not None
    price = trace.price[:, 0, :, 0].astype(float)  # (T, N)
    active = trace.active[:, 0, :]
    region = population.region_idx
    weekly = []
    for w in range(HORIZON_DAYS // 7):
        days = slice(7 * w, 7 * w + 7)
        means = []
        for g in range(regions):
            members = (region == g)[None, :] & active[days]
            if members.any():
                means.append(float(price[days][members].mean()))
        if len(means) >= 3:
            weekly.append(float(np.std(means, ddof=1) / np.mean(means)))
    return float(np.median(weekly)) if weekly else float("nan")


def _limit(field: str, kind: str) -> int:
    for m in PopulationSpec.model_fields[field].metadata:
        if hasattr(m, kind):
            return int(getattr(m, kind))
    raise RuntimeError(f"PopulationSpec.{field} has no {kind}")


MAX_REGIONS = _limit("regions", "max_length")  # the contract's limits, read rather than copied
MAX_OWNERS = _limit("owners", "le")
MIN_REGIONS = 3


def population_size(districts: int, agents_per_district: int) -> tuple[int, int]:
    """Virtual regions and agents per region for the dispersion check, inside PopulationSpec's limits by
    construction: one virtual region per observed district up to MAX_REGIONS, and at most MAX_OWNERS agents."""
    regions = min(max(MIN_REGIONS, districts), MAX_REGIONS)
    return regions, max(1, min(agents_per_district, MAX_OWNERS // regions))


def cv_check(
    base: ResolvedParameters,
    target: float,
    se: float,
    *,
    regions: int,
    agents_per_region: int,
    seed: int,
    replicates: int = CHECK_REPLICATES,
    check: Callable[[], None] | None = None,
    category_district_sd: float | None = None,
    level_sd: float | None = None,
) -> dict[str, Any]:
    """The model's CV across `regions` virtual districts at the calibrated parameters on `replicates` independent
    seeds, and where the observed CV (target +- 1.96 se) lies against the range they give: within, above or below.
    Outside it, the note says so with the setting. Above it, the note adds the reason only where the observed
    decomposition shows one (targets.level_components on the same rows): the category-specific district deviations
    (category_district_sd) when they are the larger part, else a common district level (level_sd) above the model's."""
    moments = []
    for r in range(replicates):
        if check is not None:
            check()
        moments.append(
            simulated_dispersion(base, regions=regions, agents_per_region=agents_per_region, seed=seed + r)
        )
    finite = [m for m in moments if np.isfinite(m)]
    if not finite:
        return {
            "model_cv": None,
            "position": "unknown",
            "note_uz": "Modelda tumanlar bo‘yicha CV hisoblanmadi",
        }
    lo, hi = min(finite), max(finite)
    bound = 1.96 * se
    position = "above" if target - bound > hi else "below" if target + bound < lo else "within"
    note = None
    if position != "within":
        setting = (
            f"tuman xarajat darajasi sd {base['location_dispersion_sd']:.3f}, ustama sd "
            f"{base['markup_dispersion_sd']:g}, xarid sd {base['procurement_dispersion_sd']:g}, tumanga "
            f"{agents_per_region} ta savdo nuqtasi; {len(finite)} ta mustaqil seed"
        )
        note = (
            f"Modeldagi tumanlar bo‘yicha CV {lo:.4f}–{hi:.4f} ({setting}), kuzatilgan {target:.4f} ± {se:.4f} — "
            f"{'yuqori' if position == 'above' else 'past'}."
        )
        if position == "below":
            note += (
                " Modeldagi do‘kon darajasidagi tarqoqlik farazlari (ustama va xarid shartlari) kuzatilgan farq uchun "
                "katta bo‘lishi mumkin."
            )
        elif category_district_sd is not None and level_sd is not None and category_district_sd >= level_sd:
            note += (
                f" Kuzatilgan farqning asosiy qismi tumanlarning toifaga xos doimiy og‘ishlari (sd "
                f"{category_district_sd:.3f}; umumiy tuman darajasi sd {level_sd:.3f}): ular toifalar bo‘yicha birga "
                "o‘zgarmaydi, shuning uchun tuman xarajat darajasi emas. Modelda bunday og‘ish faqat do‘konlar ustamasi "
                "va xarid shartlari tarqoqligining tuman o‘rtachasidagi savdo nuqtalari bo‘yicha o‘rtachasidan keladi; "
                "bu ikki parametr va savdo nuqtalari soni ssenariy farazi bo‘lib qoladi."
            )
        elif level_sd is not None and level_sd > base["location_dispersion_sd"]:
            note += (
                f" Kuzatilgan tumanlarning umumiy narx darajasi farqi (sd {level_sd:.3f}) modeldagi tuman xarajat "
                f"darajasidan (sd {base['location_dispersion_sd']:.3f}) katta."
            )
    return {
        "model_cv": {
            "mean": float(np.mean(finite)),
            "lo": float(lo),
            "hi": float(hi),
            "replicates": len(finite),
        },
        "position": position,
        "note_uz": note,
    }


def beyond_limit_note(value: float, lo: float, hi: float) -> str:
    return (
        f"Tumanlar xarajat darajasi bahosi {value:.3f} (95 % oraliq {lo:.3f}–{hi:.3f}) ishonchli chegaradan "
        f"({LOCATION_LIMIT:g}) yuqori: qiymat saqlanmadi, parametr ssenariy farazi bo‘lib qoladi."
    )

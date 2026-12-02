"""Scenario validation (POST /simulation/scenarios/{id}/validate): units, channels, double counting, ranges, size,
and the list of every value that is an assumption. A scenario with any error is never run."""

from __future__ import annotations

from typing import Any

from xray.contracts.simulation import ScenarioSpecV1, ShockSpec, ValidationIssue, ValidationReport
from xray.modules.simulation.mechanisms import STRATEGIES, EvaluationMechanisms
from xray.modules.simulation.parameters import ResolvedParameters
from xray.modules.simulation.units import RULES, causal_graph, value_range

MAX_CELLS = 60_000_000  # agents x products x days of one variant (memory and artefact bound)
# agents x products x days x replicates x 2 variants of one run (compute bound): 300 x 30 x 730 allows 114 replicates
MAX_RUN_CELL_DAYS = 1_500_000_000
VIRTUAL_REGION = "virtual_1"


def scenario_regions(spec: ScenarioSpecV1) -> list[str]:
    return list(spec.regions or spec.population.regions or [VIRTUAL_REGION])


def max_agents(spec: ScenarioSpecV1) -> int:
    branches = max(spec.population.branches_per_owner)
    entrants = sum(int(s.value or 0) for s in spec.shocks if s.target == "competitor_entry")
    return spec.population.owners * branches + entrants


def _issue(path: str, code: str, message: str, severity: str = "error") -> ValidationIssue:
    return ValidationIssue(path=path, code=code, message_uz=message, severity=severity)  # type: ignore[arg-type]


def _window(shock: ShockSpec, horizon: int) -> tuple[int, int]:
    end = shock.end_day if shock.end_day is not None else horizon - 1
    return shock.start_day, min(end, horizon - 1)


def _overlap(a: list[str], b: list[str]) -> bool:
    return not a or not b or bool(set(a) & set(b))


def validate_spec(
    spec: ScenarioSpecV1,
    params: ResolvedParameters,
    mechanisms: EvaluationMechanisms | None = None,
) -> ValidationReport:
    issues: list[ValidationIssue] = []
    horizon = spec.horizon_days
    products = set(spec.products)
    regions = scenario_regions(spec)

    if len(products) != len(spec.products):
        issues.append(_issue("products", "duplicate_product", "Mahsulotlar ro‘yxatida takror bor."))
    if spec.population.regions and spec.regions and set(spec.population.regions) - set(spec.regions):
        issues.append(
            _issue(
                "population.regions",
                "unknown_region",
                "Aholi hududlari ssenariy hududlari ichida bo‘lishi kerak.",
            )
        )
    if spec.demand.elasticity == 0.0:
        issues.append(
            _issue(
                "demand.elasticity",
                "zero_elasticity",
                "Talab elastikligi 0 bo‘la olmaydi: muhim tovarlar uchun ham nol elastiklik faraz qilinmaydi.",
            )
        )
    mix = spec.population.strategy_mix
    unknown = sorted(set(mix) - set(STRATEGIES))
    if unknown:
        issues.append(
            _issue(
                "population.strategy_mix",
                "unknown_strategy",
                f"Noma’lum narx strategiyasi: {', '.join(unknown)}. Ruxsat: {', '.join(STRATEGIES)}.",
            )
        )
    if any(v < 0 for v in mix.values()) or sum(mix.values()) <= 0:
        issues.append(
            _issue(
                "population.strategy_mix",
                "invalid_mix",
                "Strategiya ulushlari manfiy bo‘lmasligi va yig‘indisi musbat bo‘lishi kerak.",
            )
        )
    if any(b < 1 for b in spec.population.branches_per_owner):
        issues.append(
            _issue(
                "population.branches_per_owner",
                "invalid_branches",
                "Har bir egada kamida bitta filial bo‘lishi kerak.",
            )
        )

    for i, shock in enumerate(spec.shocks):
        issues.extend(_validate_shock(f"shocks[{i}]", shock, horizon, products, regions, spec))

    # Double counting: the same factor may not be applied twice to the same products, regions and days.
    for i, a in enumerate(spec.shocks):
        for j in range(i + 1, len(spec.shocks)):
            b = spec.shocks[j]
            if a.target != b.target or a.target in ("competitor_entry", "competitor_exit"):
                continue
            (a0, a1), (b0, b1) = _window(a, horizon), _window(b, horizon)
            if (
                a0 <= b1
                and b0 <= a1
                and _overlap(a.product_keys, b.product_keys)
                and _overlap(a.regions, b.regions)
            ):
                issues.append(
                    _issue(
                        f"shocks[{j}]",
                        "double_counting",
                        f"«{a.target}» omili shocks[{i}] bilan bir xil davr, mahsulot va hududda ikki marta "
                        "qo‘llanmoqda. Bitta zarbani bitta kanal orqali bir marta bering.",
                    )
                )

    exits = sum(int(s.value or 0) for s in spec.shocks if s.target == "competitor_exit")
    if exits and exits >= spec.population.owners * min(spec.population.branches_per_owner):
        issues.append(
            _issue(
                "shocks",
                "exit_exceeds_population",
                "Yopiladigan agentlar soni aholidan ko‘p yoki teng: bozorda kamida bitta agent qolishi kerak.",
            )
        )

    for i, test in enumerate(spec.coordination_tests):
        path = f"coordination_tests[{i}]"
        if test.product_key not in products:
            issues.append(_issue(path, "unknown_product", f"Mahsulot ssenariyda yo‘q: {test.product_key}."))
        if test.owners > spec.population.owners:
            issues.append(_issue(path, "too_many_owners", "Kelishuv sinovidagi egalar soni aholidan ko‘p."))
        if test.start_day >= horizon:
            issues.append(_issue(path, "start_after_horizon", "Boshlanish kuni gorizontdan keyin."))

    if mechanisms is not None:
        mismatch = mechanisms.product_mismatch
        if mismatch is not None:
            if mismatch.product_key is not None and mismatch.product_key not in products:
                issues.append(
                    _issue(
                        "evaluation.product_mismatch",
                        "unknown_product",
                        f"Mahsulot ssenariyda yo‘q: {mismatch.product_key}.",
                    )
                )
            if mismatch.day >= horizon:
                issues.append(
                    _issue(
                        "evaluation.product_mismatch",
                        "start_after_horizon",
                        "Mahsulot almashuvi kuni gorizontdan keyin.",
                    )
                )
        if mechanisms.promotion is not None and "promotional" not in mix:
            issues.append(
                _issue(
                    "evaluation.promotion",
                    "unused_mechanism",
                    "Aksiya sozlamasi berilgan, lekin strategy_mix da «promotional» yo‘q.",
                    "warning",
                )
            )

    cells = max_agents(spec) * len(spec.products) * horizon
    if cells > MAX_CELLS:
        issues.append(
            _issue(
                "population",
                "too_large",
                f"agentlar × mahsulotlar × kunlar = {cells:,} > {MAX_CELLS:,}. Ssenariyni kichraytiring.",
            )
        )
    elif cells * spec.replicates * 2 > MAX_RUN_CELL_DAYS:
        issues.append(
            _issue(
                "replicates",
                "too_large",
                f"agentlar × mahsulotlar × kunlar × replikatsiyalar × 2 = {cells * spec.replicates * 2:,} > "
                f"{MAX_RUN_CELL_DAYS:,}. Replikatsiyalarni kamaytiring.",
            )
        )

    return ValidationReport(
        valid=not any(i.severity == "error" for i in issues),
        issues=issues,
        causal_graph=causal_graph(),
        assumptions=spec_assumptions(spec, params),
    )


def _validate_shock(
    path: str,
    shock: ShockSpec,
    horizon: int,
    products: set[str],
    regions: list[str],
    spec: ScenarioSpecV1,
) -> list[ValidationIssue]:
    rule = RULES[shock.target]
    issues: list[ValidationIssue] = []
    if shock.unit not in rule.units and not (shock.unit == "trajectory" and _has_trajectory(shock.target)):
        allowed = ", ".join(sorted(rule.units))
        issues.append(
            _issue(
                f"{path}.unit",
                "ambiguous_unit",
                f"«{shock.target}» uchun «{shock.unit}» birligi aniqlanmagan. Ruxsat etilgan birliklar: {allowed}.",
            )
        )
        return issues
    if shock.channel is None and rule.channel_required:
        issues.append(
            _issue(
                f"{path}.channel",
                "channel_required",
                f"«{shock.target}» modelga qaysi kanal orqali kirishi aniq aytilishi kerak: "
                f"{' yoki '.join(rule.channels)}.",
            )
        )
    if shock.channel is not None and shock.channel not in rule.channels:
        issues.append(
            _issue(
                f"{path}.channel",
                "channel_not_allowed",
                f"«{shock.target}» faqat {', '.join(rule.channels)} kanali orqali kiradi (sabab grafi). "
                "Boshqa kanal orqali berish zarbani ikki marta qo‘llaydi.",
            )
        )
    if shock.start_day >= horizon:
        issues.append(
            _issue(f"{path}.start_day", "start_after_horizon", "Boshlanish kuni gorizontdan keyin.")
        )
    if shock.end_day is not None and shock.end_day < shock.start_day:
        issues.append(_issue(f"{path}.end_day", "end_before_start", "Tugash kuni boshlanishdan oldin."))
    lo, hi = value_range(shock.target, shock.unit)
    values = (
        [p.value for p in shock.trajectory] if shock.unit == "trajectory" else [float(shock.value or 0.0)]
    )
    if any(not (lo <= v <= hi) for v in values):
        issues.append(
            _issue(
                f"{path}.value",
                "out_of_range",
                f"Qiymat [{lo:g}; {hi:g}] oralig‘idan tashqarida ({rule.units.get(shock.unit, shock.unit)}).",
            )
        )
    if shock.unit == "count" and shock.value is not None and float(shock.value) != int(shock.value):
        issues.append(_issue(f"{path}.value", "not_integer", "Soni butun bo‘lishi kerak."))
    if shock.unit == "trajectory":
        days = [p.day for p in shock.trajectory]
        if days != sorted(set(days)):
            issues.append(
                _issue(
                    f"{path}.trajectory",
                    "unsorted_trajectory",
                    "Yo‘l nuqtalari kunlar bo‘yicha o‘sish tartibida va takrorsiz bo‘lishi kerak.",
                )
            )
        if days and days[-1] >= horizon:
            issues.append(
                _issue(f"{path}.trajectory", "start_after_horizon", "Yo‘l nuqtasi gorizontdan keyin.")
            )
    if shock.product_keys:
        if not rule.product_scoped:
            issues.append(
                _issue(
                    f"{path}.product_keys",
                    "not_product_scoped",
                    f"«{shock.target}» butun bozorga ta’sir qiladi; mahsulot bo‘yicha cheklab bo‘lmaydi.",
                )
            )
        unknown = sorted(set(shock.product_keys) - products)
        if unknown:
            issues.append(
                _issue(
                    f"{path}.product_keys",
                    "unknown_product",
                    f"Mahsulot ssenariyda yo‘q: {', '.join(unknown)}.",
                )
            )
    if shock.regions:
        if not rule.region_scoped:
            issues.append(
                _issue(
                    f"{path}.regions",
                    "not_region_scoped",
                    f"«{shock.target}» hudud bo‘yicha cheklanmaydi.",
                )
            )
        unknown = sorted(set(shock.regions) - set(regions))
        if unknown:
            issues.append(
                _issue(f"{path}.regions", "unknown_region", f"Hudud ssenariyda yo‘q: {', '.join(unknown)}.")
            )
    del spec
    return issues


def _has_trajectory(target: str) -> bool:
    return "trajectory" in RULES[target].units


def spec_assumptions(spec: ScenarioSpecV1, params: ResolvedParameters) -> list[dict[str, Any]]:
    """Every value the run depends on that no observation supports, with its value."""
    out: list[dict[str, Any]] = [
        {
            "name": "demand.elasticity",
            "value": spec.demand.elasticity,
            "unit": "elastiklik",
            "identifiability": "estimated_from_data" if spec.demand.elasticity_ref else "scenario_assumption",
        },
        {
            "name": "demand.model",
            "value": spec.demand.model,
            "unit": None,
            "identifiability": "scenario_assumption",
        },
        {
            "name": "pricing.adjustment_speed",
            "value": spec.pricing.adjustment_speed,
            "unit": "λ",
            "identifiability": "scenario_assumption",
        },
        {
            "name": "pricing.menu_cost_threshold_pct",
            "value": spec.pricing.menu_cost_threshold_pct,
            "unit": "%",
            "identifiability": "scenario_assumption",
        },
        {
            "name": "pricing.asymmetry",
            "value": spec.pricing.asymmetry,
            "unit": "×",
            "identifiability": "scenario_assumption",
        },
        {
            "name": "pricing.markup",
            "value": spec.pricing.markup,
            "unit": "ulush",
            "identifiability": "scenario_assumption",
        },
        {
            "name": "daily_price_change_frequency",
            "value": None,
            "unit": "ulush",
            "identifiability": "scenario_assumption",
            "note": "Sotuvchining kunlik narx o‘zgarish chastotasi kunlik sotuvchi darajasidagi ma’lumot bilan "
            "tasdiqlanmagan: u ssenariy farazlaridan kelib chiqadi.",
        },
    ]
    out.extend(params.assumptions())
    return out

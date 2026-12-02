"""Shock targets: the units each one accepts, what a value means, and the single channel through which it enters.

This table is the causal dependency graph of the scenario layer. Every external factor enters the model through
exactly one channel, so a shock is never applied twice:

  usd_uzs         -> fx_pass_through : import component of the procurement cost (UZS = USD import price x rate).
                                       Not applied to distribution or operating costs, nor to the domestic wholesale
                                       index, because the rate is already inside the import component.
  import_cost     -> costs           : USD import price index (import component of procurement only)
  tax_tariff      -> costs           : ad valorem tariff on the import component
  wholesale_price -> wholesale       : domestic wholesale price index (domestic component of procurement)
  fuel_transport  -> costs           : distribution cost component
  inflation       -> costs | demand  : costs = operating cost component; demand = the nominal reference price of
                                       demand (household incomes). The author must name one; never both.
  offered_supply  -> supply          : replenishment capacity (inventory inflow)
  seasonal_demand -> demand          : product demand multiplier
  local_demand    -> demand          : product x region demand multiplier
  competitor_entry, competitor_exit -> structure : agents activated or deactivated (count)
  pricing_behavior -> behavior       : adjustment speed (absolute) or markup (percentage points)

Units are never ambiguous: each (target, unit) pair below has one documented meaning. A trajectory's values use the
target's base unit stated in TRAJECTORY_UNIT and are interpolated linearly between the given days."""

from __future__ import annotations

from dataclasses import dataclass

CHANNEL_TARGETS = {
    "fx_pass_through": "procurement.import_component",
    "costs": "unit_cost",
    "wholesale": "procurement.domestic_component",
    "supply": "inventory.replenishment_capacity",
    "demand": "demand",
    "structure": "population.active_agents",
    "behavior": "pricing_policy",
}


@dataclass(frozen=True)
class TargetRule:
    channels: tuple[str, ...]  # allowed channels; the first is the default when the author omits it
    units: dict[str, str]  # unit -> meaning (Uzbek, shown in the validation report)
    enters: str  # model component, for the causal graph
    channel_required: bool = False
    product_scoped: bool = True
    region_scoped: bool = False


PCT = "foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda"
TRAJ_PCT = "kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli"

RULES: dict[str, TargetRule] = {
    "usd_uzs": TargetRule(
        channels=("fx_pass_through",),
        units={
            "percent_change": PCT,
            "absolute": "kurs darajasi, so‘m/USD (faol davrda bazaviy yo‘l o‘rniga)",
            "trajectory": TRAJ_PCT,
        },
        enters="Xarid narxining import komponenti",
        product_scoped=False,
    ),
    "inflation": TargetRule(
        channels=("costs", "demand"),
        units={
            "percentage_points": "yillik inflyatsiya sur’ati o‘zgarishi, foiz punkti (faol davrda; daraja saqlanadi)",
            "trajectory": "kunlar bo‘yicha yillik sur’at o‘zgarishi yo‘li, foiz punkti",
        },
        enters="costs: operatsion xarajat; demand: talabning nominal bazaviy narxi",
        channel_required=True,
        product_scoped=False,
    ),
    "wholesale_price": TargetRule(
        channels=("wholesale",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Xarid narxining ichki ulgurji komponenti",
    ),
    "offered_supply": TargetRule(
        channels=("supply",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Zaxirani to‘ldirish quvvati",
    ),
    "import_cost": TargetRule(
        channels=("costs",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Import narxi (USD) indeksi",
    ),
    "fuel_transport": TargetRule(
        channels=("costs",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Tashish va tarqatish xarajati",
        product_scoped=False,
    ),
    "tax_tariff": TargetRule(
        channels=("costs",),
        units={
            "percentage_points": "import komponentiga boj stavkasi o‘zgarishi, foiz punkti",
            "trajectory": "kunlar bo‘yicha boj stavkasi o‘zgarishi yo‘li, foiz punkti",
        },
        enters="Import komponentiga boj",
    ),
    "seasonal_demand": TargetRule(
        channels=("demand",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Mahsulot talabi",
    ),
    "local_demand": TargetRule(
        channels=("demand",),
        units={"percent_change": PCT, "trajectory": TRAJ_PCT},
        enters="Hudud va mahsulot talabi",
        region_scoped=True,
    ),
    "competitor_entry": TargetRule(
        channels=("structure",),
        units={"count": "start_day da faollashadigan yangi mustaqil agentlar soni"},
        enters="Faol agentlar (yangi raqobatchi talab ulushini oladi)",
        product_scoped=False,
        region_scoped=True,
    ),
    "competitor_exit": TargetRule(
        channels=("structure",),
        units={"count": "start_day da yopiladigan agentlar soni (talabi qolganlarga o‘tadi)"},
        enters="Faol agentlar",
        product_scoped=False,
        region_scoped=True,
    ),
    "pricing_behavior": TargetRule(
        channels=("behavior",),
        units={
            "absolute": "moslashish tezligi λ ning yangi qiymati (0 < λ ≤ 1)",
            "percentage_points": "ustama o‘zgarishi, foiz punkti",
        },
        enters="Narx siyosati",
        product_scoped=False,
    ),
}

TRAJECTORY_UNIT = {
    "usd_uzs": "percent_change",
    "inflation": "percentage_points",
    "wholesale_price": "percent_change",
    "offered_supply": "percent_change",
    "import_cost": "percent_change",
    "fuel_transport": "percent_change",
    "tax_tariff": "percentage_points",
    "seasonal_demand": "percent_change",
    "local_demand": "percent_change",
}

# Value ranges per (target, unit): (low, high), inclusive. Percent changes are > -100 so levels stay positive.
RANGES: dict[tuple[str, str], tuple[float, float]] = {
    ("usd_uzs", "percent_change"): (-90.0, 500.0),
    ("usd_uzs", "absolute"): (1.0, 1_000_000.0),
    ("inflation", "percentage_points"): (-50.0, 200.0),
    ("wholesale_price", "percent_change"): (-90.0, 500.0),
    ("offered_supply", "percent_change"): (-100.0, 500.0),
    ("import_cost", "percent_change"): (-90.0, 500.0),
    ("fuel_transport", "percent_change"): (-90.0, 500.0),
    ("tax_tariff", "percentage_points"): (-100.0, 100.0),
    ("seasonal_demand", "percent_change"): (-90.0, 500.0),
    ("local_demand", "percent_change"): (-90.0, 500.0),
    ("competitor_entry", "count"): (1.0, 500.0),
    ("competitor_exit", "count"): (1.0, 500.0),
    ("pricing_behavior", "absolute"): (0.01, 1.0),
    ("pricing_behavior", "percentage_points"): (-50.0, 200.0),
}


def causal_graph() -> dict[str, list[str]]:
    """factor -> the channel(s) it may enter, each with its model component (for the validation report)."""
    return {
        target: [f"{channel} → {CHANNEL_TARGETS[channel]}" for channel in rule.channels]
        for target, rule in RULES.items()
    }


def value_range(target: str, unit: str) -> tuple[float, float]:
    if unit == "trajectory":
        return RANGES[(target, TRAJECTORY_UNIT[target])]
    return RANGES[(target, unit)]

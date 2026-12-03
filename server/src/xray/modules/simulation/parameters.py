"""Versioned parameter registry of the simulator (directive 04, simulation_calibration_and_validation).

Every parameter carries its scope, value, unit, source, estimation method, valid range, calibration date,
identifiability status, sensitivity and uncertainty. The built-in defaults below are explicit scenario assumptions:
no observed data stands behind them until a calibration run replaces a value with an estimate (and changes its
identifiability to `estimated_from_data`). A stored parameter set (sim.parameter_sets.parameters) uses exactly this
record shape, so the engine never needs to know where a value came from.

Identifiability classes:
  directly_observed       read from an observed series (e.g. a published price level)
  estimated_from_data     estimated from observed data (calibration run id in `source`)
  borrowed_from_research  taken from external research (citation in `source`)
  scenario_assumption     an explicit assumption of the scenario author or of this registry
  unidentified            the available data cannot identify it; several plausible values are kept
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any

IDENTIFIABILITY = (
    "directly_observed",
    "estimated_from_data",
    "borrowed_from_research",
    "scenario_assumption",
    "unidentified",
)
REGISTRY_VERSION = "sim-params.v1"
ASSUMPTION_SOURCE = "Ro‘yxatning boshlang‘ich qiymati (ssenariy farazi); kuzatuv bilan tasdiqlanmagan"


@dataclass(frozen=True)
class Parameter:
    name: str
    scope: str  # model | product | agent | external
    value: float
    unit: str
    valid_range: tuple[float, float]
    description_uz: str
    identifiability: str = "scenario_assumption"
    source: str = ASSUMPTION_SOURCE
    method: str = "assumption"
    calibration_date: str | None = None
    sensitivity: str | None = None  # how strongly outputs respond (filled by sensitivity runs)
    uncertainty: dict[str, float] | None = None  # e.g. {"low": .., "high": ..} or {"se": ..}

    def record(self) -> dict[str, Any]:
        out = asdict(self)
        out["valid_range"] = list(self.valid_range)
        return out


def _p(name: str, scope: str, value: float, unit: str, lo: float, hi: float, text: str) -> Parameter:
    return Parameter(
        name=name, scope=scope, value=value, unit=unit, valid_range=(lo, hi), description_uz=text
    )


DEFAULTS: tuple[Parameter, ...] = (
    # external environment
    _p(
        "fx_drift_annual_pct",
        "external",
        5.0,
        "%/yil",
        -50.0,
        100.0,
        "USD/UZS kursining bazaviy yillik o‘zgarishi (log-o‘rtacha).",
    ),
    _p(
        "fx_vol_daily_pct",
        "external",
        0.25,
        "%/kun",
        0.0,
        5.0,
        "USD/UZS kunlik log-o‘zgarishining standart chetlanishi.",
    ),
    _p(
        "fx_initial_level",
        "external",
        12_700.0,
        "so‘m/USD",
        1.0,
        1e6,
        "Simulyatsiya boshidagi kurs darajasi (kalibrlashda CBU dan olinadi).",
    ),
    _p(
        "inflation_annual_pct",
        "external",
        10.0,
        "%/yil",
        -20.0,
        200.0,
        "Bazaviy umumiy narx darajasi o‘sishi: operatsion xarajatlar va talabning nominal bazasi.",
    ),
    _p(
        "fuel_vol_daily_pct",
        "external",
        0.3,
        "%/kun",
        0.0,
        5.0,
        "Yoqilg‘i va transport indeksi kunlik tasodifiy o‘zgarishi.",
    ),
    _p(
        "import_price_vol_daily_pct",
        "external",
        0.3,
        "%/kun",
        0.0,
        5.0,
        "Import narxi (USD) indeksining kunlik tasodifiy o‘zgarishi.",
    ),
    _p(
        "tariff_rate_pct",
        "external",
        0.0,
        "%",
        0.0,
        100.0,
        "Import komponentiga bazaviy boj (ad valorem).",
    ),
    # wholesale
    _p(
        "wholesale_change_prob_daily",
        "product",
        0.05,
        "ulush/kun",
        0.0,
        1.0,
        "Ulgurji narx indeksi biror kunda o‘zgarish ehtimoli (sakrashli jarayon).",
    ),
    _p(
        "wholesale_change_sd_pct",
        "product",
        2.0,
        "%",
        0.0,
        50.0,
        "Ulgurji narx o‘zgarganda log-o‘zgarish standart chetlanishi.",
    ),
    _p(
        "seasonal_amplitude_pct",
        "product",
        2.0,
        "%",
        0.0,
        50.0,
        "Ulgurji narxdagi yillik mavsumiy tebranish amplitudasi.",
    ),
    _p(
        "seasonal_peak_day_of_year",
        "product",
        60.0,
        "kun",
        1.0,
        366.0,
        "Mavsumiy tebranish cho‘qqisi (yil kuni).",
    ),
    _p(
        "import_share",
        "product",
        0.3,
        "ulush",
        0.0,
        1.0,
        "Xarid narxidagi import komponenti ulushi (valyuta kursi faqat shu komponent orqali o‘tadi).",
    ),
    # cost structure
    _p(
        "cost_share_procurement",
        "product",
        0.75,
        "ulush",
        0.0,
        1.0,
        "Birlik tannarxida xarid narxi ulushi.",
    ),
    _p(
        "cost_share_distribution",
        "product",
        0.10,
        "ulush",
        0.0,
        1.0,
        "Birlik tannarxida tashish va tarqatish ulushi.",
    ),
    _p(
        "cost_share_operating",
        "product",
        0.15,
        "ulush",
        0.0,
        1.0,
        "Birlik tannarxida operatsion xarajatlar ulushi.",
    ),
    _p(
        "price_level",
        "product",
        10_000.0,
        "so‘m/birlik",
        1.0,
        1e9,
        "Boshlang‘ich chakana narx darajasi (mahsulot bo‘yicha kalibrlanmagan bo‘lsa — faraz).",
    ),
    # agents
    _p(
        "markup_dispersion_sd",
        "agent",
        0.05,
        "log",
        0.0,
        1.0,
        "Agentlar ustamasi tarqoqligi (log-normal standart chetlanish).",
    ),
    _p(
        "procurement_dispersion_sd",
        "agent",
        0.03,
        "log",
        0.0,
        1.0,
        "Agentlar xarid shartlari tarqoqligi.",
    ),
    _p(
        "location_dispersion_sd",
        "agent",
        0.0,
        "log",
        0.0,
        1.0,
        "Hududlar (tumanlar) xarajat darajasi tarqoqligi: hududdagi barcha savdo nuqtalari birlik tannarxining umumiy "
        "ko‘paytuvchisi (ijara, logistika, mahalliy yetkazib beruvchilar), log-normal; hududlar bo‘yicha geometrik o‘rtachasi 1. "
        "0 — hududlar o‘rtasida xarajat farqi yo‘q.",
    ),
    _p(
        "adjustment_speed_dispersion",
        "agent",
        0.3,
        "ulush",
        0.0,
        0.9,
        "λ ning agentlar bo‘yicha nisbiy tarqoqligi (±).",
    ),
    _p(
        "response_lag_max_days",
        "agent",
        3.0,
        "kun",
        0.0,
        30.0,
        "Tannarx o‘zgarishini ko‘rish kechikishi: 0..max kun (tekis taqsimot).",
    ),
    _p(
        "idiosyncratic_price_sd_pct",
        "agent",
        0.5,
        "%",
        0.0,
        20.0,
        "Agentning maqsad narxidagi mustaqil kunlik shovqin.",
    ),
    _p(
        "scarcity_markup_coef",
        "agent",
        0.05,
        "ulush",
        0.0,
        2.0,
        "Zaxira kamayganda ustamaning oshishi: κ·max(0, 1 − I/I*).",
    ),
    # demand and inventory
    _p(
        "base_demand_per_agent",
        "agent",
        100.0,
        "birlik/kun",
        0.0,
        1e9,
        "Agentning bazaviy kunlik talabi. Haqiqiy savdo hajmi emas: faqat simulyatsiya masshtabi.",
    ),
    _p(
        "demand_dispersion_sd",
        "agent",
        0.3,
        "log",
        0.0,
        2.0,
        "Agentlar talab ulushi tarqoqligi.",
    ),
    _p(
        "demand_noise_sd",
        "agent",
        0.10,
        "log",
        0.0,
        2.0,
        "Kunlik talab shovqini.",
    ),
    _p(
        "logit_price_sensitivity",
        "model",
        5.0,
        "1/log-narx",
        0.0,
        100.0,
        "Logit tanlovda nisbiy narxga sezgirlik (faqat logit talab modelida).",
    ),
    _p(
        "inventory_cover_days",
        "agent",
        7.0,
        "kun",
        0.5,
        120.0,
        "Maqsadli zaxira: necha kunlik kutilgan talab.",
    ),
    _p(
        "replenishment_capacity",
        "agent",
        1.5,
        "× kunlik talab",
        0.0,
        100.0,
        "Kunlik to‘ldirish quvvati (taklif indeksi shu quvvatni o‘zgartiradi).",
    ),
)

DEFAULTS_BY_NAME = {p.name: p for p in DEFAULTS}


def validate_record(record: dict[str, Any]) -> list[str]:
    """Problems of one stored parameter record (empty when valid)."""
    problems = []
    for key in ("name", "scope", "value", "unit", "identifiability", "source", "method", "valid_range"):
        if key not in record:
            problems.append(f"{record.get('name', '?')}: missing {key}")
    if problems:
        return problems
    if record["identifiability"] not in IDENTIFIABILITY:
        problems.append(f"{record['name']}: unknown identifiability {record['identifiability']}")
    lo, hi = record["valid_range"]
    value = record["value"]
    if not isinstance(value, int | float) or not (lo <= float(value) <= hi):
        problems.append(f"{record['name']}: value {value} outside [{lo}, {hi}]")
    return problems


@dataclass(frozen=True)
class ResolvedParameters:
    """The parameter values one run uses, with the registry records that justify them."""

    values: dict[str, float]
    records: tuple[dict[str, Any], ...]
    parameter_set_id: str | None
    product_levels: dict[str, float]  # price_level per product key (falls back to the default)

    def __getitem__(self, name: str) -> float:
        return self.values[name]

    def price_level(self, product_key: str) -> float:
        return self.product_levels.get(product_key, self.values["price_level"])

    def assumptions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": r["name"],
                "value": r["value"],
                "unit": r["unit"],
                "identifiability": r["identifiability"],
            }
            for r in self.records
            if r["identifiability"] in ("scenario_assumption", "unidentified")
        ]


def resolve(
    records: list[dict[str, Any]] | None = None, parameter_set_id: str | None = None
) -> ResolvedParameters:
    """Defaults overlaid with a stored set's records. Product-scoped price levels use names `price_level:<key>`."""
    merged: dict[str, dict[str, Any]] = {p.name: p.record() for p in DEFAULTS}
    product_levels: dict[str, float] = {}
    for record in records or []:
        name = str(record["name"])
        if name.startswith("price_level:"):
            product_levels[name.split(":", 1)[1]] = float(record["value"])
            merged[name] = dict(record)
            continue
        if name not in merged:
            continue  # unknown names are ignored, never invented into the model
        merged[name] = {**merged[name], **record}
    values = {n: float(r["value"]) for n, r in merged.items() if not n.startswith("price_level:")}
    return ResolvedParameters(
        values=values,
        records=tuple(merged[n] for n in sorted(merged)),
        parameter_set_id=parameter_set_id,
        product_levels=product_levels,
    )


def with_estimate(
    name: str,
    value: float,
    *,
    source: str,
    method: str,
    calibration_date: str,
    identifiability: str = "estimated_from_data",
    uncertainty: dict[str, float] | None = None,
) -> dict[str, Any]:
    """A registry record for an estimated value of a known parameter (used by calibration)."""
    base = DEFAULTS_BY_NAME[name]
    return replace(
        base,
        value=float(value),
        source=source,
        method=method,
        calibration_date=calibration_date,
        identifiability=identifiability,
        uncertainty=uncertainty,
    ).record()

"""Case priority (directive 01, module G): a transparent rule over the signals linked to a case.

Behaviour and data reliability are separate dimensions. The tier comes only from behavioural signals; data-quality
signals (insufficient_data), coverage, benchmark size and the data class are listed as reliability notes and never
raise or lower the tier. The tier orders the investigation queue; it is not a probability of wrongdoing.

Rule case_priority v1, first match wins:
  1. high    a linked signal has tier high;
  2. high    signals of at least two detector families (own price history, comparison with peers, supply and auction,
             cross-seller screens) at tier medium or above, with overlapping periods: independent views of one
             episode corroborate each other;
  3. medium  a linked signal has tier medium;
  4. low     only low or informational signals;
  -          no behavioural signal: no assessed tier (a manual case keeps the analyst's priority)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, cast

from xray.contracts.investigations import Priority, PriorityAssessment, PriorityContributor
from xray.core.schemas import DATA_CLASS_LABELS_UZ, OBSERVED_FAMILY

if TYPE_CHECKING:  # service imports this module; the row type is only an annotation here
    from xray.modules.investigations.service import SignalRow

RULE_ID = "case_priority"
RULE_VERSION = "1"
NOTE = "Daraja tekshiruv navbatini tartiblaydi; u qoidabuzarlik ehtimoli emas."
TIER_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3}

FAMILIES: dict[str, str] = {
    # own price history of one series
    "sudden_price_increase": "own_history",
    "persistent_price_increase": "own_history",
    "sharp_price_swing": "own_history",
    "structural_price_change": "own_history",
    "single_jump": "own_history",
    "change_point": "own_history",
    # one seller against comparable sellers
    "abnormal_market_deviation": "peer_comparison",
    # offered supply and auction prices
    "offered_supply_reduction": "supply_auction",
    "unusual_auction_premium": "supply_auction",
    "auction_competition": "supply_auction",
    # screens across several sellers
    "group_sync": "cross_seller",
    "repeated_parallel_movement": "cross_seller",
    "dispersion_drop": "cross_seller",
    "price_similarity": "cross_seller",
    "concentration": "cross_seller",
}
FAMILY_LABELS = {
    "own_history": "qatorning o‘z narx tarixi",
    "peer_comparison": "taqqoslanadigan sotuvchilar bilan solishtirish",
    "supply_auction": "taklif hajmi va auksion narxi",
    "cross_seller": "bir necha sotuvchi bo‘yicha skrining",
}
DATA_QUALITY_KINDS = frozenset({"insufficient_data"})
# Surveillance signal kinds by the names of their titles (surveillance/detectors.py); another kind shows its code.
KIND_LABELS_UZ = {
    "sudden_price_increase": "Keskin narx o‘sishi",
    "persistent_price_increase": "Barqaror narx o‘sishi",
    "abnormal_market_deviation": "Bozordan og‘ish",
    "sharp_price_swing": "Narxlarning keskin o‘zgarishi",
    "structural_price_change": "Tuzilmaviy narx o‘zgarishi",
    "offered_supply_reduction": "Taklif hajmining qisqarishi",
    "unusual_auction_premium": "G‘ayrioddiy auksion ustamasi",
    "insufficient_data": "Ma’lumot cheklovi",
}


def _tier(signal: SignalRow) -> Priority:
    """The signal's tier as a case priority: info is shown as low."""
    tier = signal.priority_tier
    return "low" if tier not in ("high", "medium") else cast(Priority, tier)


def _reason(signal: SignalRow) -> str:
    m = signal.metrics
    observed, threshold = m.get("observed"), m.get("threshold")
    parts = [signal.title]
    if isinstance(observed, dict) and isinstance(threshold, dict):
        shown = []
        for key, value in observed.items():
            limit = threshold.get(key) if key in threshold else None
            if isinstance(value, int | float) and isinstance(limit, int | float):
                shown.append(f"{key} {value:g} (chegara {limit:g})")
        if shown:
            parts.append("; ".join(shown[:3]))
    return " — ".join(parts)


def _overlap(a: PriorityContributor, b: PriorityContributor) -> bool:
    if a.period_start is None or a.period_end is None or b.period_start is None or b.period_end is None:
        return False
    return a.period_start <= b.period_end and b.period_start <= a.period_end


def assess(signals: Iterable[SignalRow]) -> PriorityAssessment:
    signals = list(signals)
    behavioural = [s for s in signals if s.kind not in DATA_QUALITY_KINDS]
    quality = [s for s in signals if s.kind in DATA_QUALITY_KINDS]
    contributors = sorted(
        (
            PriorityContributor(
                engine=s.engine,
                signal_id=str(s.id),
                signal_key=s.signal_key,
                kind=s.kind,
                tier=_tier(s),
                data_class=s.data_class,
                period_start=s.period_start,
                period_end=s.period_end,
                reason=_reason(s),
            )
            for s in behavioural
        ),
        key=lambda c: (TIER_RANK[c.tier], c.period_start, c.signal_key),
    )
    reasons: list[str] = []
    tier: Priority | None = None
    high = [c for c in contributors if c.tier == "high"]
    strong = [c for c in contributors if c.tier in ("high", "medium") and c.kind in FAMILIES]
    corroborated = sorted(
        {
            (FAMILIES[a.kind], FAMILIES[b.kind])
            for a in strong
            for b in strong
            if FAMILIES[a.kind] < FAMILIES[b.kind] and _overlap(a, b)
        }
    )
    if high:
        tier = "high"
        reasons.append(
            f"1-qoida: {len(high)} ta signal yuqori darajada "
            f"({', '.join(sorted({KIND_LABELS_UZ.get(c.kind, c.kind) for c in high}))})."
        )
    elif corroborated:
        tier = "high"
        pairs = "; ".join(f"{FAMILY_LABELS[a]} + {FAMILY_LABELS[b]}" for a, b in corroborated)
        reasons.append(
            "2-qoida: kamida ikki mustaqil yo‘nalishdagi o‘rta darajali signallar bir davrda ustma-ust tushadi "
            f"({pairs})."
        )
    elif any(c.tier == "medium" for c in contributors):
        tier = "medium"
        reasons.append("3-qoida: o‘rta darajali signal bor; boshqa yo‘nalishdan tasdiq yo‘q.")
    elif contributors:
        tier = "low"
        reasons.append("4-qoida: faqat past darajali yoki ma’lumot uchun signallar.")
    else:
        reasons.append(
            "Xulq-atvor signali bog‘lanmagan: daraja hisoblanmaydi, tahlilchi belgilagan ustuvorlik amal qiladi."
        )
    return PriorityAssessment(
        tier=tier,
        rule_version=RULE_VERSION,
        reasons=reasons,
        contributors=contributors,
        reliability=_reliability(signals, quality),
        note=NOTE,
    )


def _reliability(signals: Iterable[SignalRow], quality: list[SignalRow]) -> list[str]:
    signals = list(signals)
    out: list[str] = []
    classes = sorted({s.data_class for s in signals})
    for c in classes:
        label = DATA_CLASS_LABELS_UZ.get(c, c)
        if c in OBSERVED_FAMILY:
            out.append(f"Ma’lumot sinfi: {label}.")
        else:
            out.append(
                f"Ma’lumot sinfi: {label} — usul sinovi uchun; bozor narxi yoki xulosa sifatida talqin qilinmaydi."
            )
    for s in quality:
        out.append(f"Ma’lumot yetarli emas: {s.title}.")
    low_coverage = [
        s for s in signals if (cov := _coverage(s.reliability)) is not None and cov < COVERAGE_FLOOR
    ]
    if low_coverage:
        out.append(
            f"{len(low_coverage)} ta signal qatorida savdo kunlarining {COVERAGE_FLOOR:.0%} dan kamida kuzatuv bor."
        )
    benches = [b for s in signals if (b := _benchmark(s.metrics)) is not None]
    if any(b == 0 for b in benches):
        out.append(
            "Ayrim signallarda taqqoslash guruhi yo‘q: faqat qatorning o‘z tarixi bilan solishtirilgan."
        )
    if any(0 < b < 3 for b in benches):
        out.append("Ayrim signallarda taqqoslash guruhi kichik (3 tadan kam qator).")
    return out


COVERAGE_FLOOR = 0.8


def _coverage(reliability: dict[str, Any]) -> float | None:
    observed, trading = reliability.get("observed_days"), reliability.get("trading_days")
    if isinstance(observed, int | float) and isinstance(trading, int | float) and trading > 0:
        return float(observed) / float(trading)
    return None


def _benchmark(metrics: dict[str, Any]) -> int | None:
    observed = metrics.get("observed")
    value = observed.get("benchmark_series") if isinstance(observed, dict) else None
    return int(value) if isinstance(value, int | float) else None

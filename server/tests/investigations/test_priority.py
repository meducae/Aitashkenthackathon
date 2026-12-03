"""Case priority rule case_priority v1 (investigations/priority.py): tiers with reasons, reliability kept apart."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import uuid4

from xray.modules.investigations.priority import RULE_VERSION, assess
from xray.modules.investigations.service import SignalRow


def signal(
    kind: str = "sudden_price_increase",
    tier: str = "medium",
    start: date = date(2025, 3, 3),
    end: date = date(2025, 3, 14),
    data_class: str = "observed_public",
    observed: dict[str, Any] | None = None,
    threshold: dict[str, Any] | None = None,
    reliability: dict[str, Any] | None = None,
) -> SignalRow:
    return SignalRow(
        id=uuid4(),
        signal_key=f"k|{uuid4()}",
        kind=kind,
        title=f"Sinov: {kind}",
        dataset_id="ds",
        data_class=data_class,
        product_key="sugar~1",
        region_id=None,
        period_start=start,
        period_end=end,
        priority_tier=tier,
        metrics={"observed": observed or {}, "threshold": threshold or {}},
        reliability=reliability or {},
        alternatives=[],
        evidence_refs={},
        snapshot_id="snp",
        engine="uzex_daily_surveillance",
    )


def test_a_high_signal_makes_the_case_high() -> None:
    a = assess([signal(tier="high"), signal(tier="low")])
    assert a.tier == "high" and a.rule_version == RULE_VERSION
    assert a.reasons[0] == "1-qoida: 1 ta signal yuqori darajada (Keskin narx o‘sishi)."  # by name, not code
    assert [c.tier for c in a.contributors] == ["high", "low"]  # highest first
    assert "ehtimoli emas" in a.note


def test_two_families_overlapping_in_time_corroborate() -> None:
    own = signal("sudden_price_increase", "medium", date(2025, 3, 3), date(2025, 3, 14))
    peers = signal("abnormal_market_deviation", "medium", date(2025, 3, 10), date(2025, 3, 20))
    a = assess([own, peers])
    assert a.tier == "high" and a.reasons[0].startswith("2-qoida")
    assert "qatorning o‘z narx tarixi" in a.reasons[0] and "taqqoslanadigan sotuvchilar" in a.reasons[0]


def test_corroboration_needs_overlap_and_two_families() -> None:
    apart = assess(
        [
            signal("sudden_price_increase", "medium", date(2025, 1, 6), date(2025, 1, 10)),
            signal("abnormal_market_deviation", "medium", date(2025, 3, 3), date(2025, 3, 7)),
        ]
    )
    assert apart.tier == "medium" and apart.reasons[0].startswith("3-qoida")
    same_family = assess([signal("sudden_price_increase"), signal("persistent_price_increase")])
    assert same_family.tier == "medium"
    weak = assess([signal("sudden_price_increase", "low"), signal("abnormal_market_deviation", "medium")])
    assert weak.tier == "medium"


def test_low_and_info_signals_are_low() -> None:
    a = assess([signal(tier="info"), signal(tier="low")])
    assert a.tier == "low" and a.reasons[0].startswith("4-qoida")
    assert {c.tier for c in a.contributors} == {"low"}


def test_data_quality_never_sets_the_tier() -> None:
    only_quality = assess([signal("insufficient_data", "high")])
    assert only_quality.tier is None and only_quality.contributors == []
    assert any(r.startswith("Ma’lumot yetarli emas") for r in only_quality.reliability)
    nothing = assess([])
    assert nothing.tier is None and "tahlilchi belgilagan ustuvorlik" in nothing.reasons[0]


def test_reliability_notes_are_listed_apart_from_the_tier() -> None:
    a = assess(
        [
            signal(
                tier="medium",
                data_class="synthetic_evaluation",
                observed={"change_pct": 18.0, "benchmark_series": 0},
                threshold={"change_pct": 10.0},
                reliability={"observed_days": 6, "trading_days": 10},
            )
        ]
    )
    assert a.tier == "medium"
    notes = " ".join(a.reliability)
    assert "Ma’lumot sinfi: Sintetik baholash — usul sinovi uchun" in notes
    assert "synthetic_evaluation" not in notes  # the class by its Uzbek name, never its code
    assert "80%" in notes  # coverage below the floor
    assert "taqqoslash guruhi yo‘q" in notes
    assert "change_pct 18 (chegara 10)" in a.contributors[0].reason

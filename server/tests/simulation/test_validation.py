"""Scenario validation: explicit units, one channel per factor, no double counting, ranges, assumptions."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sim_helpers import make_spec

from xray.contracts.simulation import CoordinationTest, DemandSpec, PopulationSpec, ShockSpec, TrajectoryPoint
from xray.modules.simulation.parameters import resolve
from xray.modules.simulation.validation import validate_spec


def codes(spec) -> list[str]:  # type: ignore[no-untyped-def]
    return [i.code for i in validate_spec(spec, resolve()).issues if i.severity == "error"]


def test_a_clean_scenario_is_valid_and_lists_its_assumptions() -> None:
    report = validate_spec(
        make_spec(shocks=[ShockSpec(target="usd_uzs", unit="percent_change", value=10, start_day=5)]),
        resolve(),
    )
    assert report.valid
    assert report.causal_graph["usd_uzs"] == ["fx_pass_through → procurement.import_component"]
    names = {a["name"] for a in report.assumptions}
    assert {
        "demand.elasticity",
        "pricing.adjustment_speed",
        "daily_price_change_frequency",
        "markup_dispersion_sd",
    } <= names


@pytest.mark.parametrize(
    ("shock", "code"),
    [
        (
            ShockSpec(target="inflation", unit="percent_change", value=5, start_day=0, channel="costs"),
            "ambiguous_unit",
        ),
        (ShockSpec(target="usd_uzs", unit="percentage_points", value=5, start_day=0), "ambiguous_unit"),
        (ShockSpec(target="competitor_entry", unit="percent_change", value=5, start_day=0), "ambiguous_unit"),
        (ShockSpec(target="inflation", unit="percentage_points", value=5, start_day=0), "channel_required"),
        (
            ShockSpec(target="usd_uzs", unit="percent_change", value=5, start_day=0, channel="costs"),
            "channel_not_allowed",
        ),
        (ShockSpec(target="wholesale_price", unit="percent_change", value=-150, start_day=0), "out_of_range"),
        (
            ShockSpec(target="wholesale_price", unit="percent_change", value=5, start_day=500),
            "start_after_horizon",
        ),
        (
            ShockSpec(
                target="wholesale_price", unit="percent_change", value=5, start_day=0, product_keys=["zz"]
            ),
            "unknown_product",
        ),
        (
            ShockSpec(target="usd_uzs", unit="percent_change", value=5, start_day=0, product_keys=["a"]),
            "not_product_scoped",
        ),
        (ShockSpec(target="competitor_entry", unit="count", value=1.5, start_day=0), "not_integer"),
        (ShockSpec(target="pricing_behavior", unit="absolute", value=1.5, start_day=0), "out_of_range"),
    ],
)
def test_ambiguous_or_invalid_shocks_are_rejected(shock: ShockSpec, code: str) -> None:
    assert code in codes(make_spec(shocks=[shock]))


def test_the_same_factor_twice_on_overlapping_days_is_double_counting() -> None:
    a = ShockSpec(target="usd_uzs", unit="percent_change", value=10, start_day=10, end_day=50)
    b = ShockSpec(target="usd_uzs", unit="absolute", value=14000, start_day=40)
    assert "double_counting" in codes(make_spec(shocks=[a, b]))
    later = ShockSpec(target="usd_uzs", unit="percent_change", value=5, start_day=51)
    assert codes(make_spec(shocks=[a, later])) == []
    other_product = [
        ShockSpec(target="wholesale_price", unit="percent_change", value=5, start_day=0, product_keys=["a"]),
        ShockSpec(target="wholesale_price", unit="percent_change", value=5, start_day=0, product_keys=["b"]),
    ]
    assert codes(make_spec(shocks=other_product)) == []


def test_trajectories_need_points_and_order() -> None:
    with pytest.raises(ValidationError):
        ShockSpec(target="usd_uzs", unit="trajectory", start_day=0)
    with pytest.raises(ValidationError):
        ShockSpec(target="usd_uzs", unit="percent_change", start_day=0)
    unsorted = ShockSpec(
        target="usd_uzs",
        unit="trajectory",
        start_day=0,
        trajectory=[TrajectoryPoint(day=20, value=5), TrajectoryPoint(day=10, value=3)],
    )
    assert "unsorted_trajectory" in codes(make_spec(shocks=[unsorted]))


def test_zero_elasticity_unknown_strategy_and_oversized_coordination_are_rejected() -> None:
    assert "zero_elasticity" in codes(make_spec(demand=DemandSpec(elasticity=0.0)))
    assert "unknown_strategy" in codes(
        make_spec(population=PopulationSpec(owners=3, strategy_mix={"collude": 1.0}))
    )
    assert "too_many_owners" in codes(
        make_spec(
            coordination_tests=[
                CoordinationTest(owners=20, product_key="a", start_day=1, duration_days=5, move_pct=5)
            ]
        )
    )


def test_replicates_are_part_of_the_work_cap() -> None:
    big = {
        "products": [f"p{i}" for i in range(30)],
        "horizon_days": 730,
        "population": PopulationSpec(owners=300, branches_per_owner=[1], regions=["r1"]),
    }
    assert "too_large" not in codes(make_spec(**big, replicates=100))  # the 300 x 30 x 730 benchmark size
    assert "too_large" in codes(make_spec(**big, replicates=500))

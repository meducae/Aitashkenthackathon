"""The weekly synchronization detector reads a series source: the registry and obs-shaped observations give the
same moves and the same events for the same prices (exact behaviour kept), and data classes are never mixed."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from xray.core.errors import UnprocessableData
from xray.modules.screening.signals.exchange_sync import FRAME_COLUMNS, detect_weekly_sync
from xray.modules.screening.signals.grouping import GROUP_SPECIFIC, Thresholds
from xray.modules.screening.signals.ownership import build_view
from xray.modules.screening.signals.series import ObservationWeeklySource, RegistryWeeklySource
from xray.warehouse.testing import TRUTH


def _events(frame: pd.DataFrame) -> list[tuple]:
    view = build_view(frame["seller_inn"].unique(), [], None)
    return [
        (
            e.product_key,
            e.week,
            e.direction,
            e.group.members,
            e.classification,
            round(e.assessment.d_pp or 0, 9),
        )
        for e in detect_weekly_sync(frame, Thresholds(), view)
    ]


def test_observation_source_reproduces_the_registry_moves_and_events(sync_ctx) -> None:  # type: ignore[no-untyped-def]
    con = sync_ctx.duck()
    registry = RegistryWeeklySource(con, TRUTH.dataset_id, "start_price").weekly_moves([], None, None)
    obs = con.execute(
        "SELECT data_class, obs_date, entity_id, product_key, price_value, eligible FROM obs.price_observations "
        "WHERE dataset_id = ? AND price_type = 'initial_offered'",
        [TRUTH.dataset_id],
    ).df()
    observed = ObservationWeeklySource(obs).weekly_moves([], None, None)
    assert list(observed.columns) == list(FRAME_COLUMNS)
    key = ["product_key", "seller_inn", "week"]
    a = registry.sort_values(key).reset_index(drop=True)
    b = observed.sort_values(key).reset_index(drop=True)
    assert a[key].astype(str).equals(b[key].astype(str))
    pd.testing.assert_series_equal(a["consecutive"].astype(bool), b["consecutive"].astype(bool))
    pd.testing.assert_series_equal(
        a["lr"].astype(float), b["lr"].astype(float), atol=1e-12, check_names=False
    )
    events_a, events_b = _events(registry), _events(observed)
    assert events_a == events_b
    assert any(e[4] == GROUP_SPECIFIC and e[1] == TRUTH.group_weeks[0] for e in events_b)


def test_observation_source_refuses_mixed_data_classes() -> None:
    frame = pd.DataFrame(
        {
            "data_class": ["simulation_output", "observed_public"],
            "obs_date": [date(2025, 1, 6), date(2025, 1, 7)],
            "entity_id": ["V-0001", "V-0002"],
            "product_key": ["a", "a"],
            "price_value": [1.0, 1.0],
        }
    )
    with pytest.raises(UnprocessableData):
        ObservationWeeklySource(frame)


def test_a_gap_week_never_forms_a_move() -> None:
    days = [date(2025, 1, 6) + timedelta(weeks=w) for w in (0, 1, 3)]
    frame = pd.DataFrame(
        {
            "data_class": "simulation_output",
            "obs_date": days,
            "entity_id": "V-0001",
            "product_key": "a",
            "price_value": [100.0, 110.0, 150.0],
        }
    )
    moves = ObservationWeeklySource(frame).weekly_moves([], None, None)
    assert moves["consecutive"].tolist() == [False, True, False]


def test_date_to_counts_complete_weeks_only_in_both_sources(sync_ctx) -> None:  # type: ignore[no-untyped-def]
    """exchange_weekly_sync v2: a week enters only when week + 6 days <= date_to, so no deal after date_to is read;
    the registry and the observation source agree."""
    con = sync_ctx.duck()
    obs = con.execute(
        "SELECT data_class, obs_date, entity_id, product_key, price_value, eligible FROM obs.price_observations "
        "WHERE dataset_id = ? AND price_type = 'initial_offered'",
        [TRUTH.dataset_id],
    ).df()
    week = TRUTH.group_weeks[0]  # a Monday with moves
    for date_to, included in ((week + timedelta(days=2), False), (week + timedelta(days=6), True)):
        registry = RegistryWeeklySource(con, TRUTH.dataset_id, "start_price").weekly_moves([], None, date_to)
        observed = ObservationWeeklySource(obs).weekly_moves([], None, date_to)
        for frame in (registry, observed):
            assert all(w + timedelta(days=6) <= date_to for w in frame["week"])
            assert (week in set(frame["week"])) is included
        key = ["product_key", "seller_inn", "week"]
        assert (
            registry[key]
            .astype(str)
            .sort_values(key)
            .reset_index(drop=True)
            .equals(observed[key].astype(str).sort_values(key).reset_index(drop=True))
        )


def test_residual_shift_draws_are_seeded_as_in_version_1() -> None:
    """residual_correlation v2 changed only the weekly input window; its seed string is the version-1 one."""
    from xray.modules.screening.signals import residual

    assert residual.METHOD_VERSION == "2" and residual.SEED_TAG == "residual_correlation:1"

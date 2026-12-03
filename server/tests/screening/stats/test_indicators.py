"""Rolling indicators for the chart: exact values on a gap-aware series, nothing filled, and the service's wiring on
the DNA world (one dataset, product key and price type; a unit or the market series)."""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from xray.contracts.analytics import RollingIndicatorsRequest as IndicatorQuery
from xray.core.errors import UnprocessableData
from xray.modules.market_dna.testing import TRUTH as WORLD
from xray.modules.market_dna.testing import build_dna_world
from xray.modules.screening.stats.indicators import rolling, rolling_indicators
from xray.warehouse.access import AnalyticsContextImpl, fixture_context


def test_windows_never_reach_across_an_unobserved_period() -> None:
    values = [10.0, 11.0, None, 12.0, 13.0, 14.0]
    mean, median, vol = rolling(values, 2)
    assert mean == [None, 10.5, None, None, 12.5, 13.5]
    assert median == [None, 10.5, None, None, 12.5, 13.5]
    # Volatility needs the window and the period before it: only the last position has 12, 13, 14.
    expected = 100 * statistics.stdev([math.log(13 / 12), math.log(14 / 13)])
    assert vol[:5] == [None] * 5 and vol[5] == pytest.approx(expected)


def test_a_gap_free_series_gives_every_full_window() -> None:
    values = [100.0, 102.0, 101.0, 105.0, 104.0]
    mean, median, vol = rolling(values, 3)
    assert mean[:2] == [None, None] and mean[2:] == pytest.approx([101.0, 102.666666, 103.333333], rel=1e-6)
    assert median[2:] == [101.0, 102.0, 104.0]
    assert vol[:3] == [None] * 3 and all(v is not None and v > 0 for v in vol[3:])


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AnalyticsContextImpl]:
    path: Path = tmp_path_factory.mktemp("indicators") / "world.duckdb"
    build_dna_world(path)
    ctx = fixture_context(str(path), snapshot_id="snp_indicators")
    yield ctx
    ctx.close()


def _rows(result) -> list[dict]:  # type: ignore[no-untyped-def]
    t = result.tables[0]
    return [dict(zip([c.name for c in t.columns], r, strict=True)) for r in t.rows]


def test_the_service_computes_on_the_charted_series(
    world: AnalyticsContextImpl, wire_clean: Callable
) -> None:  # type: ignore[type-arg]
    q = IndicatorQuery(dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key, price_type="retail_shelf",
                       entity_id="R1", window=4)  # fmt: skip
    result = rolling_indicators(world, q)
    wire_clean(result)
    rows = _rows(result)
    assert result.params["freq"] == "week" and result.context.provenance == "synthetic_evaluation"
    values = [r["value"] for r in rows]
    for i, r in enumerate(rows):
        window = values[i - 3 : i + 1] if i >= 3 else []
        if len(window) == 4 and None not in window:
            assert r["moving_average"] == pytest.approx(statistics.fmean(window), rel=1e-6)
        else:
            assert r["moving_average"] is None  # never across a gap or before a full window
    observed = sum(v is not None for v in values)
    assert next(f.value for f in result.facts if f.name == "observed_periods") == observed
    market = rolling_indicators(world, q.model_copy(update={"entity_id": None}))
    assert market.eligibility.eligible and _rows(market)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"price_type": None}, "price_type_required"),  # retail shelf and district average rows
        ({"product_key": "nope"}, "unknown_product_key"),
        ({"price_type": "executed"}, "unknown_price_type"),
        ({"freq": "day"}, "freq_finer_than_source"),  # the world is weekly
    ],
)
def test_refusals(world: AnalyticsContextImpl, change: dict, code: str) -> None:  # type: ignore[type-arg]
    base = {
        "dataset_id": WORLD.dataset_id,
        "product_key": WORLD.retail_key,
        "price_type": "retail_shelf",
        "entity_id": "R1",
    }
    with pytest.raises(UnprocessableData) as err:
        rolling_indicators(world, IndicatorQuery(**{**base, **change}))
    assert err.value.code == code

"""District-level local markets: coverage, district filters, comparisons over time, boundary notes, no shares."""

from __future__ import annotations

import pytest

from xray.contracts.dna import CompetitorsQuery, MarketsQuery
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.explanation.local_markets import (
    BOUNDARY_NOTE,
    CATCHMENT_NOTE,
    NO_SHARES_NOTE,
    district_competitors,
    geographic_markets,
    market_id,
)
from xray.modules.market_dna.testing import NARX
from xray.modules.market_dna.testing import TRUTH as WORLD
from xray.warehouse.access import AnalyticsContextImpl

MIROBOD = market_id("toshkent_shahri", "Mirobod")


def rows(result, name: str) -> list[dict]:  # type: ignore[no-untyped-def]
    t = next(t for t in result.tables if t.name == name)
    return [dict(zip([c.name for c in t.columns], r, strict=True)) for r in t.rows]


def test_districts_with_observed_coverage(world: AnalyticsContextImpl) -> None:
    result = geographic_markets(world, MarketsQuery(dataset_id=WORLD.dataset_id))
    assert result.eligibility.eligible
    markets = {r["district"]: r for r in rows(result, "markets")}
    assert set(markets) == {"Mirobod", "Chilonzor", "Yashnobod"}
    assert markets["Mirobod"]["market_id"] == MIROBOD == "toshkent-shahri.mirobod"
    assert markets["Mirobod"]["entities"] == 4 and markets["Mirobod"]["aggregate_entities"] == 1
    assert result.context.provenance == Provenance.synthetic_evaluation
    for note in (BOUNDARY_NOTE, NO_SHARES_NOTE, CATCHMENT_NOTE):
        assert note in result.quality.limitations


def test_district_filters(world: AnalyticsContextImpl) -> None:
    by_product = geographic_markets(
        world, MarketsQuery(dataset_id=WORLD.dataset_id, product_key=WORLD.wholesale_key)
    )
    assert not by_product.eligibility.eligible  # exchange prices carry no district
    other_region = geographic_markets(world, MarketsQuery(dataset_id=WORLD.dataset_id, region_id="samarqand"))
    assert rows(other_region, "markets") == []


def test_only_one_district_dataset_is_picked_automatically(world: AnalyticsContextImpl) -> None:
    assert geographic_markets(world, MarketsQuery()).context.dataset_id == WORLD.dataset_id


def test_district_comparison_over_time(world: AnalyticsContextImpl) -> None:
    q = CompetitorsQuery(dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key, price_type="retail_shelf")
    result = district_competitors(world, MIROBOD, q)
    assert result.eligibility.eligible
    periods = rows(result, "periods")
    assert len(periods) == 120
    first = periods[0]
    # Mirobod: OWN-A (R1 + R2, one unit) and R4; the other districts: R3 (Chilonzor) and R5 (Yashnobod).
    assert first["units_in_district"] == 2 and first["districts_observed"] == 3
    assert first["district_price"] == pytest.approx((21_000 + 20_400) / 2, abs=1)
    assert first["other_districts_price"] == pytest.approx((21_600 + 22_200) / 2, abs=1)
    assert first["relative_position_pct"] == pytest.approx(100 * (20_700 / 21_900 - 1), abs=0.01)
    assert first["across_districts_iqr_pct"] is not None
    assert all("share" not in c.name for t in result.tables for c in t.columns)  # no market shares
    facts = {f.name: f.value for f in result.facts}
    assert facts["comparison_kind"] == "mustaqil sotuvchilar"


def test_aggregates_are_compared_only_with_aggregates(world: AnalyticsContextImpl) -> None:
    q = CompetitorsQuery(
        dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key, price_type="district_average"
    )
    result = district_competitors(world, MIROBOD, q)
    assert not result.eligibility.eligible  # no other district publishes an average: nothing comparable
    assert any("agregat" in text for text in result.quality.limitations)


def test_product_overview_and_price_type_choice(world: AnalyticsContextImpl) -> None:
    overview = district_competitors(world, MIROBOD, CompetitorsQuery(dataset_id=WORLD.dataset_id))
    assert {r["price_type"] for r in rows(overview, "products")} == {"retail_shelf", "district_average"}
    with pytest.raises(UnprocessableData) as err:
        district_competitors(
            world, MIROBOD, CompetitorsQuery(dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key)
        )
    assert err.value.code == "price_type_required"


def test_unknown_district_is_404(world: AnalyticsContextImpl) -> None:
    with pytest.raises(NotFound) as err:
        district_competitors(world, "toshkent-shahri.atlantis", CompetitorsQuery(dataset_id=WORLD.dataset_id))
    assert err.value.code == "unknown_geographic_market"


def test_real_district_prices(reference: AnalyticsContextImpl) -> None:
    """narxtahlil.uz: three weeks, three Tashkent districts, district averages (aggregated observations)."""
    listing = geographic_markets(reference, MarketsQuery())
    assert listing.context.dataset_id == NARX
    assert listing.context.provenance == Provenance.aggregated_observations
    assert {r["district"] for r in rows(listing, "markets")} == {"Mirobod", "Chilonzor", "Yashnobod"}
    product = (
        reference.duck()
        .execute(
            "SELECT product_key FROM obs.price_observations WHERE dataset_id = ? AND product_id = 'rice' LIMIT 1",
            [NARX],
        )
        .fetchone()
    )
    assert product is not None
    result = district_competitors(reference, MIROBOD, CompetitorsQuery(product_key=product[0]))
    periods = rows(result, "periods")
    assert len(periods) == 3 and all(p["districts_observed"] == 3 for p in periods)
    assert all(p["units_in_district"] == 1 for p in periods)  # one district average, never a seller
    assert {f.name: f.value for f in result.facts}["comparison_kind"] == "agregat qatorlar"
    assert any("agregat" in text for text in result.quality.limitations)


def test_district_is_identified_with_its_region(twin: AnalyticsContextImpl) -> None:
    """Samarqand has its own "Mirobod" (R6): a separate market, never pooled with Tashkent's Mirobod."""
    listed = {r["market_id"] for r in rows(geographic_markets(twin, MarketsQuery()), "markets")}
    samarqand = market_id("samarqand", "Mirobod")
    assert {MIROBOD, samarqand} <= listed
    q = CompetitorsQuery(dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key, price_type="retail_shelf")
    first = rows(district_competitors(twin, MIROBOD, q), "periods")[0]
    # Tashkent Mirobod: OWN-A (R1 + R2), R4, R8 (R5's prices); others: Chilonzor (R3, OWN-A), Yashnobod, Samarqand.
    assert first["units_in_district"] == 3 and first["districts_observed"] == 4
    assert first["district_price"] == pytest.approx(21_000, abs=1)  # median of 21 000, 20 400, 22 200
    other = rows(district_competitors(twin, samarqand, q), "periods")[0]
    assert other["units_in_district"] == 1 and other["district_price"] == pytest.approx(1.5 * 21_600, abs=1)

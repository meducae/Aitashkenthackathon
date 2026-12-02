"""District-level local markets: coverage, district filters, comparisons over time, boundary notes, no shares."""

from __future__ import annotations

from datetime import date

import pytest

from xray.contracts.dna import CompetitorsQuery, DistrictObservationsQuery, MarketsQuery
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.explanation.local_markets import (
    BOUNDARY_NOTE,
    CATCHMENT_NOTE,
    NO_SHARES_NOTE,
    district_competitors,
    district_observations,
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


YASHNOBOD = market_id("toshkent_shahri", "Yashnobod")


def _sugar(ctx: AnalyticsContextImpl) -> str:
    row = (
        ctx.duck()
        .execute(
            "SELECT DISTINCT product_key FROM obs.price_observations WHERE dataset_id = ? AND product_id = 'sugar'",
            [NARX],
        )
        .fetchone()
    )
    assert row is not None
    return str(row[0])


def test_district_observations_recompute_the_published_change(reference: AnalyticsContextImpl) -> None:
    """Directive 06 acceptance: Yashnobod sugar 13 000, 13 000, 12 917 so‘m on 11, 18 and 25 November: −83."""
    result = district_observations(reference, DistrictObservationsQuery(product_key=_sugar(reference)))
    assert result.kind == "local_markets.district_observations"
    assert result.context.provenance == Provenance.aggregated_observations
    table = rows(result, "observations")
    assert [r["district"] for r in table] == sorted(r["district"] for r in table)  # district, then period
    yashnobod = [r for r in table if r["market_id"] == YASHNOBOD]
    assert [r["period"] for r in yashnobod] == ["2026-11-09", "2026-11-16", "2026-11-23"]  # ISO Mondays
    assert [r["source_date"] for r in yashnobod] == ["2026-11-11", "2026-11-18", "2026-11-25"]
    assert [r["value"] for r in yashnobod] == ["13000", "13000", "12917"]  # exact decimals as text
    first, _, last = yashnobod
    assert first["previous_period"] is None and first["change"] is None and first["missing_periods"] is None
    assert last["previous_period"] == "2026-11-16" and last["previous_source_date"] == "2026-11-18"
    assert last["previous_value"] == "13000" and last["change"] == "-83" and last["missing_periods"] == 0
    assert last["published_value"] == "12917" and last["previous_published_value"] == "13000"
    assert last["published_change"] == "-83" and last["published_unit"] == "ko‘rsatilmagan"
    assert last["change_pct"] == pytest.approx(100 * (12917 / 13000 - 1), abs=1e-6)
    assert last["previous_observation_id"] == yashnobod[1]["observation_id"]
    assert last["source_file_id"] == "tuman-kuzatuv.csv" and isinstance(last["source_line"], int)
    assert last["source_column"] is None and last["soato"] is None  # the table is there; no row states them
    assert not any("observation_evidence" in text for text in result.quality.limitations)
    facts = {f.name: f.value for f in result.facts}
    assert facts["districts"] == 3 and facts["periods"] == 3 and facts["latest_period"] == "2026-11-23"
    assert facts["unit"] == "so‘m/birlik ko‘rsatilmagan"
    value = next(c for c in result.tables[0].columns if c.name == "value")
    assert value.type == "decimal" and value.unit == "so‘m/birlik ko‘rsatilmagan"


def test_district_observations_window_keeps_the_previous_period(reference: AnalyticsContextImpl) -> None:
    q = DistrictObservationsQuery(product_key=_sugar(reference), date_from=date(2026, 11, 23))
    table = rows(district_observations(reference, q), "observations")
    assert len(table) == 3 and {r["period"] for r in table} == {"2026-11-23"}
    assert all(r["previous_period"] == "2026-11-16" for r in table)
    empty = district_observations(
        reference, DistrictObservationsQuery(product_key=_sugar(reference), region_id="samarqand")
    )
    assert rows(empty, "observations") == [] and not empty.eligibility.eligible


def test_district_observations_read_the_source_columns_and_show_gaps(
    reference_with_sources: AnalyticsContextImpl,
) -> None:
    result = district_observations(
        reference_with_sources, DistrictObservationsQuery(product_key=_sugar(reference_with_sources))
    )
    table = rows(result, "observations")
    last = [r for r in table if r["market_id"] == YASHNOBOD][-1]
    assert (
        last["source_column"] == "Шакар" and last["source_sheet"] == "Toshkent" and last["soato"] == "1726277"
    )
    assert last["source_url"] == "https://example.invalid/2026-11-23"
    others = [r for r in table if r["market_id"] != YASHNOBOD]  # the table is there, their rows are not
    assert others and all(r["source_column"] is None and r["soato"] is None for r in others)
    # The source's own text and unit (so‘m/kg) beside the snapshot's normalized value (so‘m/t); neither is converted.
    assert last["published_value"] == "12916.666666666666" and last["previous_published_value"] == "13000"
    assert last["published_unit"] == "so‘m/kg" and last["published_change"] == "-83.333333333334"
    assert last["value"] == "12916666.6667" and last["change"] == "-83333.3333"
    facts = {f.name: f.value for f in result.facts}
    assert facts["unit"] is None and facts["published_unit"] is None  # districts differ here: no single unit
    assert any("Birliklar har xil" in text for text in result.quality.limitations)
    chilonzor = [r for r in table if r["district"] == "Chilonzor"]
    assert [r["period"] for r in chilonzor] == ["2026-11-09", "2026-11-23"]
    assert chilonzor[1]["previous_period"] == "2026-11-09" and chilonzor[1]["missing_periods"] == 1
    assert any("missing_periods" in text for text in result.quality.limitations)
    assert not any("2.4.0" in text for text in result.quality.limitations)


def test_snapshots_before_contract_2_4_0_state_the_missing_evidence(
    reference_before_evidence: AnalyticsContextImpl,
) -> None:
    q = DistrictObservationsQuery(product_key=_sugar(reference_before_evidence))
    result = district_observations(reference_before_evidence, q)
    table = rows(result, "observations")
    assert table and all(r["source_column"] is None and r["soato"] is None for r in table)
    assert any("observation_evidence" in text for text in result.quality.limitations)


def test_district_observations_use_the_only_district_price_type(
    narxstat_shaped: AnalyticsContextImpl,
) -> None:
    """narxstat_weekly: the dataset's primary type is the region level (average_market, no district); its district
    rows are district_average. Without a type the only one with district rows is used and stated; the region type is
    refused with the district types named."""
    sugar = _sugar(narxstat_shaped)
    result = district_observations(narxstat_shaped, DistrictObservationsQuery(product_key=sugar))
    stated = next(f for f in result.facts if f.name == "price_type")
    assert stated.value == "district_average" and stated.note == "Tuman o‘rtacha narxi"
    assert result.params["price_type"] == "district_average"
    last = [r for r in rows(result, "observations") if r["market_id"] == YASHNOBOD][-1]
    assert last["change"] == "-83" and last["published_change"] == "-83"
    assert len({r["market_id"] for r in rows(result, "observations")}) == 3  # region rows are not a district
    explicit = district_observations(
        narxstat_shaped, DistrictObservationsQuery(product_key=sugar, price_type="district_average")
    )
    assert rows(explicit, "observations") == rows(result, "observations")
    with pytest.raises(UnprocessableData) as err:
        district_observations(
            narxstat_shaped, DistrictObservationsQuery(product_key=sugar, price_type="average_market")
        )
    assert err.value.code == "unknown_price_type" and err.value.extra == {"known": "district_average"}


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"product_key": "sugar~nope"}, "unknown_product_key"),
        ({"price_type": "retail_shelf"}, "unknown_price_type"),
        ({"date_from": date(2026, 12, 1), "date_to": date(2026, 11, 1)}, "invalid_window"),
    ],
)
def test_district_observations_refusals(reference: AnalyticsContextImpl, kwargs: dict, code: str) -> None:  # type: ignore[type-arg]
    q = DistrictObservationsQuery(**{"product_key": _sugar(reference), **kwargs})
    with pytest.raises(UnprocessableData) as err:
        district_observations(reference, q)
    assert err.value.code == code


def test_several_units_in_a_district_are_never_averaged(world: AnalyticsContextImpl) -> None:
    q = DistrictObservationsQuery(
        dataset_id=WORLD.dataset_id, product_key=WORLD.retail_key, price_type="retail_shelf"
    )
    with pytest.raises(UnprocessableData) as err:
        district_observations(world, q)
    assert err.value.code == "several_units_per_district"  # Mirobod has OWN-A, R4 and R8: never averaged


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("13000", "13000"),
        (" 12916.666666666666 ", "12916.666666666666"),
        ("-83", "-83"),
        ("12 916", None),
        ("NaN", None),
        ("-", None),
        ("1e5", None),
        ("1_000", None),
        ("١٢", None),
    ],
)
def test_published_text_is_read_exactly_or_not_at_all(text: str, expected: str | None) -> None:
    from xray.modules.explanation.local_markets import _exact, _published

    assert _exact(_published(text)) == expected


def test_a_date_inside_a_period_selects_that_period(reference: AnalyticsContextImpl) -> None:
    """25 November (the source date of the last week) selects the week starting on Monday 23 November."""
    day = date(2026, 11, 25)
    q = DistrictObservationsQuery(product_key=_sugar(reference), date_from=day, date_to=day)
    table = rows(district_observations(reference, q), "observations")
    assert len(table) == 3 and {r["period"] for r in table} == {"2026-11-23"}


def test_two_observations_in_one_period_are_refused_where_used(
    reference_duplicates: AnalyticsContextImpl,
) -> None:
    sugar = _sugar(reference_duplicates)
    with pytest.raises(UnprocessableData) as err:
        district_observations(reference_duplicates, DistrictObservationsQuery(product_key=sugar))
    assert err.value.code == "several_observations_per_period"
    # A window that neither shows nor pairs with the duplicated week is answered.
    earlier = DistrictObservationsQuery(product_key=sugar, date_to=date(2026, 11, 16))
    result = district_observations(reference_duplicates, earlier)
    table = rows(result, "observations")
    assert len(table) == 6 and max(r["period"] for r in table) == "2026-11-16"
    # Mirobod's 16 November line holds two ref rows: its published text and date are not guessed.
    mirobod = next(r for r in table if r["district"] == "Mirobod" and r["period"] == "2026-11-16")
    assert mirobod["published_value"] is None and mirobod["source_date"] is None
    assert mirobod["published_change"] is None and mirobod["change"] is not None  # the snapshot value stays
    assert any("bir nechta kuzatuv bor" in text for text in result.quality.limitations)


@pytest.mark.parametrize(
    ("district", "expected"),
    [
        ("Yashnobod", "toshkent-shahri.yashnobod"),
        ("Яшнобод", "toshkent-shahri.yashnobod"),
        ("Юнусобод", "toshkent-shahri.yunusobod"),
        ("Мирзо Улуғбек", "toshkent-shahri.mirzo-ulugbek"),
    ],
)
def test_cyrillic_district_names_keep_distinct_ids(district: str, expected: str) -> None:
    assert market_id("toshkent_shahri", district) == expected

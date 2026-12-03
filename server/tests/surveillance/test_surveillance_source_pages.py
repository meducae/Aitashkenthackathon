"""Directive 12 §3 «Asl satrlarni ochish»: the source page link of an episode's own rows (surveillance/sources.py)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import duckdb

from xray.contracts.surveillance import Episode
from xray.modules.surveillance import sources

STORED = "https://uzex.uz/home/monitoring?contractid=424896&start=2026-11-05&end=2026-12-04"


def day(n: int) -> date:
    return date(2026, 11, n)


def test_the_link_keeps_the_stored_contract_and_shows_the_days_asked_for() -> None:
    # 424896's maximum: 13 Nov (the day before the rise) to 17 Nov; the page's end is exclusive, so end = 18 Nov
    page = sources.page_for(STORED, day(13), day(17))
    assert page is not None and page.contract_id == "424896"
    assert page.url == "https://uzex.uz/home/monitoring?contractid=424896&start=2026-11-13&end=2026-11-18"
    # another source's page, a page without a numeric contract, or a bare file name gives no link (never a built one)
    assert sources.page_for("https://siat.stat.uz/media/3780.csv", day(13), day(18)) is None
    assert sources.page_for("https://uzex.uz/home/monitoring?contractid=abc", day(13), day(18)) is None
    assert sources.page_for("monitoring_57083_2026-12-03.html", day(13), day(18)) is None
    pages = sources.pages_for([STORED, STORED.replace("424896", "9"), STORED], day(13), day(17))
    assert [p.contract_id for p in pages] == ["9", "424896"]  # one per contract


def _episode(ids: list[str]) -> Episode:
    return Episode(
        id="e1",
        episode_key="k1",
        dataset_id="uzex_monitoring",
        data_class="observed_public",
        series_key="uzex_monitoring|E|p~1|range_max|unknown|exchange|-",
        entity_id="E",
        entity_label="E",
        product_key="p~1",
        price_type="range_max",
        mode="strict",
        before_date=day(13),
        start_date=day(16),
        end_date=day(17),
        before_price=Decimal("11515999"),
        end_price=Decimal("15550999"),
        cumulative_pct=35.04,
        increases=2,
        observed_days=2,
        calendar_days=2,
        missing_trading_days=0,
        status="closed",
        rule_version="3",
        observation_ids=ids,
    )


def test_an_episode_gets_the_pages_of_its_own_rows_or_none() -> None:
    con = duckdb.connect(":memory:")
    con.execute("CREATE SCHEMA obs")
    con.execute(
        "CREATE TABLE obs.observation_evidence (dataset_id VARCHAR, observation_id VARCHAR, event_type VARCHAR,"
        " event_note VARCHAR, event_source VARCHAR, soato VARCHAR, source_column VARCHAR, source_sheet VARCHAR,"
        " source_url VARCHAR)"
    )
    ids = [f"424896:2026-11-{d}:range_max:range_max" for d in (13, 16, 17)]
    con.executemany(
        "INSERT INTO obs.observation_evidence (dataset_id, observation_id, source_url) VALUES ('uzex_monitoring', ?, ?)",
        [(i, STORED) for i in ids],
    )
    [linked, bare] = sources.with_source_pages(con, [_episode(ids), _episode(["other:2026-11-16"])])
    assert [p.url for p in linked.source_pages] == [
        "https://uzex.uz/home/monitoring?contractid=424896&start=2026-11-13&end=2026-11-18"
    ]
    assert bare.source_pages == []
    # a snapshot without the evidence table gives no pages, never an error
    assert sources.with_source_pages(duckdb.connect(":memory:"), [_episode(ids)])[0].source_pages == []

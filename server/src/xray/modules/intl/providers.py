"""The benchmark's entries in session data's registries (README decisions 66 and 69).

market_watch      Provider("intl.benchmark", "intl", "xray.modules.intl.providers:market_watch", fields=("benchmark",))
                  fills the `benchmark` cell of an observed market-watch row with the deviation computed from that very
                  row's series: same dataset, product key and price type as the comparison's domestic side. A row of
                  another dataset (another city, another source) gets nothing, since the deviation is not its value
                  against the benchmark. Demo comparisons are generated from intl_demo, not from any market-watch row,
                  so they are never attached.
quality_findings  the build-time feed of the record-decision queue: fn(con, dataset_id) -> [(rule_id, record_id,
                  detail)], for the observed comparisons whose foreign side is `dataset_id`; rules in quality.QUALITY_RULES.
"""

from __future__ import annotations

from typing import Any

import duckdb

from xray.contracts.intl import DEVIATION_DEFINITION_UZ, DEVIATION_METRIC_ID, IntlBenchmarkRequest
from xray.contracts.observations import MarketWatchBenchmark, MarketWatchRequest, MarketWatchRow
from xray.modules.intl import service
from xray.modules.intl import sources as intl_sources
from xray.modules.intl.quality import QUALITY_RULES, RULE_BY_CODE
from xray.modules.observations.market_watch import ProviderResult


def _has_real_prices(con: duckdb.DuckDBPyConnection) -> bool:
    """Whether the layer holds any verified foreign price: without one, every comparison is a demo one and the
    market-watch cells (non-demo comparisons only) are empty, so nothing needs computing."""
    return con.execute("SELECT 1 FROM intl.price_observations WHERE NOT demo LIMIT 1").fetchone() is not None


def _matched_products(con: duckdb.DuckDBPyConnection, product_ids: set[str]) -> list[str]:
    if not product_ids or not service.has_layer(con) or not _has_real_prices(con):
        return []
    rows = con.execute(
        f"SELECT DISTINCT product_id FROM intl.product_matches WHERE status = 'approved' "
        f"AND product_id IN ({', '.join('?' * len(product_ids))}) ORDER BY 1",
        sorted(product_ids),
    ).fetchall()
    return [r[0] for r in rows]


def market_watch(
    con: duckdb.DuckDBPyConnection, req: MarketWatchRequest, rows: list[MarketWatchRow]
) -> ProviderResult:
    result = ProviderResult()
    observed = {(r.dataset_id, r.product_key, r.price_type): r for r in rows if r.group == "observed"}
    for product_id in _matched_products(con, {r.product_id for r in observed.values()}):
        out = service.benchmarks(con, None, IntlBenchmarkRequest(product_id=product_id))
        for country in intl_sources.COUNTRIES_WITH_SOURCES:
            candidates = [c for c in out.comparisons if not c.demo and c.country == country]
            chosen = service.pick_comparison(con, candidates, None)
            if chosen is None:
                continue
            key = (chosen.domestic.dataset_id, chosen.domestic.product_key or "", chosen.domestic.price_type)
            row = observed.get(key)
            if row is None or row.row_id in result.cells:
                continue
            note = (
                chosen.reasons[0]
                if not chosen.eligible and chosen.reasons
                else (chosen.quality_flags[0].message_uz if chosen.quality_flags else DEVIATION_DEFINITION_UZ)
            )
            result.cells[row.row_id] = {
                "benchmark": MarketWatchBenchmark(
                    benchmark_id=f"{DEVIATION_METRIC_ID}:{chosen.country}:{chosen.foreign.geography_id}",
                    label=f"{chosen.foreign.geography_label} ({chosen.country_label_uz}), {chosen.period:%m.%Y}",
                    deviation_pct=chosen.difference_pct,
                    period=chosen.period,
                    data_class=chosen.data_class,
                    note=note,
                )
            }
    return result


def quality_findings(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, str, str]]:
    source = intl_sources.SOURCES_BY_DATASET.get(dataset_id)
    if source is None or not service.has_layer(con):
        return []
    findings: list[tuple[str, str, str]] = []
    for row in service.quality_items(con, None, source.country):
        if dataset_id not in row.dataset_ids:
            continue
        for flag in row.quality_flags:
            rule = RULE_BY_CODE[flag.code]
            detail = f"{row.product_label}, {row.geography_label}, {row.period:%m.%Y}: {flag.message_uz}"
            findings.append((rule.rule_id, row.comparison_id, detail))
    return sorted(findings)


def quality_rules() -> list[dict[str, Any]]:
    """The rules as session data's feed registry records them in meta.quality_rules."""
    return [
        {"rule_id": r.rule_id, "title": r.title, "classification": r.classification, "severity": r.severity,
         "excludes": r.excludes}
        for r in QUALITY_RULES
    ]  # fmt: skip

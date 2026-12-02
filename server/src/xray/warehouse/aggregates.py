"""Derivation of the ana.* tables from norm.deals (part of the snapshot contract, lead-owned).

The snapshot builder and every test fixture call `build_aggregates`, so an aggregate means the same thing everywhere.

Definitions (exchange registry, one dataset at a time):
  * Base population: `eligible` deals (realized AND reliability_state in accepted / accepted_with_limitations).
    Sensitivity views that include quarantined records query norm.deals directly; they never read ana.*.
  * price      = unit_price_uzs_norm: realized price per normalized unit in UZS (export deals converted at the
                 deal-date rate of the same dataset).
  * start      = start_price_uzs_norm: the seller-posted auction start price per normalized unit.
  * price_median / start_median: deal-weighted medians; price_vwap = sum(amount_uzs) / sum(qty_norm).
  * seller_cv (week): stddev_samp / mean of the sellers' weekly start medians; NULL with fewer than 3 sellers.
  * closed_at_start_share: share of English-auction deals that closed at the start price; NULL without any.
  * Returns: start_lr = ln(start_median / previous observed start_median of the same seller and product_key);
    gap_weeks counts calendar weeks since that observation; only consecutive weeks (gap 1) are "consecutive".
  * Concentration: shares of realized value (and quantity) by seller per quarter; HHI on 0..10000, CR4 in 0..1.
    It describes the exchange-traded registry segment only, never the whole market.
"""

from __future__ import annotations

import duckdb

ELIGIBLE = "eligible"


def build_aggregates(con: duckdb.DuckDBPyConnection, dataset_id: str) -> dict[str, int]:
    params = [dataset_id]
    con.execute(
        """
        INSERT INTO ana.market_day
        SELECT dataset_id, product_key, deal_date,
               count(*), count(DISTINCT seller_inn), count(DISTINCT buyer_inn),
               sum(qty_norm), sum(amount_uzs),
               median(unit_price_uzs_norm), quantile_cont(unit_price_uzs_norm, 0.25),
               quantile_cont(unit_price_uzs_norm, 0.75),
               CAST(sum(amount_uzs) AS DOUBLE) / NULLIF(CAST(sum(qty_norm) AS DOUBLE), 0),
               median(start_price_uzs_norm)
        FROM norm.deals WHERE dataset_id = ? AND eligible
        GROUP BY dataset_id, product_key, deal_date
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.seller_week
        SELECT dataset_id, product_key, seller_inn, week,
               count(*), sum(qty_norm), sum(amount_uzs),
               CAST(sum(amount_uzs) AS DOUBLE) / NULLIF(CAST(sum(qty_norm) AS DOUBLE), 0),
               median(unit_price_uzs_norm), median(start_price_uzs_norm),
               count(DISTINCT buyer_inn),
               avg(CASE WHEN closed_at_start THEN 1.0 ELSE 0.0 END) FILTER (WHERE auction_type = 'english'),
               list(deal_id ORDER BY deal_id)
        FROM norm.deals WHERE dataset_id = ? AND eligible
        GROUP BY dataset_id, product_key, seller_inn, week
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.market_week
        WITH base AS (
            SELECT dataset_id, product_key, week,
                   count(*) AS deals, count(DISTINCT seller_inn) AS sellers, count(DISTINCT buyer_inn) AS buyers,
                   sum(qty_norm) AS qty_norm, sum(amount_uzs) AS value_uzs,
                   median(unit_price_uzs_norm) AS price_median,
                   quantile_cont(unit_price_uzs_norm, 0.25) AS price_p25,
                   quantile_cont(unit_price_uzs_norm, 0.75) AS price_p75,
                   CAST(sum(amount_uzs) AS DOUBLE) / NULLIF(CAST(sum(qty_norm) AS DOUBLE), 0) AS price_vwap,
                   median(start_price_uzs_norm) AS start_median,
                   avg(CASE WHEN closed_at_start THEN 1.0 ELSE 0.0 END) FILTER (WHERE auction_type = 'english')
                       AS closed_at_start_share
            FROM norm.deals WHERE dataset_id = ? AND eligible
            GROUP BY dataset_id, product_key, week
        ), cv AS (
            SELECT dataset_id, product_key, week,
                   CASE WHEN count(*) >= 3 THEN stddev_samp(start_median) / NULLIF(avg(start_median), 0) END AS seller_cv
            FROM ana.seller_week WHERE dataset_id = ?
            GROUP BY dataset_id, product_key, week
        )
        SELECT b.dataset_id, b.product_key, b.week, b.deals, b.sellers, b.buyers, b.qty_norm, b.value_uzs,
               b.price_median, b.price_p25, b.price_p75, b.price_vwap, b.start_median, cv.seller_cv,
               b.closed_at_start_share
        FROM base b LEFT JOIN cv USING (dataset_id, product_key, week)
        """,
        [dataset_id, dataset_id],
    )
    con.execute(
        """
        INSERT INTO ana.market_month
        SELECT dataset_id, product_key, month,
               count(*), count(DISTINCT seller_inn), count(DISTINCT buyer_inn),
               sum(qty_norm), sum(amount_uzs),
               median(unit_price_uzs_norm), quantile_cont(unit_price_uzs_norm, 0.25),
               quantile_cont(unit_price_uzs_norm, 0.75),
               CAST(sum(amount_uzs) AS DOUBLE) / NULLIF(CAST(sum(qty_norm) AS DOUBLE), 0),
               median(start_price_uzs_norm)
        FROM norm.deals WHERE dataset_id = ? AND eligible
        GROUP BY dataset_id, product_key, month
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.seller_week_returns
        SELECT dataset_id, product_key, seller_inn, week, prev_week,
               CAST(datediff('week', prev_week, week) AS INTEGER) AS gap_weeks,
               CASE WHEN prev_start > 0 AND start_median > 0 THEN ln(start_median / prev_start) END,
               CASE WHEN prev_price > 0 AND price_median > 0 THEN ln(price_median / prev_price) END,
               coalesce(datediff('week', prev_week, week) = 1, false)
        FROM (
            SELECT *,
                   lag(week) OVER w AS prev_week,
                   lag(start_median) OVER w AS prev_start,
                   lag(price_median) OVER w AS prev_price
            FROM ana.seller_week WHERE dataset_id = ?
            WINDOW w AS (PARTITION BY dataset_id, product_key, seller_inn ORDER BY week)
        )
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.region_month
        SELECT dataset_id, product_key, region_id, month,
               count(*), count(DISTINCT seller_inn), sum(qty_norm), sum(amount_uzs),
               median(unit_price_uzs_norm),
               CAST(sum(amount_uzs) AS DOUBLE) / NULLIF(CAST(sum(qty_norm) AS DOUBLE), 0)
        FROM norm.deals WHERE dataset_id = ? AND eligible
        GROUP BY dataset_id, product_key, region_id, month
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.seller_quarter_share
        SELECT dataset_id, product_key, quarter, seller_inn, deals, value_uzs, qty_norm,
               CAST(value_uzs AS DOUBLE) / NULLIF(CAST(sum(value_uzs) OVER q AS DOUBLE), 0),
               CAST(qty_norm AS DOUBLE) / NULLIF(CAST(sum(qty_norm) OVER q AS DOUBLE), 0)
        FROM (
            SELECT dataset_id, product_key, quarter, seller_inn, count(*) AS deals,
                   sum(amount_uzs) AS value_uzs, sum(qty_norm) AS qty_norm
            FROM norm.deals WHERE dataset_id = ? AND eligible
            GROUP BY dataset_id, product_key, quarter, seller_inn
        )
        WINDOW q AS (PARTITION BY dataset_id, product_key, quarter)
        """,
        params,
    )
    con.execute(
        """
        INSERT INTO ana.concentration_quarter
        WITH s AS (
            SELECT *, row_number() OVER (PARTITION BY dataset_id, product_key, quarter ORDER BY share_value DESC,
                                         seller_inn) AS rv,
                      row_number() OVER (PARTITION BY dataset_id, product_key, quarter ORDER BY share_qty DESC,
                                         seller_inn) AS rq
            FROM ana.seller_quarter_share WHERE dataset_id = ?
        ), b AS (
            SELECT dataset_id, product_key, quarter, buyer_inn, sum(amount_uzs) AS v
            FROM norm.deals WHERE dataset_id = ? AND eligible
            GROUP BY dataset_id, product_key, quarter, buyer_inn
        ), bh AS (
            SELECT dataset_id, product_key, quarter, count(*) AS buyers,
                   sum(power(CAST(v AS DOUBLE) / NULLIF(CAST(tot AS DOUBLE), 0), 2)) * 10000 AS buyer_hhi
            FROM (SELECT *, sum(v) OVER (PARTITION BY dataset_id, product_key, quarter) AS tot FROM b)
            GROUP BY dataset_id, product_key, quarter
        )
        SELECT s.dataset_id, s.product_key, s.quarter, count(*) AS sellers, any_value(bh.buyers),
               sum(power(s.share_value, 2)) * 10000, sum(s.share_value) FILTER (WHERE s.rv <= 4),
               sum(power(s.share_qty, 2)) * 10000, sum(s.share_qty) FILTER (WHERE s.rq <= 4),
               any_value(bh.buyer_hhi)
        FROM s JOIN bh USING (dataset_id, product_key, quarter)
        GROUP BY s.dataset_id, s.product_key, s.quarter
        """,
        [dataset_id, dataset_id],
    )
    con.execute(
        """
        INSERT INTO ana.market_activity_week
        SELECT dataset_id, week,
               count(*),
               count(*) FILTER (WHERE is_realized),
               count(*) FILTER (WHERE NOT is_realized),
               coalesce(sum(amount_uzs) FILTER (WHERE eligible), 0),
               count(DISTINCT seller_inn) FILTER (WHERE eligible),
               count(DISTINCT buyer_inn) FILTER (WHERE eligible),
               count(DISTINCT product_key) FILTER (WHERE eligible)
        FROM norm.deals WHERE dataset_id = ?
        GROUP BY dataset_id, week
        """,
        params,
    )
    counts = {}
    for table in (
        "market_day",
        "market_week",
        "market_month",
        "seller_week",
        "seller_week_returns",
        "region_month",
        "seller_quarter_share",
        "concentration_quarter",
        "market_activity_week",
    ):
        result = con.execute(f"SELECT count(*) FROM ana.{table} WHERE dataset_id = ?", params).fetchone()
        counts[table] = int(result[0]) if result else 0
    return counts

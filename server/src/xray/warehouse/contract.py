"""DuckDB analytical snapshot contract (version below). The snapshot builder must create exactly these tables; the
analytics, screening, network and AI modules read only these tables. A snapshot is immutable once built.

Layers inside one snapshot file:
  meta.*    what went in: datasets, files and checksums, quality rules and findings, column profiles
  raw.*     source records verbatim (all VARCHAR) with file id and line number: the lineage anchor
  norm.*    typed, validated observations and dimensions; money as DECIMAL
  ana.*     derived aggregates for the exchange registry (eligible, realized, by product_key)
  ref.*     real public reference series (SIAT, uzex.uz monitoring, narxtahlil, CBU)
  retail.*  daily retail observations in the AI-11 input contract (authorized exports or synthetic evaluation)
  fiscal.*  projection of fiscal receipt line items with their reliability state (from PostgreSQL)

Conventions:
  * `dataset_id` is on every observation row; analyses filter by one dataset and never mix provenance classes.
  * product_key = "<product_id>~<8 hex>" where the hash covers product_id, the comparability spec (variant, grade,
    class, marka, size, type, segment, form) and the normalized unit. Observations with different product_keys are
    never compared as the same product. Labels live in norm.product_keys.
  * Normalized units: t (mass, kg converted), l, pcs, m, m2, m3. Litres and tonnes are never converted (no density).
  * Prices *_norm are UZS per normalized unit (DOUBLE, statistical); exact amounts are DECIMAL.
  * week = Monday (ISO), month/quarter = first day. Dates are Asia/Tashkent calendar dates.
"""

from __future__ import annotations

import duckdb

CONTRACT_VERSION = "1.0.0"

SCHEMAS = ("meta", "raw", "norm", "ana", "ref", "retail", "fiscal")

DDL: tuple[str, ...] = (
    # ------------------------------------------------------------------------------------------------ meta
    """CREATE TABLE meta.snapshot (snapshot_id VARCHAR NOT NULL, built_at TIMESTAMPTZ NOT NULL,
        code_version VARCHAR NOT NULL, contract_version VARCHAR NOT NULL, inputs JSON NOT NULL, params JSON NOT NULL)""",
    """CREATE TABLE meta.datasets (dataset_id VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, label VARCHAR NOT NULL,
        provenance VARCHAR NOT NULL, observation_kind VARCHAR NOT NULL, coverage_start DATE, coverage_end DATE,
        rows BIGINT NOT NULL, notes JSON NOT NULL)""",
    # observation_kind: executed_transactions | posted_offer_prices | average_market_prices | exchange_price_range
    #                   | district_retail_prices | exchange_rates | retail_observations | fiscal_line_items
    """CREATE TABLE meta.source_files (file_id VARCHAR PRIMARY KEY, dataset_id VARCHAR NOT NULL, name VARCHAR NOT NULL,
        sha256 VARCHAR NOT NULL, bytes BIGINT NOT NULL, rows BIGINT NOT NULL, columns JSON NOT NULL,
        encoding VARCHAR NOT NULL, origin_ref VARCHAR)""",
    """CREATE TABLE meta.quality_rules (rule_id VARCHAR NOT NULL, dataset_id VARCHAR NOT NULL, title VARCHAR NOT NULL,
        classification VARCHAR NOT NULL, severity VARCHAR NOT NULL, excludes BOOLEAN NOT NULL, violations BIGINT NOT NULL,
        note VARCHAR, PRIMARY KEY (rule_id, dataset_id))""",
    # classification: A verified_invalid | B suspicious | C legitimate_unusual | D incomplete | E unverified_rule
    """CREATE TABLE meta.quality_findings (rule_id VARCHAR NOT NULL, dataset_id VARCHAR NOT NULL,
        record_id VARCHAR NOT NULL, detail VARCHAR, decision VARCHAR, decision_at TIMESTAMPTZ,
        resulting_state VARCHAR NOT NULL)""",
    """CREATE TABLE meta.column_profiles (dataset_id VARCHAR NOT NULL, table_name VARCHAR NOT NULL,
        column_name VARCHAR NOT NULL, data_type VARCHAR NOT NULL, non_null BIGINT NOT NULL, nulls BIGINT NOT NULL,
        distinct_count BIGINT, min_value VARCHAR, max_value VARCHAR, examples JSON)""",
    # ------------------------------------------------------------------------------------------------ raw
    # raw.registry_* keep every CSV column verbatim (VARCHAR, original Russian headers) plus _file_id and _line
    # (1-based data line, header excluded). Created by the builder with read_csv(all_varchar=true).
    # ------------------------------------------------------------------------------------------------ norm
    """CREATE TABLE norm.regions (region_id VARCHAR PRIMARY KEY, name_uz VARCHAR NOT NULL, name_ru VARCHAR NOT NULL,
        name_uzc VARCHAR NOT NULL, iso_3166_2 VARCHAR NOT NULL)""",
    """CREATE TABLE norm.products (product_id VARCHAR PRIMARY KEY, name_uz VARCHAR NOT NULL, name_ru VARCHAR NOT NULL,
        name_uzc VARCHAR NOT NULL, tnved VARCHAR, product_group VARCHAR, category VARCHAR, industry VARCHAR)""",
    """CREATE TABLE norm.product_keys (product_key VARCHAR PRIMARY KEY, dataset_id VARCHAR NOT NULL,
        product_id VARCHAR NOT NULL, label_uz VARCHAR NOT NULL, label_ru VARCHAR NOT NULL, spec JSON NOT NULL,
        unit VARCHAR NOT NULL, price_unit_label VARCHAR NOT NULL, segment VARCHAR NOT NULL, contract_form VARCHAR NOT NULL,
        raw_spellings JSON NOT NULL, n_deals BIGINT NOT NULL, n_sellers INTEGER NOT NULL, first_date DATE,
        last_date DATE, comparability_notes JSON NOT NULL)""",
    """CREATE TABLE norm.participants (dataset_id VARCHAR NOT NULL, inn VARCHAR NOT NULL, name VARCHAR NOT NULL,
        region_id VARCHAR, activity VARCHAR, role VARCHAR NOT NULL, vat_payer BOOLEAN, name_strict VARCHAR NOT NULL,
        name_loose VARCHAR NOT NULL, PRIMARY KEY (dataset_id, inn))""",
    """CREATE TABLE norm.brokers (dataset_id VARCHAR NOT NULL, broker_code VARCHAR NOT NULL, name VARCHAR NOT NULL,
        inn VARCHAR, region_id VARCHAR, PRIMARY KEY (dataset_id, broker_code))""",
    """CREATE TABLE norm.contracts (dataset_id VARCHAR NOT NULL, contract_id VARCHAR NOT NULL, product_id VARCHAR NOT NULL,
        product_key VARCHAR NOT NULL, product_name_raw VARCHAR NOT NULL, seller_inn VARCHAR NOT NULL,
        region_id VARCHAR, currency VARCHAR NOT NULL, base_price DECIMAL(18,2), lot_size DECIMAL(18,3) NOT NULL,
        unit_raw VARCHAR NOT NULL, auction_type VARCHAR NOT NULL, segment VARCHAR NOT NULL, contract_form VARCHAR NOT NULL,
        payment_term_days INTEGER, delivery_term_days INTEGER, delivery_basis VARCHAR, packaging VARCHAR,
        registered_date DATE, valid_until DATE, _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL,
        PRIMARY KEY (dataset_id, contract_id))""",
    """CREATE TABLE norm.fx_rates (dataset_id VARCHAR NOT NULL, rate_date DATE NOT NULL, currency VARCHAR NOT NULL,
        rate DECIMAL(18,6) NOT NULL, PRIMARY KEY (dataset_id, rate_date, currency))""",
    """CREATE TABLE norm.deals (
        dataset_id VARCHAR NOT NULL, deal_id VARCHAR NOT NULL,
        deal_date DATE NOT NULL, deal_ts TIMESTAMP NOT NULL, week DATE NOT NULL, month DATE NOT NULL, quarter DATE NOT NULL,
        auction_type VARCHAR NOT NULL, segment VARCHAR NOT NULL, contract_form VARCHAR NOT NULL,
        status VARCHAR NOT NULL, is_realized BOOLEAN NOT NULL,
        contract_id VARCHAR NOT NULL, product_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL,
        seller_inn VARCHAR NOT NULL, buyer_inn VARCHAR NOT NULL, seller_broker VARCHAR NOT NULL, buyer_broker VARCHAR NOT NULL,
        region_id VARCHAR NOT NULL, buyer_region_id VARCHAR,
        lots BIGINT NOT NULL, lot_size DECIMAL(18,3) NOT NULL, unit_raw VARCHAR NOT NULL,
        qty_units DECIMAL(24,3) NOT NULL, qty_norm DECIMAL(24,6) NOT NULL,
        currency VARCHAR NOT NULL, amount DECIMAL(18,2) NOT NULL, fx_rate DECIMAL(18,6), amount_uzs DECIMAL(24,2) NOT NULL,
        start_price DECIMAL(18,2) NOT NULL, start_price_uzs_norm DOUBLE NOT NULL, unit_price_uzs_norm DOUBLE NOT NULL,
        price_to_start DOUBLE NOT NULL, closed_at_start BOOLEAN NOT NULL,
        paid_date DATE, delivered_date DATE, delivered_lots BIGINT,
        reliability_state VARCHAR NOT NULL, eligible BOOLEAN NOT NULL, limitation_codes VARCHAR[] NOT NULL,
        _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL, _row_sha256 VARCHAR NOT NULL,
        PRIMARY KEY (dataset_id, deal_id))""",
    # status: new | unsigned | concluded | awaiting_payment | paid | executed | partial | annulled
    # reliability_state: accepted | accepted_with_limitations | quarantined | rejected
    # eligible = is_realized AND reliability_state IN (accepted, accepted_with_limitations)
    # ------------------------------------------------------------------------------------------------ ana
    """CREATE TABLE ana.market_day (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, day DATE NOT NULL,
        deals BIGINT NOT NULL, sellers INTEGER NOT NULL, buyers INTEGER NOT NULL, qty_norm DECIMAL(24,6) NOT NULL,
        value_uzs DECIMAL(24,2) NOT NULL, price_median DOUBLE, price_p25 DOUBLE, price_p75 DOUBLE, price_vwap DOUBLE,
        start_median DOUBLE, PRIMARY KEY (dataset_id, product_key, day))""",
    """CREATE TABLE ana.market_week (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, week DATE NOT NULL,
        deals BIGINT NOT NULL, sellers INTEGER NOT NULL, buyers INTEGER NOT NULL, qty_norm DECIMAL(24,6) NOT NULL,
        value_uzs DECIMAL(24,2) NOT NULL, price_median DOUBLE, price_p25 DOUBLE, price_p75 DOUBLE, price_vwap DOUBLE,
        start_median DOUBLE, seller_cv DOUBLE, closed_at_start_share DOUBLE,
        PRIMARY KEY (dataset_id, product_key, week))""",
    # seller_cv: coefficient of variation across sellers' weekly median start prices (needs >= 3 sellers, else NULL)
    """CREATE TABLE ana.market_month (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, month DATE NOT NULL,
        deals BIGINT NOT NULL, sellers INTEGER NOT NULL, buyers INTEGER NOT NULL, qty_norm DECIMAL(24,6) NOT NULL,
        value_uzs DECIMAL(24,2) NOT NULL, price_median DOUBLE, price_p25 DOUBLE, price_p75 DOUBLE, price_vwap DOUBLE,
        start_median DOUBLE, PRIMARY KEY (dataset_id, product_key, month))""",
    """CREATE TABLE ana.seller_week (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, seller_inn VARCHAR NOT NULL,
        week DATE NOT NULL, deals BIGINT NOT NULL, qty_norm DECIMAL(24,6) NOT NULL, value_uzs DECIMAL(24,2) NOT NULL,
        price_vwap DOUBLE NOT NULL, price_median DOUBLE NOT NULL, start_median DOUBLE NOT NULL, buyers INTEGER NOT NULL,
        closed_at_start_share DOUBLE, deal_ids VARCHAR[] NOT NULL,
        PRIMARY KEY (dataset_id, product_key, seller_inn, week))""",
    """CREATE TABLE ana.seller_week_returns (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL,
        seller_inn VARCHAR NOT NULL, week DATE NOT NULL, prev_week DATE, gap_weeks INTEGER,
        start_lr DOUBLE, price_lr DOUBLE, consecutive BOOLEAN NOT NULL,
        PRIMARY KEY (dataset_id, product_key, seller_inn, week))""",
    # start_lr = ln(start_median / previous observed start_median); consecutive = (gap_weeks = 1)
    """CREATE TABLE ana.region_month (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, region_id VARCHAR NOT NULL,
        month DATE NOT NULL, deals BIGINT NOT NULL, sellers INTEGER NOT NULL, qty_norm DECIMAL(24,6) NOT NULL,
        value_uzs DECIMAL(24,2) NOT NULL, price_median DOUBLE, price_vwap DOUBLE,
        PRIMARY KEY (dataset_id, product_key, region_id, month))""",
    """CREATE TABLE ana.seller_quarter_share (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL,
        quarter DATE NOT NULL, seller_inn VARCHAR NOT NULL, deals BIGINT NOT NULL, value_uzs DECIMAL(24,2) NOT NULL,
        qty_norm DECIMAL(24,6) NOT NULL, share_value DOUBLE NOT NULL, share_qty DOUBLE NOT NULL,
        PRIMARY KEY (dataset_id, product_key, quarter, seller_inn))""",
    """CREATE TABLE ana.concentration_quarter (dataset_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL,
        quarter DATE NOT NULL, sellers INTEGER NOT NULL, buyers INTEGER NOT NULL, hhi_value DOUBLE NOT NULL,
        cr4_value DOUBLE NOT NULL, hhi_qty DOUBLE NOT NULL, cr4_qty DOUBLE NOT NULL, buyer_hhi_value DOUBLE NOT NULL,
        PRIMARY KEY (dataset_id, product_key, quarter))""",
    # HHI on the 0..10000 scale from exchange-traded shares only: it describes the registry segment, not the market.
    """CREATE TABLE ana.market_activity_week (dataset_id VARCHAR NOT NULL, week DATE NOT NULL, deals BIGINT NOT NULL,
        realized_deals BIGINT NOT NULL, annulled_deals BIGINT NOT NULL, value_uzs DECIMAL(24,2) NOT NULL,
        sellers INTEGER NOT NULL, buyers INTEGER NOT NULL, products INTEGER NOT NULL, PRIMARY KEY (dataset_id, week))""",
    # ------------------------------------------------------------------------------------------------ ref
    """CREATE TABLE ref.series (series_id VARCHAR PRIMARY KEY, dataset_id VARCHAR NOT NULL, provenance VARCHAR NOT NULL,
        label_uz VARCHAR NOT NULL, label_ru VARCHAR, label_en VARCHAR, unit VARCHAR NOT NULL, currency VARCHAR NOT NULL,
        freq VARCHAR NOT NULL, region_id VARCHAR, district VARCHAR, seller_label VARCHAR, price_type VARCHAR NOT NULL,
        product_hint VARCHAR, source_url VARCHAR, notes JSON NOT NULL)""",
    # price_type: average_retail | exchange_min | exchange_max | district_retail ; product_hint: norm.products id
    # when the mapping is defensible, else NULL. Retail category averages are context, never a seller control group.
    """CREATE TABLE ref.observations (series_id VARCHAR NOT NULL, period DATE NOT NULL, value DECIMAL(18,4),
        is_missing BOOLEAN NOT NULL, raw_value VARCHAR, _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL,
        PRIMARY KEY (series_id, period))""",
    """CREATE TABLE ref.fx_rates (dataset_id VARCHAR NOT NULL, rate_date DATE NOT NULL, currency VARCHAR NOT NULL,
        rate DECIMAL(18,6) NOT NULL, source_url VARCHAR, _file_id VARCHAR NOT NULL, PRIMARY KEY (dataset_id, rate_date, currency))""",
    # ------------------------------------------------------------------------------------------------ retail
    """CREATE TABLE retail.observations (dataset_id VARCHAR NOT NULL, provenance VARCHAR NOT NULL,
        observation_date DATE NOT NULL, region_id VARCHAR NOT NULL, seller_id VARCHAR NOT NULL, branch_id VARCHAR NOT NULL,
        owner_id VARCHAR, sku VARCHAR NOT NULL, pack_qty DECIMAL(18,3) NOT NULL, pack_unit VARCHAR NOT NULL,
        price_uzs DECIMAL(18,2) NOT NULL, promo VARCHAR NOT NULL, source VARCHAR NOT NULL, source_row_id VARCHAR NOT NULL,
        eligible BOOLEAN NOT NULL, exclusion_reason VARCHAR, _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL)""",
    # promo: yes | no | unknown. One row per accepted (dataset, seller, branch, sku, pack, date); conflicts excluded.
    """CREATE TABLE retail.quality (dataset_id VARCHAR NOT NULL, source_row_id VARCHAR NOT NULL, rule_id VARCHAR NOT NULL,
        detail VARCHAR, _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL)""",
    # ------------------------------------------------------------------------------------------------ fiscal
    """CREATE TABLE fiscal.line_items (receipt_id VARCHAR NOT NULL, line_id VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
        provenance VARCHAR NOT NULL, purchased_at TIMESTAMPTZ NOT NULL, purchased_date DATE NOT NULL,
        merchant_id VARCHAR NOT NULL, branch_id VARCHAR, region_id VARCHAR, product_key VARCHAR,
        classification_code VARCHAR, quantity DECIMAL(18,3) NOT NULL, unit VARCHAR NOT NULL, unit_price DECIMAL(18,2) NOT NULL,
        line_total DECIMAL(18,2) NOT NULL, reliability_state VARCHAR NOT NULL, eligible BOOLEAN NOT NULL,
        PRIMARY KEY (line_id))""",
)


def create_contract_tables(con: duckdb.DuckDBPyConnection) -> None:
    """Create every contract schema and table in an empty DuckDB database (builder and test fixtures)."""
    for schema in SCHEMAS:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    for statement in DDL:
        con.execute(statement)


def contract_tables() -> list[str]:
    names = []
    for statement in DDL:
        head = statement.split("(", 1)[0]
        names.append(head.replace("CREATE TABLE", "").strip())
    return names

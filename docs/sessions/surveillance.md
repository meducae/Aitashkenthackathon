# Session `surveillance`: the daily surveillance engine (directive 04, stage B)

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`. Branch `session/surveillance`.

## Goal
Automate the analysts' spreadsheet. Show seller × date prices, red marks for documented conditions, consecutive
increases, increase start dates and episodes, and signals an analyst can open and verify from the source rows. A
judge uploads a CSV and recomputes a card from its rows.

## Your files
`server/src/xray/modules/surveillance/**` (router, service, engine, jobs, cli, excel export) and
`server/tests/surveillance/**`.

## Contracts you implement
- `server/src/xray/contracts/surveillance.py`, which holds the endpoints, models and fixed formulas.
- Tables `ana.monitoring_rules`, `ana.price_episodes` and `ana.signals` (kinds in `db/schema/ana.py`), plus
  `ana.screening_runs` for run bookkeeping.
- Read `obs.price_observations`, `obs.entities`, `obs.trading_calendar`, `obs.monitored_products` and
  `reg.monitoring_requirements` / `reg.reference_rates` from PostgreSQL.

## Engine (04 `uzex_daily_surveillance_engine`; tests first)
- **Series:**
  - One series = dataset × entity × product_key × price_type × unit × market and contract type. Price types are never
    mixed; range_min and range_max are separate series and never averaged.
  - Changes are measured between consecutive observed trading days: r = 100·(P_t/P_prev − 1), plus the absolute change.
  - A missing observation on a trading day is `missing`, never `unchanged`. Non-trading days are not stable days.
    No forward fill.
- **Episodes:** three modes, `strict`, `non_decreasing` and `flat_interrupted`, with a minimum-move threshold.
  - Start = first increase after the last non-increase. Each episode records the before-price,
    R = 100·(P_end/P_before − 1) (never a sum), increases, observed days, calendar days and missing trading days.
  - Status is ongoing or closed. Repeated episodes are counted.
- **Signals** (versioned thresholds in `ana.monitoring_rules`; default rule versions are documented and seeded):
  - SUDDEN_PRICE_INCREASE, PERSISTENT_PRICE_INCREASE, STRUCTURAL_PRICE_CHANGE (reuse the change-point method if
    `screening/stats` provides one; otherwise implement PELT with ruptures in your module), ABNORMAL_MARKET_DEVIATION
    (against a benchmark of comparable series, excluding the entity itself), OFFERED_SUPPLY_REDUCTION and
    UNUSUAL_AUCTION_PREMIUM (only where supply or start-versus-final prices exist; today that is the synthetic
    registry), INSUFFICIENT_DATA.
  - **SHARP_PRICE_SWING:** a 30-day rise ≥ the CBU base rate in force (Nizom approved by resolution No. 716, point 3:
    "716-son qaror bilan tasdiqlangan Nizomning 3-bandi" as legal_basis). The law speaks of the goods' price;
    applying it per enterprise-product series is the team's analytical application, and the method text and UI say so. If the base rate is not stored, the rule reports INSUFFICIENT_DATA and never
    guesses a rate.
  - Every signal carries:
    - observed values, start date, supporting observation ids;
    - specification and seller label;
    - method, threshold, baseline, data quality;
    - alternative explanations, each with an honest status;
    - an Uzbek recommendation.
  - Signals are leads, never violations.
- **Matrix API:** server-side paging and sorting; legend items with their exact conditions; red only for flagged
  conditions, always with text.
- **Excel export:** `matrix.xlsx` with exactly the applied filters, the data class and source attribution
  (uzex.uz requires a link), and formulas disabled.
- **`POST /surveillance/verify-upload`:** runs the same engine on an uploaded price observation CSV v1 (the format is
  defined by session `data` in `docs/data/PRICE_OBSERVATION_CSV.md`; coordinate through the lead if it is not there
  yet). It returns episodes and signals with line-level lineage, so the card can be recomputed from the rows.
- **Run job:** `POST /surveillance/runs` computes episodes and signals for a dataset from the current snapshot and
  stores them with rule versions.

## Data available
- The fixture snapshot (`xray.warehouse.testing.build_fixture_snapshot`) has a daily range dataset
  `fixture_uzex_daily` with a documented ground truth: a strict 5-day episode for E1, an 8% jump for E2, a 5-day gap
  for E3, a reduction for E4 and a holiday. Use it for exact tests.
- Real data arrives from session `data`: uzex.uz sugar, 2 sellers, daily min/max for 2024. Your dataset-marked tests
  run when it is merged.

## Done when
- Every rule and episode mode has exact tests on the fixture, including missing-day and holiday handling, reductions,
  stable prices and no double counting.
- Matrix, episodes, signals, export and verify-upload endpoints pass router tests (permissions, 422).
- The latency of a matrix page on the fixture is measured.
- Commit, then message the lead.

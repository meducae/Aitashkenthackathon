# Hypothesis capability matrix (directive 07)

Owner: session `hypotheses`. Status of 2026-12-02, written before the engine and audited against the code it names.
Binding rules: README decisions 13 and 17–26. A hypothesis is never "true" or "false": an evaluation has an
**evaluation status** (`NOT_APPLICABLE`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `EVALUATED`, `FAILED`) and, only when
`EVALUATED`, an **evidence assessment** (`SUPPORTING_EVIDENCE`, `CONSISTENT_WITH_AVAILABLE_DATA`, `MIXED_EVIDENCE`,
`CONTRADICTING_EVIDENCE`, `INCONCLUSIVE`). No probabilities, no confidence percentages, no scores; evidence requests
carry an ordinal rank with its reason.

## Datasets the engine can read

Facts from the snapshot `snp_20261202T101516_0ac590` (contract 2.3.0) and the `session/data` branch at `f77ff8e`. The
engine reads only `obs.*`, `meta.*`, `norm.product_keys`, `ref.product_mappings`, `ref.ownership_links` and case
records; dataset ids are data, never hard-coded in an evaluator.

| Id (this doc) | Dataset id | Class | What it is | Usable history today |
|---|---|---|---|---|
| UZEX-OW | `uzex_monitoring` (and later `uzex_weekly_quotes`) | `observed_public` | uzex.uz daily min and max per contract and seller (`range_min`, `range_max`, never averaged); weekly quotes (`exchange_quote`, product level). No quantities, no start or executed prices, no bidders. | Open 4-week window only (decision 13): a document fetched on day D gives dates ≥ D − 28; the 2024 file is quarantined. History grows forward from the daily archive. |
| NXS | `narxstat_weekly` (decision 21; today's district file is `narxtahlil_districts`) | `aggregated_observations` | Weekly regional and district averages (`district_average`), unit not stated. Aggregates, not enterprises. | `narxtahlil_districts`: 3 weeks, 9 product keys, 3 districts. NarxStat files: file import, no live API. |
| SIAT | `siat_3780` | `aggregated_observations` | Monthly average market prices in Tashkent (`average_market`, so‘m per kg, litre or 10 pcs as named). Category averages: never a seller control group. | 2013-01 to 2026-10, 41 product keys (5,481 rows). |
| CBU-FX | `cbu_rates` | `observed_public` | Official USD/UZS (`obs.factor_observations`, `usd_uzs`). | 3 days (2024-07-08 to 2024-07-10). Needs the daily archive (session data). |
| CBU-BR | `cbu_base_rate` | `observed_public` | CBU base rate, % a year (`cbu_base_rate`). Monetary context; not a price index. | 2020-01-01 to 2026-11-23. |
| REG | `uzex_registry_sample` | `synthetic_evaluation` | The organizer's 500,000 invented exchange deals: `initial_offered` and `executed` per seller and day, sold quantity, auction type, lots, contract terms, own USD rates. | 2022-01-03 to 2026-10-30. **Synthetic evaluation mode only**, sellers as codes, never market or retail prices. |
| CSV | `csv_<sha8>` (source `price_observation_csv`) | declared at upload | Price observation CSV v1: date, entity, owner, product, spec, unit, price type, price, quantity, region. No promotion column. | Whatever a user uploads; one class per file. |
| RCPT | fiscal path b (session `fiscal`) | `observed_public` | Receipts entered by analysts from the official receipt page: analyst-submitted samples, not a census. Corrections and refunds are records of their own. | Only where present (decision 20). No bulk receipt access. |
| CASE | case records (`inv.*`) and analyst evidence (this engine) | as declared | Documents and structured records an authorized analyst attaches (promotion records, cost documents, ownership documents, store locations), each with its sha256. | Only what analysts attach. |

Not available and never assumed: Soliq bulk fiscal receipts, FAIR PRICE microdata, enterprise procurement costs,
margins, market shares, internal commercial records, store coordinates, an official CPI series, promotion calendars.

## Events (MarketEvent sources)

| Event source | Code reused | Event types |
|---|---|---|
| Surveillance signals | `ana.signals` via `surveillance/detectors.py` (sudden, persistent, sharp swing, deviation, supply, premium, structural, insufficient data) | sudden/persistent increase, structural change point, abnormal benchmark deviation, offered supply reduction, unusual auction premium, data integrity anomaly |
| Surveillance episodes | `ana.price_episodes` (`surveillance/engine.py`, R = 100 (P_end / P_before − 1)) | persistent price increase, unusual price decrease |
| Screening signals | `ana.signals` from `screening/signals` (`group_sync`, `price_similarity`, `repeated_parallel_movement`, `change_point`, `dispersion_drop`, `auction_competition`) | repeated parallel movements, structural change point, regional divergence |
| Analyst interval | `obs.price_observations` read directly (dataset × product_key × price_type × entity or market) | analyst-selected historical interval |
| Simulation run | simulation run observations (session `simulation`), class `simulation_output` | simulated economic scenario (never mixed with observed events) |

Every event keeps its `source_observation_ids` (`obs.price_observations.observation_id`) and the dataset versions
(snapshot id, file sha256s), so each point opens `/sources/lineage`. An event without traceable observations is
rejected (`event_untraceable`).

## Matrix

Legend for "Today": **observed** = runs on real observed data now; **observed when** = the method is built and
real data will qualify once the named history exists (today it returns `INSUFFICIENT_DATA` naming the gap);
**synthetic / simulation only** = runs only in synthetic evaluation mode, on test fixtures or labelled simulation
output; **needs data** = no source exists; the engine returns `INSUFFICIENT_DATA` with exact evidence requests.

| H | Hypothesis | Today | Datasets it can use | Methods reused | INSUFFICIENT_DATA when (exact) |
|---|---|---|---|---|---|
| H01 | Common wholesale cost shock | observed when (SIAT × UZEX-OW history); synthetic: REG has no retail level, so H01 is `NOT_APPLICABLE` for its exchange series | target: a `retail` series (SIAT, NXS, CSV `retail_shelf`); wholesale index: `exchange`/`wholesale` prices of the same `product_id` in a compatible class (UZEX-OW, CSV) | `explanation/engine.py` (`explain`, factor `wholesale_price` via `market_dna.estimate.wholesale_levels`), `stats/drivers.py` (`lagged_design`, `rolling_origin_errors`, HAC, `cumulative_contribution`, one-SE lag rule) | target series is not retail (→ `NOT_APPLICABLE`); fewer than 24 usable Δlog rows before the event at the analysis frequency (+ up to 3 monthly / 4 weekly / 5 daily lags); no wholesale price of the same `product_id` in a compatible class; wholesale driver not identifiable (< 24 changes, < 5 informative changes, or a constant drift); a wholesale value missing in an event step; condition number > 1e6. Today: SIAT monthly sugar × UZEX-OW ≤ 28 days gives < 24 monthly wholesale changes. |
| H02 | Exchange-rate transmission | observed when CBU-FX covers ≥ 24 periods + lags before the event (SIAT monthly from 2013 qualifies then); synthetic: REG with its own rates | target: any price series; factor `usd_uzs` of the same class family (CBU-FX for observed, REG's own rates for REG) | `explanation/engine.py` factor `usd_uzs` (joint with wholesale: partial effects), `stats/drivers.py` `asymmetry` (positive vs negative shocks, ≥ 8 each), lag profile | fewer than 24 usable rows with the rate observed (+ lags); rate not identifiable (as H01); fewer than 8 positive or 8 negative rate changes (asymmetry test only: `NOT_EVALUATED` for that test). No product-specific import exposure exists: always a stated limitation, never assumed. Today: CBU-FX has 3 days. |
| H03 | General inflationary pressure | needs data (decision 19) | none until an official CPI series is ingested with URL, date and sha256 | (would use the explanation engine's `inflation` driver) | always, until `obs.factor_observations` holds a `cpi_*` series of the observed family; the request names stat.uz / SIAT CPI and the circularity disclosure (the product is in the index). CBU-BR is not a price index and is never used as one. |
| H04 | Supply reduction or disruption | observed when an open-window UZEX source carries offered or sold quantities; synthetic: REG (sold quantity only) | `obs.supply_observations` (`offered_qty`, `sold_qty`) of the event's dataset; UZEX-OW window only (decision 18) | `surveillance/detectors.py` `supply_signals`, `stats/structural.py` (quantity change points), co-movement of quantity and price changes | no supply rows for the event's product and dataset; `offered_qty` absent (then offered supply, executed sales and unmet demand cannot be told apart: at most `INCONCLUSIVE` from sold quantities, never support from sales volume alone); fewer than 8 pre-event periods with quantities; for UZEX-OW, a baseline needing more than the open window (named with its dates). Today: UZEX-OW has no quantities. |
| H05 | Seasonal demand change | observed (SIAT monthly 2013–2026) | monthly or weekly series with ≥ 2 full years and every calendar month observed ≥ 2 times before the event (SIAT, NXS once ≥ 104 weeks) | `explanation/engine.py` `seasonal_profile` (calendar-month effects on macro residuals, F-test), `stats/context.py` `seasonality_test` | fewer than 24 monthly (104 weekly) observations before the event; a calendar month observed < 2 times; daily-only series shorter than two years. Moving holidays (Ramazon, Qurbon hayiti) are not modelled until a dated holiday calendar with a source is stored: always a limitation and an evidence request; Navro‘z (21 March) is a fixed calendar date inside the March effect. |
| H06 | Promotion expiration or commercial adjustment | needs data on real sources; evaluated on fixtures and when promotion records exist | `obs.price_observations.promo` (retail rows), RCPT (discount lines, where present), CASE promotion records (regular price, promotional price, period, product, seller) | `retail_sync.prepare` promo handling (pairs touching a promotion are excluded), matched-product comparison | no promotion status for the event's product and seller in the event window and the baseline (`promo` absent or `unknown`, no promotion record): `INSUFFICIENT_DATA`, never contradicted. |
| H07 | Product composition or package change | observed (all datasets) | `obs.price_observations` (`product_key`, `spec_label`, `unit`, `price_unit_label`), `norm.product_keys` (`spec`, `comparability_notes`), `ref.product_mappings` (`needs_review`), `reg.entry_products` / `obs.monitored_products`, `meta.datasets.notes` | `sources/products.py` comparability keys (variant, grade, class, marka, size, type, unit), mapping statuses (e.g. Registry B «Qolipli non», «Sut (qadoqlangan); yangi sog‘ilgan sut emas»), deterministic checks | never for lack of data: the event's own observations are the input. `INCONCLUSIVE` for category averages (SIAT, NXS) whose basket composition is not published. Evaluated first; a comparability problem gates H01, H02, H05, H10 and H11 (`NOT_EVALUATED`, `gated_by: H07`). |
| H08 | Centralized chain pricing | needs data on real sources (no verified ownership); synthetic fixtures | `obs.entities` (`owner_id`, `owner_verified`), `obs.price_observations.branch_id`, `ref.ownership_links` (authoritative or analyst-documented) | `screening/signals/ownership.py` (`build_view`: merge only by verified links), within-owner similarity vs between-owner comparison (`grouping.py`) | fewer than two event entities share a verified owner, or no verified owner exists for the event entities (similar names or prices never merge sellers). Today: `owner_verified` is false for every observed entity. |
| H09 | Local competitive structure | needs data on real sources (decision 22); synthetic fixtures with coordinates | district aggregates (NXS) only as context; CASE store-location records with a declared class (synthetic in tests) | `explanation/local_markets.py` (district medians, IQR dispersion; no shares), distance-based competitor sets that ignore district boundaries | no store locations for the event's sellers and their competitors (real data has none: catchments are `INSUFFICIENT_DATA`); a district is never treated as a market; market shares are never computed from observation counts. |
| H10 | Price leadership and competitive response | observed when the open window has ≥ 3 leader changes; synthetic: REG | daily seller series of one product and price type: UZEX-OW (window only), REG, CSV | event-time response analysis (own), circular-shift null as in `residual.circular_shift_test`, same-day ties | fewer than 2 independent units with daily data; fewer than 3 price changes by the candidate leader inside the window; for UZEX-OW, a response window longer than the open window. Same-day changes are never ordered (daily data). |
| H11 | Unusual residual synchronization | synthetic / fixtures (needs verified independence on real data) | weekly or daily seller series of one product key and class: REG, CSV; UZEX-OW window | `screening/signals/residual.py` (market-median residuals, pair correlation, circular-shift test, Benjamini-Hochberg), `parallel.py` (repeated episodes), `grouping.py`, `exchange_sync.py`, `retail_sync.py` (owner-merged votes) | fewer than 3 units with verified independent owners; fewer than `min_overlap` common periods; no defensible benchmark (fewer than `MIN_MARKET_UNITS` units per period). A positive result is a coordination-related investigation signal, never a finding of a cartel. |
| H12 | Enterprise-specific cost or pricing policy change | needs data | CASE cost records (procurement invoices, inventory, logistics, operating costs) attached by an authorized analyst | comparison of documented cost change with the observed and unexplained movement (explanation residual) | no authorized enterprise record for the event's seller, product and period (always today): `INSUFFICIENT_DATA` with one evidence request per missing record type. Costs, margins and motivations are never filled in. |
| H13 | Auction mechanism and demand pressure | observed when an open-window source carries start and executed prices; synthetic: REG | `obs.price_observations` `initial_offered` vs `executed` of the same seller, product and day; `auction_type`, `contract_type`, `quantity` (lots); UZEX-OW window only | `surveillance/detectors.py` `premium_signals`, premium distribution against the seller's own baseline, `stats/structural.py` | no paired `initial_offered` and `executed` prices for the event (today UZEX-OW has only min/max); fewer than 8 baseline auction days; bidders and losing bids are never inferred from completed deals (a limitation, not data). |
| H14 | Data integrity or observation error | observed (all datasets) | `meta.quality_findings`, `obs.*` duplicates and conflicts, `obs.trading_calendar` gaps, `meta.source_files` sha256, RCPT corrections and refunds (where present), data class of every input | `sources/verify.py` (`reparse_observations`: re-parse the stored raw records and compare), surveillance missing-day rules, `stats/contamination.py` (`data_contamination`, registry), data-class guards | never for lack of data. A critical failure (unverifiable source row, conflicting values, unit mix, synthetic or simulated input in an observed event) makes the event ineligible as a high-priority coordination lead: H10 and H11 become `NOT_EVALUATED`, `gated_by: H14`. |

## Scenarios (directive 07) and where they run

| # | Scenario | Data | Expected engine behaviour |
|---|---|---|---|
| 1 | Common wholesale shock | synthetic fixture (retail stores with true pass-through) | H01 supporting; H11 not supporting from parallel movement alone |
| 2 | Exchange-rate movement | synthetic fixture with an estimable lag | H02 evaluated by eligibility (supporting with the lag found out of sample) |
| 3 | Repeated group-specific movement | isolated synthetic fixture (virtual sellers) | H11 supporting, signal only, human review recommended |
| 4 | Same-owner branches | isolated synthetic fixture | H08 evaluated; branches get one vote (H11 not supporting) |
| 5 | Promotion expiration | synthetic fixture with promotion flags | H06 supporting; no unlawful-pricing wording |
| 6 | Missing internal cost data | synthetic fixture (idiosyncratic move) | H12 `INSUFFICIENT_DATA`, evidence requests |
| 7 | Product mismatch | synthetic fixture (pack change) | H07 supporting, economic hypotheses gated |
| 8 | Geographic boundary | isolated synthetic fixture with coordinates | H09 keeps a competitor across the district line |
| 9 | Synthetic source contamination | REG-like synthetic rows into an observed case | rejected, or isolated in synthetic evaluation mode |
| 10 | Multiple plausible explanations | synthetic fixture (wholesale and FX move together) | shared model evidence marked, no double counting |
| 11 | Unavailable fiscal data | real empty fiscal layer | `INSUFFICIENT_DATA`, no receipts invented |
| 12 | Counterfactual observational equivalence | labelled simulation output | similarity does not establish causation |
| 13 | Future data leakage | fixture + the same fixture with appended future rows | as-of results identical (hash) |
| 14 | Model uncertainty | synthetic fixture (noisy series) | inside the prediction interval: not overstated |
| 15 | Evidence update | fixture + an analyst record | affected hypotheses recalculated, earlier run preserved |

## Cooperation needed

- **data**: CBU USD/UZS daily archive into `cbu_rates` (H02 on SIAT); the `narxstat_weekly` import (decision 21) with
  a dataset column; the CPI openness check (decision 19); open-window UZEX sources with quantities or start/executed
  prices (H04, H13) if any exist under robots and terms.
- **dna**: per-step expected path of an explanation run (today only the event-level expected change and its
  interval are returned; the workspace draws observed points and the end-point interval until then); DNA parameters
  for the event entity (`entity_profiles`) compared with the event (directive 07 DNA integration).
- **simulation**: the prefilled `ScenarioSpecV1` this engine builds per hypothesis (mechanism → `ShockTarget`), runs
  through `/simulation/scenarios` and `/simulation/runs`; the comparison of observed and simulated paths (scenario 12).
- **fiscal**: receipt corrections and refunds per merchant and day for H14 and discount lines for H06, where present.
- **lead**: the `investigations` module (cases API) does not exist yet; this engine reads `inv.cases` and
  `inv.case_members` directly for access checks and writes `inv.case_events` for reviews until it does.

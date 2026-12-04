# Hypothesis capability matrix (directive 07)

Owner: session `hypotheses`. Status of 2026-12-02, written before the engine and audited against the code it names.
Binding rules: README decisions 13 and 17–26. A hypothesis is never "true" or "false": an evaluation has an
**evaluation status** (`NOT_APPLICABLE`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `EVALUATED`, `FAILED`) and, only when
`EVALUATED`, an **evidence assessment** (`SUPPORTING_EVIDENCE`, `CONSISTENT_WITH_AVAILABLE_DATA`, `MIXED_EVIDENCE`,
`CONTRADICTING_EVIDENCE`, `INCONCLUSIVE`). No probabilities, no confidence percentages, no scores; evidence requests
carry an ordinal rank with its reason.

## Datasets the engine can read

Facts from the snapshot `snp_20261202T101516_0ac590` (contract 2.3.0; it predates the quarantines below), the
`session/data` branch at `f77ff8e` and data's `docs/data/NARXSTAT.md` at data 426bc2d (the `narxstat_weekly` counts were
re-checked against it by the supervisor). The
engine reads only `obs.*`, `meta.*`, `norm.product_keys`, `ref.product_mappings` and `ref.ownership_links` from the
snapshot and PostgreSQL, and case data only through the investigations service; dataset ids are data, never
hard-coded in an evaluator.

| Id (this doc) | Dataset id | Class | What it is | Usable history today |
|---|---|---|---|---|
| UZEX-OW | `uzex_monitoring` (and later `uzex_weekly_quotes`) | `observed_public` | uzex.uz daily min and max per contract and seller (`range_min`, `range_max`, never averaged); weekly quotes (`exchange_quote`, product level). No quantities, no start or executed prices, no bidders. | Open 4-week window only (decision 13): a document fetched on day D gives dates ≥ D − 28; the 2024 file is quarantined. History grows forward from the daily archive. |
| NXS | `narxstat_weekly` (decision 21) | `aggregated_observations` | narx.stat.uz "To‘liq narx to‘plami": weekly average prices of 37 products per district (`district_average`, entity `narxstat:<7-digit SOATO>`, type `district_aggregate`) and per region (`average_market`, `narxstat:<4-digit SOATO>`, `region_aggregate`). One product key per product code. Aggregates, never sellers. File import by a person; no live API (the site's `/api/` is closed to bots). | 9 weekly files dated 2026-09-30 to 2026-11-25 (`obs_date` = the Monday of the week): 62,094 rows (58,314 district, 3,780 region), 220 districts, 14 regions. |
| SIAT | `siat_3780` | `aggregated_observations` | Monthly average market prices in Tashkent (`average_market`, so‘m per kg, litre or 10 pcs as named). Category averages: never a seller control group. | 2013-01 to 2026-10, 41 products × 166 months. The 1,325 zero cells are missing values, never prices: they are not in `obs.price_observations` (5,481 rows = 6,806 cells − 1,325), never count toward a minimum, and are never interpolated. |
| CBU-FX | `cbu_rates` | `observed_public` | Official USD/UZS (`obs.factor_observations`, `usd_uzs`). | 3 days (2024-07-08 to 2024-07-10). Needs the daily archive (session data). |
| CBU-BR | `cbu_base_rate` | `observed_public` | CBU base rate, % a year (`cbu_base_rate`). Monetary context; not a price index. | 2020-01-01 to 2026-11-23. |
| REG | `uzex_registry_sample` | `synthetic_evaluation` | The organizer's 500,000 invented exchange deals: `initial_offered` and `executed` per seller and day, sold quantity, auction type, lots, contract terms, own USD rates. | 2022-01-03 to 2026-10-30. **Synthetic evaluation mode only**, sellers as codes, never market or retail prices. |
| CSV | `csv_<sha8>` (source `price_observation_csv`) | declared at upload | Price observation CSV v1: date, entity, owner, product, spec, unit, price type, price, quantity, region. No promotion column. | Whatever a user uploads; one class per file. |
| RCPT | `fiscal_receipt_check` (fiscal path b, session `fiscal`) | `observed_public` | Receipts entered by analysts from the official receipt page: analyst-submitted samples, not a census. Corrections and refunds are records of their own. | Only where present (decision 20). No bulk receipt access. |
| CASE | case records (`inv.*`) and analyst evidence (this engine) | as declared | Documents and structured records an authorized analyst attaches (promotion records, cost documents, ownership documents, store locations), each with its sha256. | Only what analysts attach. |

Quarantined and never an input (data's `ingest.QUARANTINED`, stored and verifiable by sha256, never in a snapshot):
`narxtahlil_districts` (`tuman-kuzatuv.csv`: its rows cite a robots-closed path and no person download is recorded)
and the 2024 uzex.uz sugar file (`uzex-shakar-2024.csv` and its v1 derivative, older than the open window).

Not available and never assumed: Soliq bulk fiscal receipts, FAIR PRICE microdata, enterprise procurement costs,
margins, market shares, internal commercial records, store coordinates, an official CPI series, promotion calendars.

## Events (MarketEvent sources)

| Event source | Code reused | Event types |
|---|---|---|
| Surveillance signals | `ana.signals` via `surveillance/detectors.py` (sudden, persistent, sharp swing, deviation, supply, premium, structural, insufficient data) | sudden/persistent increase, sharp price swing, structural change point, abnormal benchmark deviation, offered supply reduction, unusual auction premium, data integrity anomaly |
| Surveillance episodes | `ana.price_episodes` (`surveillance/engine.py`, R = 100 (P_end / P_before − 1)) | persistent price increase, unusual price decrease |
| Screening signals | `ana.signals` from `screening/signals` (`group_sync`, `price_similarity`, `single_jump`; `concentration`, `dispersion_drop` and `auction_competition` are not price events) | repeated parallel movement (`group_sync`, `price_similarity`), sudden increase or unusual decrease (`single_jump` by direction) |
| Analyst interval | `obs.price_observations` read directly (dataset × product_key × price_type × entity or market) | analyst-selected historical interval |
| Simulation run | not built: a simulated path is not stored as snapshot observations; refused with `event_origin_not_available` (422) | simulated economic scenario (never mixed with observed events) |

The signal kind → event type mapping is registry data (`modules/hypotheses/registry/event_types.json`). `change_point`
is a declared kind that no screen produces today. `dispersion_drop` is a convergence (variance) screen, not a
divergence. `regional_price_divergence` and `wholesale_retail_divergence` have no source detector: only an analyst
interval carries them. A signal whose kind has no price-event reading is refused as an event source
(`signal_kind_not_an_event`).

A signal or episode source is resolved from its owner's stored row (`modules/hypotheses/sources.py`, read only): the
dataset, product, period, price type and subject enterprises (roles `subject`, `group`, `largest_seller`; control units
are comparison, never the event's enterprises) come from the row, and the analyst may narrow them. An episode's
baseline defaults to its `before_date`. The detection configuration (kind, direction, rule, threshold, the signal's
snapshot) is stored with the event. A signal is readable through the case it is linked to or with `signals.read`,
otherwise `signal_not_found` (existence is not disclosed); an episode needs `market.read`, the permission of its own
endpoint. The event window and the baseline's lead before it are each at most 366 days (`invalid_event_window`):
the bound keeps the rows read and the stored observation set proportionate, and a baseline further back is not a
baseline of this event.

Every event keeps its full source observation set (`obs.price_observations.observation_id`) and the dataset versions
(snapshot id, file sha256s), so each point opens `/sources/lineage`. An event without traceable observations is
rejected (`event_untraceable`).

## Matrix

Legend for "Today": **observed** = runs on real observed data now; **observed when** = the method is built and
real data will qualify once the named history exists (today it returns `INSUFFICIENT_DATA` naming the gap);
**synthetic / simulation only** = runs only in synthetic evaluation mode, on test fixtures or labelled simulation
output; **needs data** = no source exists; the engine returns `INSUFFICIENT_DATA` with exact evidence requests.

| H | Hypothesis | Today | Datasets it can use | Methods reused | INSUFFICIENT_DATA when (exact) |
|---|---|---|---|---|---|
| H01 | Common wholesale cost shock | observed when (SIAT × UZEX-OW history); synthetic: REG has no retail level, so H01 is `NOT_APPLICABLE` for its exchange series | target: a `retail` series (SIAT monthly, NXS weekly, CSV `retail_shelf`); wholesale driver: one named `exchange`/`wholesale` series of the same `product_id` in a compatible class (UZEX-OW, CSV), aggregated to the target frequency as in "Frequency alignment" below | `explanation/engine.py` (`explain`, factor `wholesale_price` via `market_dna.estimate.wholesale_levels`), `stats/drivers.py` (`lagged_design`, `rolling_origin_errors`, HAC, `cumulative_contribution`, one-SE lag rule) | target series is not retail (→ `NOT_APPLICABLE`); fewer than 24 usable Δlog rows before the event at the analysis frequency (+ up to 3 monthly / 4 weekly / 5 daily lags); no wholesale price of the same `product_id` in a compatible class; a wholesale period below the trading-day coverage rule (missing, never filled); wholesale driver not identifiable (< 24 changes, < 5 informative changes, or a constant drift); a wholesale value missing in an event step; condition number > 1e6. Today: SIAT monthly sugar × UZEX-OW ≤ 28 days gives < 24 monthly wholesale changes; NXS has 9 weeks. |
| H02 | Exchange-rate transmission | observed when CBU-FX covers ≥ 24 periods + lags before the event (SIAT monthly from 2013 qualifies then); synthetic: REG with its own rates | target: any price series; factor `usd_uzs` of the same class family (CBU-FX for observed, REG's own rates for REG) | `explanation/engine.py` factor `usd_uzs` (joint with wholesale: partial effects), `stats/drivers.py` `asymmetry` (positive vs negative shocks, ≥ 8 each), lag profile | fewer than 24 usable rows with the rate observed (+ lags); rate not identifiable (as H01); fewer than 8 positive or 8 negative rate changes (asymmetry test only: `NOT_EVALUATED` for that test). No product-specific import exposure exists: always a stated limitation, never assumed. Today: CBU-FX has 3 days. |
| H03 | General inflationary pressure | needs data (decision 19) | none until an official CPI series is ingested with URL, date and sha256 | (would use the explanation engine's `inflation` driver) | always, until `obs.factor_observations` holds a `cpi_*` series of the observed family; the request names stat.uz / SIAT CPI and the circularity disclosure (the product is in the index). CBU-BR is not a price index and is never used as one. |
| H04 | Supply reduction or disruption | observed when an open-window UZEX source carries offered or sold quantities; synthetic: REG (sold quantity only) | `obs.supply_observations` (`offered_qty`, `sold_qty`) of the event's dataset; UZEX-OW window only (decision 18) | `surveillance/detectors.py` `supply_signals`, `stats/structural.py` (quantity change points), co-movement of quantity and price changes | no supply rows for the event's product and dataset; `offered_qty` absent (then offered supply, executed sales and unmet demand cannot be told apart: at most `INCONCLUSIVE` from sold quantities, never support from sales volume alone); fewer than 8 pre-event periods with quantities; for UZEX-OW, a baseline needing more than the open window (named with its dates). Today: UZEX-OW has no quantities. |
| H05 | Seasonal demand change | observed (SIAT monthly 2013–2026) | monthly or weekly series with ≥ 2 full years and every calendar month observed ≥ 2 times before the event, counting non-missing observations only (SIAT; NXS once it holds ≥ 104 weeks: 9 today) | `explanation/engine.py` `seasonal_profile` (calendar-month effects on macro residuals, F-test), `stats/context.py` `seasonality_test` | fewer than 24 monthly (104 weekly) non-missing observations before the event; a calendar month with < 2 valid month-on-month changes (a SIAT zero cell is missing and breaks the changes on both sides; gaps are kept, never interpolated); daily-only series shorter than two years. Moving holidays (Ramazon, Qurbon hayiti) are not modelled until a dated holiday calendar with a source is stored: always a limitation and an evidence request; Navro‘z (21 March) is a fixed calendar date inside the March effect. |
| H06 | Promotion expiration or commercial adjustment | needs data on real sources; evaluated on fixtures and when promotion records exist | `obs.price_observations.promo` (retail rows), RCPT (discount lines, where present), CASE promotion records (regular price, promotional price, period, product, seller) | `retail_sync.prepare` promo handling (pairs touching a promotion are excluded), matched-product comparison | no promotion status for the event's product and seller in the event window and the baseline (`promo` absent or `unknown`, no promotion record): `INSUFFICIENT_DATA`, never contradicted. |
| H07 | Product composition or package change | observed (all datasets) | `obs.price_observations` (`product_key`, `spec_label`, `unit`, `price_unit_label`), `norm.product_keys` (`spec`, `comparability_notes`), `ref.product_mappings` (`needs_review`), `reg.entry_products` / `obs.monitored_products`, `meta.datasets.notes` | `sources/products.py` comparability keys (variant, grade, class, marka, size, type, unit), mapping statuses (e.g. Registry B «Qolipli non», «Sut (qadoqlangan); yangi sog‘ilgan sut emas»), deterministic checks | never for lack of data: the event's own observations are the input. `INCONCLUSIVE` for category averages (SIAT, NXS) whose basket composition is not published. Evaluated first; a comparability problem gates H01, H02, H05, H10 and H11 (`NOT_EVALUATED`, `gated_by: H07`). |
| H08 | Centralized chain pricing | needs data on real sources (no verified ownership); synthetic fixtures | `obs.entities` (`owner_id`, `owner_verified`), `obs.price_observations.branch_id`, `ref.ownership_links` (authoritative or analyst-documented) | `screening/signals/ownership.py` (`build_view`: merge only by verified links), within-owner similarity vs between-owner comparison (`grouping.py`) | fewer than two event entities share a verified owner, or no verified owner exists for the event entities (similar names or prices never merge sellers). Today: `owner_verified` is false for every observed entity. |
| H09 | Local competitive structure | needs data on real sources (decision 22); synthetic fixtures with coordinates | NXS district averages only as context; CASE store-location records with a declared class (synthetic in tests) | `explanation/local_markets.py` (district medians, IQR dispersion; no shares), distance-based competitor sets that ignore district boundaries | no verified store location for the event's sellers, or locations for fewer than 80 % of the other sellers observed in the event period (`min_location_coverage`: an unlocated competitor is never counted as absent; real data has none: catchments are `INSUFFICIENT_DATA`); a district is never treated as a market; market shares are never computed from observation counts. |
| H10 | Price leadership and competitive response | observed when the open window has ≥ 3 leader changes; synthetic: REG | daily seller series of one product and price type: UZEX-OW (window only), REG, CSV | event-time response analysis (own) over a 120-day lookback, circular-shift null that excludes shifts within the response window (such a shift keeps the same alignment), at least 19 shifts; same-day ties | fewer than 2 independent units with daily data; fewer than 3 price changes by the candidate leader inside the window; for UZEX-OW, a response window longer than the open window. Same-day changes are never ordered (daily data). |
| H11 | Unusual residual synchronization | synthetic / fixtures (needs verified independence on real data) | weekly or daily seller series of one product key and class: REG, CSV; UZEX-OW window | `screening/signals/residual.py` (market-median residuals, pair correlation, circular-shift test, Benjamini-Hochberg), `parallel.py` (repeated episodes), `grouping.py`, `exchange_sync.py`, `retail_sync.py` (owner-merged votes) | fewer than 3 units with verified independent owners; fewer than `min_overlap` common periods; no defensible benchmark (fewer than `MIN_MARKET_UNITS` units per period). A positive result is a coordination-related investigation signal, never a finding of a cartel. |
| H12 | Enterprise-specific cost or pricing policy change | needs data | CASE cost records (procurement invoices, inventory, logistics, operating costs) attached by an authorized analyst | comparison of documented cost change with the observed and unexplained movement (explanation residual) | no authorized enterprise record for the event's seller, product and period (always today): `INSUFFICIENT_DATA` with one evidence request per missing record type. Costs, margins and motivations are never filled in. |
| H13 | Auction mechanism and demand pressure | observed when an open-window source carries start and executed prices; synthetic: REG | `obs.price_observations` `initial_offered` vs `executed` of the same seller, product and day; `auction_type`, `contract_type`, `quantity` (lots); UZEX-OW window only | `surveillance/detectors.py` `premium_signals`, premium distribution against the seller's own baseline, `stats/structural.py` | no paired `initial_offered` and `executed` prices for the event (today UZEX-OW has only min/max); fewer than 8 baseline auction days; bidders and losing bids are never inferred from completed deals (a limitation, not data). |
| H14 | Data integrity or observation error | observed (all datasets) | `meta.quality_findings`, `obs.*` duplicates and conflicts, `obs.trading_calendar` gaps, `meta.source_files` sha256, RCPT corrections and refunds (where present), data class of every input | `sources/verify.py` (`reparse_observations`: re-parse the stored raw records and compare), surveillance missing-day rules, `stats/contamination.py` (`data_contamination`, registry), data-class guards | never for lack of data. A critical failure (unverifiable source row, conflicting values, unit mix, synthetic or simulated input in an observed event) makes the event ineligible as a high-priority coordination lead: H10 and H11 become `NOT_EVALUATED`, `gated_by: H14`. |

## Evidence independence (review N8)

A link is dependent (`independent: false`, with `dependent_via` and `shared_with`) when its evidence item and another
link's item reach a common `DERIVED_FROM` ancestor: a model run, a driver series, a benchmark, a signal or a record.
The event's own observation set is excluded as a common root. Every item is computed about the event, so counting it
would make every pair dependent and the mark would carry no information.

What that means for reading the matrix: two statistics computed only from the event series (for example two tests
on the same seller series) show as independent links although they read the same prices. `independent: true` means
"no shared derived input beyond the event's observations", not statistically independent evidence. Agreement between
such statistics is weaker than agreement between methods that read different sources (a cost record, a driver series,
another market). The graph keeps the `DERIVED_FROM` edge from each item to the observation set, so the shared root
stays visible.

## Frequency alignment (H01, H02, every driver)

The explanation engine estimates one model on one grid: the target series' analysis frequency (never finer than its
source frequency, `stats/obs_series.choose_freq`). Drivers are brought to that grid as their own named series:

- **Wholesale driver** (`market_dna.estimate.wholesale_levels`): ONE price type of the same `product_id`, chosen by the
  fixed priority `executed` > `weighted_avg` > `avg_transaction` > `range_min` > `range_max` > `initial_offered` (UZEX-OW
  gives `range_min`). Per period (week = ISO Monday, month = first day) each seller's level is the **median of its daily
  values of that one type in the period**; the period level is the median over sellers (aggregate rows only when no
  seller rows exist). The series is named in the evaluation, e.g. "UZEX-OW `range_min`, oylik mediana". `range_min` and
  `range_max` are never averaged together, and neither is called a transaction price.
- **Coverage rule (engine guard)**: a wholesale period counts only when at least half of its trading days
  (`obs.trading_calendar` of the dataset; Mon–Fri without one) have an observation of that type; otherwise the period is
  missing, never filled, and no change is computed across it. `wholesale_levels` today keeps any observed period, so
  H01 checks the coverage of every training and event period itself and returns `INSUFFICIENT_DATA` naming the thin
  periods rather than use them. The rule stays in the H01 evaluator: moving it into `wholesale_levels` would change
  every DNA and explanation output and needs a lead decision first (agreed with dna).
- **USD/UZS** (`stats/obs_series.factor_levels`): the period median of the official weekday rates of the same class
  family; a period without a rate is missing, and H02 applies the same coverage guard to it.
- Changes are Δlog between adjacent grid periods only: a gap is missing, never zero, and is never interpolated
  (directive 07, methodology 1). A daily series observed on fewer than half of its trading days is analysed weekly,
  then monthly, and the choice is reported.

## Data classes and modes (scenario 9)

One deterministic behaviour: an event, its case and everything evaluated for it stay in one class family
(investigations' `family()`: the real-data family, or `synthetic_evaluation` alone, or `simulation_output` alone).

- An observed-mode event or case refuses any `synthetic_evaluation` or `simulation_output` input (event source, factor,
  benchmark, analyst record) with the typed error `mixed_data_class` (422, the investigations service's code). There is no silent isolation inside an
  observed case.
- Synthetic evaluation runs only in a case marked synthetic from its creation (requested from the investigations
  service: a class fixed at case creation), and every response of such a case carries `mode: synthetic_evaluation`
  and the label «Sintetik baholash».
- Simulation output enters only as a counterfactual comparison (`simulation_output`), never as an observation of an
  observed event.
- **Demo data (decision 53).** A dataset listed in the snapshot's `meta.dataset_demo` (contract 2.5.0; an older
  snapshot has none) is labelled demo data. Its events carry `demo: true`, and so do their runs, evaluations and
  matrix rows, so the workspace shows «Namuna ma’lumot» exactly there. The class stays `synthetic_evaluation`. A demo
  event is accepted only on a case whose `demo` flag is set (seeded demo cases); on any other case it is refused with
  `demo_event_on_real_case` (422). `demo` is a label of the dataset, not an input, and stays out of the event's hash.

## As-of rule (scenario 13)

Two layers (lead decision on the audit):

1. **A pinned snapshot.** A run records its `snapshot_id` and evaluates through that snapshot file (snapshots are never
   pruned). A recalculation uses the parent run's snapshot unless the analyst explicitly moves to the current one, and
   a background job pins the snapshot when enqueued.
2. **Known by as-of inside the snapshot.** An observation counts only if it was available by the as-of date:
   `available_from = obs_date + publication_lag_days` when `meta.dataset_publication` states a lag (uzex.uz
   monitoring and CBU 0; `siat_3780` 46 from one observed release), otherwise the end of the observation's own period
   (the next day, the next Monday, the next 1st) with the limitation "nashr sanasi noma’lum: davr tugashidan"
   (`narxstat_weekly`, uploads, synthetic). One definition, `xray.warehouse.asof.available_from`, is used by every
   loader. The engine builds an as-of view per evaluation (only the rows available by as-of: the event's product
   across datasets, factors, entities, supply, calendar) and runs every reused method on it, so a reused loader without
   an end date (`wholesale_levels`, `factor_levels` today) cannot read a later row or switch its price type because of
   one (audit cases a and b). After the re-check (xray-review N1-N4) the view also:
   - ends every series (target, drivers, supply, calendar, `coverage_end`) on the event's last day, so a driver period
     never holds post-event days;
   - holds only the tables it fills. The others are dropped, so a reader of `ana.*`, `norm.deals`, `ref.series` or
     `reg.*` fails loudly (the hypothesis is FAILED) and never falls back to the live snapshot. The reused paths read
     only `obs.*` and `meta.*`, since registry deals are projected into `obs.price_observations`. A test runs every
     scenario event on the view alone, and another shows a dropped table makes the evaluation FAILED. The day an
     evaluator needs an `ana.*` table (seller_week, seller_week_returns, market_week), the view rebuilds it from
     `norm.deals` filtered by availability. The week holding as-of then holds no later deal, and the table is added to
     the copied set with a test (lead decision on review N2);
   - sets `meta.snapshot.built_at` to the as-of date, so every data context reports the run's as-of;
   - carries the ownership links frozen for the run in the context's `extras["ownership_links"]` (created by as-of,
     not retracted by then, stored with their sha256). The screening loader takes them from the context and never
     queries `ref.ownership_links` during an evaluation. Links merge only real-identity entities.

The default as-of date is `available_from` of the event's last observation; an earlier one is refused. A result that
relied on the period-end fallback or a lower-bound lag, on a file retrieved after the as-of date, or on an analyst
record entered after it (a recalculation at the parent's as-of; such a record enters only with that reason) is
`retrospective` with its reasons (directive 07: future observations only in a clearly labelled retrospective
analysis). Each used file's sha256 and retrieval date are stored with the run. A run is never recomputed in place; a
recalculation is a new run naming its parent. Equal inputs give equal `result_sha256` values.

Runs of one event are serialised by a transaction lock on the event, so "latest run" is well defined. Only the
latest run can be recalculated (`run_superseded_input`). A recalculated hypothesis keeps the registry version it was
last evaluated with (inherited results included) unless the request names `registry: "current"`. That move is
recorded as trigger `registry_update` and clears the "newer registry version" stale reason. The per-user limits (3
queued or running jobs, 30 runs an hour) are counted under a per-user lock, so concurrent requests cannot pass
together.

## Observed and expected (workspace region 2)

`GET /cases/{id}/market-events/{event_id}/observed-expected?run_id=` (`modules/hypotheses/observed.py`, read only)
returns the series the event is about, as available by the run's as-of date (by the event's `available_from` before a
run), from 12 periods before the baseline to the event's end. For one enterprise the points are its observations with
their ids. For several it is the median per date, a computed point without an id, still traceable through the event's
observation set. Markers: baseline, start, end and, with a run, as-of.

The expected side comes only from the run's stored price explanation (H01, H02 and H05 share one model run). It
gives the event-level `ExpectedMovement` (observed, expected and residual change, the 95 % prediction interval,
residual z) and `expected_path`: the engine's own per-period path (`ExplanationOut.path`), converted to price as
`base_price · exp(log)`. Its last point reproduces the event-level decomposition. The factor timeline holds the macro
drivers the model read, filtered by the same as-of rule. Without an explanation, `expected` is empty and
`expected_unavailable_reason_uz` says why; nothing is interpolated.

### Chart primitives, data quality and replay frames (directive 11)

The same read is shaped for PriceChart's primitives. Every chart states its source (`dataset_id`, `data_class`),
frequency, unit and period (`period`: the window shown). `as_of` is the run's as-of (else the event's
`available_from`): without a frame, everything shown is what was available by then.

Dates follow one convention. An observation's `date` is its stored obs_date, the period's first day (an ISO Monday
for our weekly data, the 1st for monthly data, the day for daily data). Expected-path and residual dates are the
explanation grid's period starts on the same convention, so they line up with the observations. Event markers and
regions are calendar dates, inclusive, as the event defines them: a weekly window from Monday to Sunday holds the
observation dated that Monday.

- **Residuals** (`residual_path`): for each published period of the expected path that has an observation,
  `100 · (observed / expected − 1)` with the 95 % band in the same terms, drawn as a baseline series around 0. A point
  inside the band moved as the drivers predict. A period without an observation is a gap, never filled.
- **Regions** (`regions`): the baseline and the event window come first; the event region carries the event's source
  (signal, episode or analyst interval). Dated evidence of the run's graph is listed on the window it was measured
  over: the baseline, or the event (its window, or from the baseline to its end). Evidence over another period gets
  its own region, one per period and data class. The event's own observation set is never a region, because the
  observed series shows it.
- **Data quality** (`quality_markers`, section 20, decision 69): every observation in the window that data quality
  excluded (not eligible: quarantined, rejected or otherwise unusable), limited (accepted with limitations) or flagged
  (a finding, reviewed or not). Each marker carries its rule titles, classifications, the reviewer's decision from
  data's record-decision queue and the resulting state. A marker is placed by date only: an excluded price may be an
  artefact, so it is never drawn as a price. The series and the event read eligible observations only, so a
  quarantined spike never enters them, and a limited observation that the event uses is disclosed on the event
  (`data_quality_notes`). A finding names the observation, or for the registry the deal behind both price types
  (`<deal_id>:<price_type>`). States and decisions are the snapshot's. At most 500 markers are returned (excluded
  first, then limited, then reviewed); `quality_markers_total` counts them all.
- **Replay frames** (`?frame=`): the observed series, factors and markers show the observations dated on or before
  the frame, as surveillance's replay does (a day's stored observation is in that day's frame), so a frame on a
  recorded date shows that observation. The expected side comes from the event's run with the latest as-of on or
  before the frame (the latest such run on a tie), so the run never read past the frame. Without one, `expected` is
  empty with the reason. A named run whose as-of is after the frame is refused with 422 `invalid_frame`.

The model reference's `fit_window` runs from the event's baseline start to the model's training end (the base
period). It is not the training window: the training length is the explanation's `diagnostics.training_rows`, which
the workspace shows (`evaluators/explained.py`, `_model_reference`). The start becomes exact once the explanation
stores its training start (a next stage).

A partially recalculated run shows its inherited hypotheses in every view: the evidence graph and report merge each
inherited hypothesis's slice from the run that evaluated it (relationships keep that run's id), missing evidence and
recommended actions include its requests and actions (with that run's id and rank), and a matrix row's next request
is ranked within the run that derived it.

### Market DNA by id (directive 11)

Each run records, for every enterprise the event lists, the market DNA parameter set it saw: DNA's stored set for the
event's dataset, product and price type that was known by the event start (`market_dna.service.parameter_set` with
`as_of` = the event's observation start, as the price explanation reads it, decision 42), so it was also known by the
run's as-of. It is stored as run-context evidence `dna:<entity_id>` (kind `analytic_result`, method
`market_dna.parameter_set`) whether or not a hypothesis links it, with `values.parameter_set_id`, `known_by`, the
counts of parameters and missing components, `observation_period` = the set's estimation window (so it is a chart
region) and `open_ref` `dna_profile` with the set's id (`GET /market-dna/profiles/{id}`). When DNA has no set (404
`dna_parameters_not_found`, or 422) the item says so with DNA's reason and `parameter_set_id: null`, and the inspector
shows it as unavailable; a set of another data class is never used. A later estimate never changes a stored run: the
next run picks up the newest set known by the event start. Runs made before this change carry no `dna:` item. No
evaluator reads the parameters in this engine version (no status depends on them), so the engine version is
unchanged; comparing them with the event is open (Cooperation needed, dna). No schema change: the id lives in the
evidence item.

## Counterfactual comparison (scenario 12)

`POST /hypothesis-evaluations/{id}/counterfactual` (`modules/hypotheses/counterfactual.py`) issues a prefilled,
editable `ScenarioSpecV1` for the hypothesis's mechanism (registry `counterfactual_mechanism`; a hypothesis without
one gets `counterfactual_not_available`) and stores it with its sha256 in `hyp.counterfactual_specs`. Each prefilled
value is listed in `assumptions` with its source:

- day 0 is the event's baseline observation, and the shock covers the event window;
- the shock value is the driver's observed change over the event, as the stored price explanation measured it
  (`driver_event_change_pct`, for USD/UZS and the wholesale price), with the model evidence id. It is used only when
  that evidence is linked and the value is inside the simulator's range. Otherwise, and for every other mechanism,
  the value starts at 0, which means no shock, labelled an assumption for the analyst to state, with the reason;
- `owners` is the number of sellers of the product and price type in the event window;
- the parameter set is the simulation's active one, and there are 40 replicates, the fewest whose band is labelled
  «95% oraliq».

Runs go through `/simulation/*` (validate, run). `.../counterfactual/compare` takes run ids only and loads each run's
stored spec and paths from the simulation service. It needs the simulation's read permission (`market.read`) as well
as `cases.edit`. These are refused with `counterfactual_spec_mismatch`:

- a run whose spec differs from every spec issued for this event other than in shock values and the name;
- a run whose scenario carries extra evaluation mechanisms (`evaluation`). They change the population and the path,
  but they are not part of the spec the run returns;
- runs that differ in parameter set, engine version or seed;
- a run without a path for the event's product.

A product other than the event's is `unknown_product_key`. The comparison holds:

- `base_date`, day 0 of every path: the event's baseline observation, which is also the issued `start_date`;
- the observed path (`observed`): the cumulative % change from `base_date` over the event's own observation set,
  median across sellers per date;
- each run's daily path with its Monte Carlo band;
- the fits (RMSE, end difference, timing of the half move), without day 0, which is 0 against 0 by construction;
- the groups of mechanisms the observed path cannot tell apart, and whether identification is limited (such a group
  exists, or the baseline alone reproduces the move). Runs are judged one by one, so two runs of one mechanism with
  different shock values never stand in for each other. Runs of one mechanism are not a group.

It is stored in `hyp.counterfactual_comparisons`, class `simulation_output`, never added to the observed data. A
reproduced path shows that the mechanism is sufficient under the stated assumptions, never that it caused the move.

## Demo cases (decision 53)

`modules/hypotheses/demo.py` gives seeded demo cases events and runs. `seed_demo(engine, actor, case_ids)` handles one
transaction per case on the current snapshot.

- Events come from the case's linked signals (origin `signal`, at most 3), or else from one analyst interval over the
  case's own dataset, product and period.
- Each event is evaluated synchronously by the engine, not through the interactive per-user limits.
- A case without the case `demo` flag is reported and left alone, as is a case that already has events. Every number
  comes from the stored data and the engine.
- The `demo` badge follows the dataset (`meta.dataset_demo`), as on every event.

`inv.cases.demo` (migration `0013_case_demo`) marks a demo case. Only `xray investigations seed-demo` and the
investigations service's `create_case(..., demo=True)` set it. There is no CLI for this seed yet (a next stage).

On the live demo, an operator script ran the seed after `investigations seed-demo`, for TK-2026-0001 and
TK-2026-0002. A second script made the sugar case TK-2026-0003, from seller S-39b7d036's sugar signals: it used
`create_case(..., demo=True)` and the same seed.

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
| 9 | Synthetic source contamination | REG-like synthetic rows into an observed case | rejected with a typed error (`mixed_data_class`); no silent isolation |
| 10 | Multiple plausible explanations | synthetic fixture (wholesale and FX move together) | shared model evidence marked, no double counting |
| 11 | Unavailable fiscal data | real empty fiscal layer | `INSUFFICIENT_DATA`, no receipts invented |
| 12 | Counterfactual observational equivalence | labelled simulation output | similarity does not establish causation |
| 13 | Future data leakage | fixture + the same fixture with appended future rows | as-of results identical (hash) |
| 14 | Model uncertainty | synthetic fixture (noisy series) | inside the prediction interval: not overstated |
| 15 | Evidence update | fixture + an analyst record | affected hypotheses recalculated, earlier run preserved |

Scenarios 1-11, 13 and 14 run as engine tests on the scenario world (`server/tests/hypotheses/hypothesis_world.py`,
`tests/hypotheses/test_hypothesis_scenarios.py`); 12 and 15 run with persistence. Two rules came out of them:

- **Co-moving drivers (scenario 10).** The explanation model estimates the macro drivers jointly, but when two of them
  moved together before the event (|r| ≥ 0.8 between their period-on-period log changes up to the training end), the
  data cannot split their effect: both hypotheses read `INCONCLUSIVE` instead of supporting or contradicting, with an
  `unidentified_factor` uncertainty item naming the other driver and r. Their links stay marked dependent through
  the shared model run.
- **Noise (scenario 14).** A move inside the explanation's prediction interval is never called unusual; noisier data
  widen the interval (and the factor intervals) rather than sharpen a claim.

## Cooperation needed

- **data**: CBU USD/UZS daily archive into `cbu_rates` (H02 on SIAT); the `narxstat_weekly` import (decision 21) with
  a dataset column; the CPI openness check (decision 19); open-window UZEX sources with quantities or start/executed
  prices (H04, H13) if any exist under robots and terms.
- **dna**: the run's recorded DNA parameter set (Market DNA by id) compared with the event (directive 07 DNA
  integration). The per-step expected path exists (`ExplanationOut.path`), and observed-expected draws it.
- **simulation**: the prefilled `ScenarioSpecV1` this engine builds per hypothesis (mechanism → `ShockTarget`), runs
  through `/simulation/scenarios` and `/simulation/runs`; the comparison of observed and simulated paths (scenario 12).
- **fiscal**: receipt corrections and refunds per merchant and day for H14 and discount lines for H06, where present.
- **surveillance (owner of the investigations module, single writer of `inv.*`)**: this engine never writes `inv.*`
  and never reads it with its own SQL. It calls the investigations service: a public case access check (read or edit,
  `case_not_found`, `case_closed`), `case_classes` / `family` for the class family, `record_event` for reviews and
  requests (so they appear in the case event log and the audit trail), and a case class fixed at creation for
  synthetic evaluation cases. These are `investigations.api` (b9cfe66 on session/surveillance: `get_case`,
  `record_event` with `hypothesis.*` types, `add_attachment`; `require_case`, `add_document_evidence` and the case class
  with migration 0007 next). Hypothesis data (registry, runs, evaluations, evidence graph, evidence requests and their
  reviews) lives in this module's own tables, linked to cases by id.
- **dna**: `as_of` on `choose_freq`, `wholesale_levels`,
  `factor_levels` and `independent_units` (lead decision; the engine's as-of view does not depend on it).
- **simulation**: `as_of` guards on the screening loaders and detectors, and `simulation.results.run_paths` (stored
  spec, spec sha256, paired baseline, paths from the stored artefact) for the counterfactual comparison.
- **data**: `meta.dataset_publication` (lags) and each file's retrieval date (warehouse 2.4.0).

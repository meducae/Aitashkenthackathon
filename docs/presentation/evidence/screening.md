# Evidence: screening (directive 12 §12, §10 UZEX monitoring)

Owner: xray-surveillance. Read-only against the code on platform/v1 (628ab53) and the live server
https://xray.86-106-181-114.sslip.io. Live figures were read on 2026-12-03 between 14:10 and 14:20 (Tashkent) through the
judge persona "Tergovchi (hakam)" (GET only), on **snapshot `snp_20261203T082107_8e42ed`**. The surveillance results of
the observed class were computed at 2026-12-03T08:23:57Z (`GET /api/v1/surveillance/overview`, `computed_at`).
**Re-read every number at capture time.** A new snapshot or run after round 2 changes them.

## 1. What the engine is (the honest one-liner)

Two engines produce **investigation signals**: ranked leads for an analyst, each with its evidence, the rule version,
alternative explanations and a recommended next step. A score is a rank, never a probability. No signal states or
implies an agreement between sellers.

| Engine | Input | Data it runs on live |
|---|---|---|
| Price surveillance (`server/src/xray/modules/surveillance`) | daily price per enterprise series (enterprise × product specification × price type) | observed uzex.uz monitoring (`uzex_monitoring`, observed_public) and the labelled organizer sample (`uzex_registry_sample`, synthetic_evaluation) |
| Cartel screens (`server/src/xray/modules/screening/signals`) | executed exchange deals, aggregated per seller and week (`ana.seller_week_returns`, from `norm.deals`) | only the labelled organizer sample: no real deal-level data exists in the platform |

## 2. Methodology as implemented

### 2.1 Price surveillance rules (`server/src/xray/modules/surveillance/rules.py`, `DEFAULTS`)

| Rule | Version | Parameters | What it does |
|---|---|---|---|
| `price_episode` | 3 | strict; min_move 0.01 %; max_gap 2 trading days; max_flat_run 2 | An episode starts at the first rise after the last non-rise and ends at the first non-rise. R = 100 × (P_last / P_before − 1), never a sum of daily percentages. No change across a gap of more than 2 unobserved trading days. |
| `sudden_price_increase` | 1 | min_change 5 %; max_gap 2 | One step between consecutive observed trading days ≥ 5 %. |
| `persistent_price_increase` | 2 | min_increases 3; min_cumulative 2 % | An episode with ≥ 3 rises and R ≥ 2 %. The red "ketma-ket o‘sish" cell uses the same two conditions. |
| `sharp_price_swing` | 1 | 30-day window; threshold = CBU base rate | Registry B goods (Resolution 716 annex) and observed data only. |
| `structural_price_change` | 1 | PELT piecewise linear; ≥ 20 observations, segments ≥ 8, shift ≥ 2 % | A level break found by `screening/stats`. |
| `abnormal_market_deviation` | 1 | ≥ 3 pp from the median of ≥ 2 comparable series | The control benchmark: the same dataset, product, price type, unit and market, with the enterprise itself and its verified owner removed. |
| `price_data_guard` | 1 | max_ratio 10 | A ×10 or ÷10 step is a scale break, not a price move: it is kept out of every rule and shown as a data issue. Two different prices in one series on one day are a conflict, and that day is not used. The guard feeds data's record-decision queue (`guard.quality_items`). A reviewer's "valid extreme" re-admits the step from the next snapshot (decision 69). |
| `insufficient_data` | 2 | ≥ 10 observations; ≤ 50 % missing | A series that fails can rank at most "low". |
| `offered_supply_reduction`, `unusual_auction_premium` | 1 | see rules.py | Deal and offer volume rules. They run where the data has these fields. |

- **Every signal carries:**
  - observed values;
  - the threshold and rule version;
  - the benchmark it was compared with, including `benchmark_series`, the number of comparable series;
  - four alternative explanations: market-wide move, cost or USD/UZS, seasonality, data error;
  - the evidence observation ids;
  - a recommendation.
- **Proof:** see the live example in §4.
- **Tests:** 137 test functions in `server/tests/surveillance` on platform/v1, counted with `git grep -c "def test_"`.

### 2.2 Cartel screens (`server/src/xray/modules/screening/signals`)

| Screen (method, version) | Definition (module docstring) |
|---|---|
| `exchange_weekly_sync` v2 | For each product, week and direction, the group is the largest set of independent units with \|r\| ≥ 3 %, spread ≤ 2 pp, and at least 3 units. The control is every other unit with a valid move that week, fixed before the result and never containing a candidate. d = median(group) − median(control). Complete weeks only. |
| Classification (`grouping.assess`) | `group_specific` when d ≥ 3 pp in the group's direction. `common_shock` when the control moved the same way (or every unit moved in a large enough market). `not_distinct` when the gap is below the threshold. `insufficient_control` when coverage is under 60 % or the control has fewer than 3 units. |
| `repeated_parallel_movements` v2 | Group-specific episodes that repeat with a shared membership and an **observed quiet week** between them. A gap of missing weeks is not a quiet week. |
| `residual_correlation` v2 | Pair correlation after removing the market move (the median return per product-week). Tested with a circular-shift test and Benjamini–Hochberg FDR. The result also shows ρ without the two most influential weeks. |
| Ownership units (`ownership.py`) | Sellers merge into one unit only through verified ownership links. Similar names, prices or addresses never merge sellers. Without a verified link, every result says that independence is not verified. |
| `cartel_screens` run (`screening_run.py`) | One ranked list: tier (high, medium, low, info), then the kind's own magnitude. It is a rank, not a probability. |

- **Tests:** 78 test functions in `server/tests/screening/signals`.

## 3. Live numbers (snapshot `snp_20261203T082107_8e42ed`)

**Real data: `uzex_monitoring`** (observed_public, uzex.uz daily monitoring, 05.11.2026–02.12.2026)

| Figure | Value | Source |
|---|---|---|
| Series in the surveillance dataset | 554 | `GET /surveillance/datasets` → `series_count` |
| Matrix rows (default price type range_min) | 277 rows, 239 enterprises, 21 trading dates | `GET /surveillance/uzex/matrix?dataset_id=uzex_monitoring&limit=200&offset=0,200` |
| Comparable sellers per product specification | **1 for all 277 product keys** | same matrix, rows grouped by `product_key` |
| Rows with a single observed day in the window | 170 of 277 | same matrix |
| Price episodes | 176 (25 ongoing, 151 closed), 41 products, 26 enterprises | `GET /surveillance/price-episodes?dataset_id=uzex_monitoring` (paged) |
| Signals | 510 in total | `GET /surveillance/signals?dataset_id=uzex_monitoring` (paged) and `/surveillance/overview` |
| Of which, rule leads | 14: 9 `persistent_price_increase` (medium), 3 `sudden_price_increase` (medium), 2 `structural_price_change` (low) | same |
| Of which, data-sufficiency notices | 496 `insufficient_data` (info), mostly series with one observation | same |
| `abnormal_market_deviation` on real data | 0. With one seller per specification there is no comparable series (`benchmark_series: 0` on every lead) | signal `baseline` |

**Labelled sample: `uzex_registry_sample`** (synthetic_evaluation: the organizer's fictional exchange deals, never retail prices)

| Figure | Value | Source |
|---|---|---|
| Surveillance signals | 60,931: medium 17,197, low 40,264, info 3,470, high 0; 10 under review (computed 2026-12-03T08:26:15Z) | `GET /surveillance/overview` |
| Weekly synchronisation events | 109: 98 `insufficient_control`, 8 `not_distinct`, **2 `group_specific`**, **1 `common_shock`** | `GET /analysis/synchronization?dataset_id=uzex_registry_sample`, 20 s |
| Verified ownership links | 0, so every result says independence is not verified | same response, table `ownership_links` |
| Stored cartel-screening runs | none (`GET /screening/runs` empty; `GET /signals` total 0) | live |

## 4. Worked example on real data (uzex_monitoring)

- **Series:** АО "Максам Чирчик", ammonium nitrate grade «Б» in bags (`ammonium_nitrate~78f38dfe`), price unit so‘m/t, the uzex.uz daily range.
- **Leads:**
  - `persistent_price_increase` v2, medium: an **ongoing range_max episode from 24.11 to 02.12.2026**, 7 rises, **R = +4.15 %**, 3,701,234 → 3,855,000 so‘m/t (`price_episode` v3, episode key `3d3b6369a0d36ed5602fcd0c03c83d65`).
  - On range_min, 8 rises from 23.11 to 02.12, R = +3.22 % (3,695,111.22 → 3,813,999.99).
  - `sudden_price_increase` v1, medium: **+8.08 % on 11.11.2026** (3,701,000 → 4,000,000 so‘m/t, from 10.11).
- **What the engine does *not* claim:**
  - The signal records `benchmark_series: 0`. No other seller of this specification traded in the window, so the engine cannot tell a market-wide move from a seller-specific one.
  - It lists the four alternatives: market-wide move, cost or USD/UZS, seasonality, data error.
  - `owner_verified: false`.
- **Next step offered:** the "Narx izohi" link (`/narx-izohi`, the price explanation), and the investigation case.
- **URL:** https://xray.86-106-181-114.sslip.io/uzex/MAKSAM%20CHIRCHIK?dataset=uzex_monitoring&product=ammonium_nitrate~78f38dfe&price_type=range_max&episode=3d3b6369a0d36ed5602fcd0c03c83d65
- **Naming (the lead's decision, 2026-12-03):** on slides and in screenshots the seller appears as **«Sotuvchi A»**. The product and the real figures stay. The caption reads **«statistik signal — qoidabuzarlik dalili emas»**. Mask the name in a screenshot; never alter a figure. The real name stays only in this internal evidence file.

## 5. A market-wide shock against a subset of sellers

1. **The rule** is code, not a slide claim. See `grouping.assess` and §2.2.
   - The control set is fixed before the result is known and never contains a candidate.
   - A group that moved with the market is `common_shock`, not a lead.
2. **Test proof** (synthetic test values, `server/tests/screening/signals/test_signals_grouping.py`):

   | Group moves | Control moves | Result |
   |---|---|---|
   | +8, +8, +8 % | 0, 0, 0 % | `group_specific`, d = +8.0 pp |
   | +8, +8, +8 % | +8, +8, +8 % | `common_shock`, d = 0 |
   | +12, +12.5, +13 % | +5, +5, +5 % | `group_specific`, d = +7.5 pp, control also moved |
   | +4, +4, +4 % | +2, +2, +2 % | `not_distinct` |
   | all 7 units +5 %, no control | — | `common_shock` (market-wide) |
   | all 4 units +5 % | — | `insufficient_control` (too few sellers to tell) |

3. **Live output on the labelled sample** (`GET /analysis/synchronization?dataset_id=uzex_registry_sample`; synthetic_evaluation, label it):
   - `group_specific`: raw cotton (`raw_cotton~32476978`), week of 05.08.2024, up. Group of 3 sellers at a median of +4.41 %, control of 6 at −0.03 %, d = +4.43 pp, coverage 0.75.
   - `common_shock`: LPG (`lpg~f5f1756e`), week of 03.08.2026, up. Group of 5 at +6.07 %, control of 2 at +7.41 %, d = −1.34 pp: the control rose more, so no lead.
4. **On real data this distinction cannot be shown yet.** The open uzex.uz window has one seller per specification, as §3 shows.

## 6. Why parallel price changes alone prove nothing (as the code states it)

- **Common shocks:** a common cost, tax, currency or seasonal shock moves every seller. That is why there is a pre-defined control, and why a group that moves with the control is `common_shock`.
- **Independence:** sellers may belong to one owner. Units merge only through verified ownership. Without a verified link the result says independence is not verified (live: 0 verified links).
- **Timing:** weekly data shows same-week patterns, not simultaneous actions (`exchange_sync.py` docstring).
- **Correlation:** residual co-movement "never shows a relationship or an agreement between the sellers" (`residual.py`). The result also shows how much ρ depends on two influential weeks.
- **Repetition:** a repeated episode is "a pattern for an analyst to review, not evidence of an agreement" (`parallel.py`).
- **Next step:** every lead goes to an analyst, a price explanation and a hypothesis evaluation, never to a verdict.

## 7. Done and not done

| Area | Status |
|---|---|
| Surveillance engine, rules, guard, episodes, signals, matrix, series page, episode jump (`/uzex/davr`), Excel export with attribution, case creation, "Narx izohi" links, CSV check | Done and live |
| Guard into data's quality queue; reviewed extremes honoured | Done (decision 69). In data's build (session/data 0cc36fa, reported by xray-data) the guard found one scale break on real data: a weekly uzex.uz LPG quote 4,094,468 → 800.35, whose text states US dollars; data's §20 audit already holds it back |
| Common shock against subset on real data | **Not possible yet**: one seller per specification in the open window |
| Cartel screens (sync, repetition, residual correlation) | Done in code and tests. Live only on the labelled sample, computed on request. **No dedicated screen in the UI**: reachable through the API, the AI analyst and hypotheses |
| Market-watch counts (episodes and signals per row) | In code (`surveillance.market:market_watch_counts`); shown where data's view registers it |
| Replay `step=observation`, annotations, the case canvas, enterprise cells for /issiqlik | Not built |

## 8. Screenshot states (§10, UZEX monitoring)

Take these as "Tergovchi (hakam)" at 1920×1080.

1. **Real matrix:**
   - Step: https://xray.86-106-181-114.sslip.io/uzex. The default is uzex_monitoring, observed.
   - It shows "Manba: www.uzex.uz" in the header and under the matrix, rises in green and falls in blue, amber episode bands, and red only on documented conditions.
   - Filter to the example: `/uzex?dataset=uzex_monitoring&product=ammonium_nitrate~78f38dfe`.
2. **Episode analysis (the worked example):** the URL in §4.
   - The chart with the amber episode, the signal cards with thresholds and alternatives, "Narx izohi", and the evidence panel (`#dalil`).
3. **Episode jump:** "Shu kunlarda barcha sotuvchilar" from the episode.
   - It shows that no other seller of the specification traded: the honest "no peer" state.
4. **Labelled sample mode:** `/uzex?eval=1`.
   - It shows the "Sintetik baholash — tashkilotchi namunasi" label and the dense matrix with many episodes.
   - Only as the synthetic illustration.
5. **CSV check:** `/uzex?tab=csv` (upload panel). Optional.

## 9. Risks a juror could raise

- **"Is this a cartel detector?"** No. It ranks leads, with alternatives and limits on every signal.
- **"Your real data shows no market comparison."** True. The open uzex.uz window is four weeks with one seller per specification.
  - The control benchmark and the sync screens are proven by tests and on the labelled sample.
  - Real comparisons need deal-level data or more sellers per specification.
- **"Where are the cartel screens in the UI?"** They're reachable through the API, the AI analyst and hypotheses; there's no dedicated page.
- **"Thresholds?"** They are versioned engineering hypotheses (5 %, 3 rises and 2 %, 3 pp, 60 % coverage), not tuned on a sealed set.
  - Detector metrics are the twin's evidence (§15, xray-simulation), not this file's.
- **Naming real companies:** masked as «Sotuvchi A» (see §4).
- **Counts move:** a new snapshot or run changes every number above. Re-read them at capture.

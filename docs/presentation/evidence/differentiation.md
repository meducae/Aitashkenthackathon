# Evidence: differentiation (directive 12 §19)

Owner: xray-intl. The Uzbek and retail references (NarxStat, FAIR PRICE, PosoKanei and Keyvoto) and the retail and
fiscal rows of our product are in xray-fiscal's file, [`differentiation-fiscal.md`](differentiation-fiscal.md). Read
both.

Checked on 2026-12-03, read-only:
- the code: platform/v1 at `628ab53` (first committed at 14:18 as `0f5f039`); section 4 rechecked on `751c610`;
- section 4 updated for the final round on 2026-12-03 at 23:40: the benchmark is hidden (OP, decision 72);
- the live server, for section 4's earlier state: https://xray.86-106-181-114.sslip.io at 14:24.
  - Signed in as the analyst judge persona (`hakam-analyst`), through the public one-tap path of decision 51.
  - Snapshot `snp_20261203T092100_4b0329`.
- the sources: the official pages and documents listed under each reference.

Nothing here was tested hands-on in a competitor's product.

## Marks (§19)

| Mark | Meaning |
|---|---|
| **C** confirmed | The organisation's own page or document says the capability exists. For a vendor, C means the vendor states it; it is a marketing claim we have not tested. |
| **NV** not publicly verified | We found no official statement either way. It never means "they lack it". |
| **OV** ours verified | In our code on platform/v1, with an endpoint, a route, a test or a file:line below. |
| **OP** ours planned or externally dependent | Built but not live, or waiting for data or an authorization. |

How each source was read:
- **[V]**: the official page itself, read directly. For HCC this means review's second, independent fetch (`docs/research/epant.md`).
- **[X]**: an official document, read through search-engine extracts only:
  - one.oecd.org refused our automated fetch with HTTP 403, and it was not retried;
  - nasdaq.com timed out for surveillance (`docs/research/nasdaq-surveillance.md`).

  Re-read the document before a slide quotes it.
- **[R]**: one research pass over the official PDF (epant.md), not re-verified. This machine has no PDF text tool, so the 148-page report could not be checked again today.

## 1. The references in this file

### 1.1 Hellenic Competition Commission (HCC): the Data Analytics and Economic Intelligence Platform (Greece)

This is the closest analogue to our product: a competition authority monitoring consumer-goods prices and screening
them to prioritise cases.

**Confirmed [V]** (HCC press release, 13 Apr 2021, [S1](https://www.epant.gr/en/information/press-releases/item/1373-press-release-presentation-of-the-hcc-data-analytics-and-economic-intelligence-platform.html)):
- It "can collect and process economic data (eg prices) of thousands of products in various markets in Greece in real
  time".
- It has "optimized market monitoring dashboards that directly issue analytics and reports". It also has "a screening mechanism in order to ensure that the prioritisation of the HCC's cases is done efficiently and based on their real impact on the economy".
- Its sources are okaa.gr (central markets and fisheries), e-katanalotis.gr (supermarkets) and fuelprices.gr.
- It was built by HCC staff, an Athens University of Economics and Business expert group, and the company Warply.
- The forensic unit can send "questionnaires (RFIs) to thousands of businesses simultaneously".

**Reported, not re-verified [R]** (the 2021 inception report, [S3](https://www.epant.gr/files/2021/computational/computational_inception_report.pdf)):
- The screen ranks products by t-statistic against a counterfactual the user picks, then tests for a structural break.
- A positive result "is not enough to conclude that there was an infringement" (p. 33).
- "Some false positives are inevitable" (p. 36).
- A cartel that spans the whole observed window is invisible to it (p. 31).

**NV:**
- whether the platform still runs after 2021, and how alerts are routed;
- whether it evaluates competing hypotheses, simulates markets or validates its screen against a known ground truth.

The official material we read says nothing either way.

**How we relate.** We follow its framing: screens order work and never conclude. Review turned its principles into our
decisions (epant.md, decisions 1–8). Section 2 shows what we can prove we have. Do not say HCC lacks anything.

### 1.2 Nasdaq Market Surveillance (vendor, securities markets)

**Confirmed: the vendor states it [X]** (`docs/research/nasdaq-surveillance.md`, with the URL beside each claim):
- an Investigation Canvas with Evidence Cards, which the vendor says are AI-assisted;
- Replay that rebuilds "the entire order book over any given timeframe";
- 70+ pre-configured alerts;
- alert calibration tools, plus a Calibration CoPilot that recommends parameters "with full explainability and validation before anything goes live";
- a Workbench with alert queueing, case management, escalation, audit trails and regulatory reporting;
- alert scoring by how likely an analyst is to act, from the Nordic case study.

**Different domain (fact).** It surveils order books and trades in securities markets. Our data are observed prices of
commodities and essential goods, with no order book, depth or venue. We never call our replay an order-book replay.

**What we took and declined** (nasdaq-surveillance.md, N1–N10):
- **Took:** the canvas of frozen evidence items, a replay of observed prices, versioned calibration, and a case workbench.
- **Declined:** learned alert scoring, because a learned likelihood would read as a probability of wrongdoing.

### 1.3 Cartel screening by competition authorities

These screens look at **public-procurement bids**. Ours looks at **observed prices** of essential goods and exchange
commodities. The data and methods differ, so don't put them in one ranking with us.

| Tool | Confirmed [X] | Not to quote on a slide | Source |
|---|---|---|---|
| **BRIAS**, Korea Fair Trade Commission | Run since 2006. It collects bid data from public purchasers and computes a score per bid-rigging indicator, for later investigation. The KFTC says it cannot directly prove agreements, but provides leads. | Case counts: the sources give different totals for different periods. | [OECD Korea note, DAF/COMP/WP3/WD(2022)31](https://one.oecd.org/document/DAF/COMP/WP3/WD(2022)31/en/pdf); [KFTC workshop deck (mycc.gov.my)](https://mycc.gov.my/sites/default/files/pdf/advocacy/Bid-Rigging-Workshop-PPT_KFTC.pdf) |
| **Cérebro**, CADE (Brazil) | An internal tool for screening and data mining on public-procurement data (Comprasnet) to detect cartels in tenders. | The launch year: the OECD note says 2014 and another source says 2013. | [OECD Brazil note, DAF/COMP/WP3/WD(2022)36](https://one.oecd.org/document/DAF/COMP/WP3/WD(2022)36/en/pdf); [CADE news](https://www.gov.br/cade/en/matters/news/cade-takes-part-in-international-workshop-on-cartels) |
| **Screening for cartels**, UK CMA | A free tool for procurers to spot unusual bidder behaviour and pricing patterns seen in past cartels. It has been **withdrawn from use**. | — | [gov.uk](https://www.gov.uk/government/publications/screening-for-cartels-tool-for-procurers) |
| OECD roundtable 2022, "Data screening tools for competition investigations" | Screens are most often aimed at horizontal agreements in procurement. Agencies are at different stages, and no one approach fits all. | — | [OECD](https://www.oecd.org/en/publications/data-screening-tools-for-competition-investigations_4c5bbb9d-en.html) |

## 2. Capability matrix

Read each cell with its mark.
- A **C** for them is what they publish. An **NV** for them is silence, not absence.
- Every **OV** of ours has its proof in the last column.
- The retail, fiscal and national-statistics rows are in `differentiation-fiscal.md`.

| Capability | HCC | Nasdaq MS | Procurement screens (BRIAS, Cérebro) | Ours | Proof of ours |
|---|---|---|---|---|---|
| Price or market data collected at scale | **C**: thousands of products, in real time | **C**: market and order data (vendor) | **C**: bid data | **OV** | Sources and counts are in the data evidence file (`data.md`). `GET /api/v1/observations/datasets` |
| Screening rules or alerts | **C**: a screening mechanism | **C**: 70+ alerts (vendor) | **C**: indicator scores | **OV**: 10 versioned rules, each threshold with its basis stated in the rule text, plus a versioned legend of the matrix flags. One of the 10 is a data guard: a scale break is a data issue, never a move. | `server/src/xray/modules/surveillance/rules.py` (docstring lines 1–30, `RULE_IDS` line 163). Details in the screening evidence file. |
| Ordering cases for review | **C**: by "real impact on the economy" | **C**: scoring by the likelihood of analyst action (vendor) | NV | **OV**: tier, then magnitude, with the basis shown beside the rank; no learned score | nasdaq-surveillance.md N9; the screening evidence file |
| Case workflow with roles, decisions and an audit trail | NV | **C**: Workbench (vendor) | NV | **OV** | Routes `/tekshiruvlar`, `/tekshiruvlar/:caseId`; `inv.case_events` plus audit events in the same transaction (nasdaq-surveillance.md N10) |
| Replay of past market states | NV | **C**: order-book replay (vendor) | NV | **OV**: replay of observed prices, never of an order book | Route `/qayta-korish` (`web/src/features/hypotheses/routes.tsx:15`; mode switch `web/src/workspace/terminal/modes.ts:30`) |
| Competing explanations: supporting, contradicting and missing evidence, and a next action | NV | NV. The Investigation CoPilot rates the relevance of news, which is different. | NV | **OV**: 14 registered hypotheses evaluated per case | `server/src/xray/modules/hypotheses/registry/definitions/` (14 files H*.json); `GET /api/v1/cases/{case_id}/hypotheses` (`hypotheses/router.py:173`); `web/src/features/hypotheses/ActionQueue.tsx`. Outputs are in the hypotheses evidence file. |
| Counterfactual simulation of the market (digital twin) | NV | NV | NV | **OV** | Routes `/simulyator`, `/simulyator/:runId`; a hypothesis opens a scenario in `web/src/features/hypotheses/CounterfactualLab.tsx` ("Bozor simulyatorida sinash"). Runs are in the twin evidence file. |
| Validating the screen against a hidden ground truth | NV. HCC [R] says false positives are inevitable. | **C**: calibration "with validation" (vendor) | NV | **OV**: precision@5 and recall@20 on synthetic scenarios, **never** real accuracy | `POST /api/v1/detector-evaluations` (`simulation/router.py:227`); `simulation/evaluation/scoring.py:161–189`. The metric values are in the twin evidence file. |
| Data class carried by every record and result (observed, aggregated, synthetic, estimated, simulated) | NV | NV | NV | **OV**: 6 classes, never mixed in one analysis | `server/src/xray/core/schemas.py:23` (`Provenance`): observed_public, observed_authorized, aggregated_observations, estimated_parameters, synthetic_evaluation, simulation_output |
| AI assistance over the computed results | NV | **C**: AI Evidence Cards, CoPilots (vendor) | NV | **OV**: the analyst calls our engines through tools; the numbers come from the engines | Route `/ai-analyst`. Tools and independence are in the analyst evidence file. |
| International price benchmark (Tashkent against Astana and Almaty) | NV | not applicable | not applicable | **OP**: built and tested, hidden in the final. The real Kazakhstan statistics are committed but not ingested on the server, and the synthetic demo is not generated for the final. | Section 4 |

## 3. The integrated workflow (§19's intended differentiator), one proof per hop

Surveillance → Market DNA → competing hypotheses → simulation → detector validation → investigation actions. In the
product these are linked screens that keep the subject (product, enterprise or case), not separate tools:

| Hop | What happens | Proof |
|---|---|---|
| Signal → case | A screening signal opens an investigation case. Existing cases for the signal are listed first. | `web/src/features/cases/CreateInvestigationButton.tsx` (`useCreateCase`); `web/src/features/hypotheses/entry.tsx:80–87` (`GET` and `POST /api/v1/cases` with the signal key) |
| Enterprise DNA → case | The enterprise's price history opens the hypotheses workspace. A case is opened only after the analyst confirms, fixed to that history's data class and observed period (decision 16). | `web/src/features/dna/EntityPage.tsx:603–616` (`HypothesisEntry` with that scope) |
| Case → events → hypothesis matrix | The case's market events, and 14 hypotheses evaluated against them | `GET /api/v1/cases/{case_id}/market-events` (`hypotheses/router.py:106`); `GET /api/v1/cases/{case_id}/hypotheses` (`router.py:173`) |
| Hypothesis → counterfactual | "Bozor simulyatorida sinash" asks the simulation engine for a scenario. A hypothesis the simulator cannot reproduce says so. | `web/src/features/hypotheses/CounterfactualLab.tsx:2, 61` |
| Simulation → detector validation | Detectors are scored on simulated markets whose ground truth is known | `POST /api/v1/detector-evaluations` (`simulation/router.py:227`); `simulation/evaluation/scoring.py` |
| Actions | The action queue: evidence requests derived from unmet prerequisites and unresolved tests. They are ranked by how well they separate the competing explanations, how much they matter and how obtainable they are, as a rank and never a probability. Analysts record each step, re-run the affected evaluations and export the report. The system never contacts enterprises or decides anything. | `web/src/features/hypotheses/ActionQueue.tsx:1–7` (docstring), `:52` (report export), `:79` (stale-result warning) |

**The value argument.** This is reasoning, not a measurement.
- A screen alone cannot separate a market-wide shock from coordination. HCC's own report says a positive screen is not enough [R].
- The later hops are what address it: competing explanations, a counterfactual, and a validated detector.
- We have **no measured time saving or case outcome**. Don't claim one.

**Wording for the slide.**
- Allowed: "In the official material we read, none of these references describes hypothesis evaluation, simulation and detector validation in one workflow."
- Not allowed: "first", "only", "unique".

## 4. Our international benchmark: built and tested, hidden in the final (OP)

**Mark: OP.** The benchmark is hidden in the final (decision 72, `docs/directives/README.md`), because it does not work on real data today. It shows no comparison, for two reasons:
- the real Kazakhstan statistics are not ingested on the server;
- the synthetic demo dataset is not generated.

- **Built** (session intl):
  - `GET /api/v1/intl/benchmarks`, `/intl/benchmarks/overview` and `/intl/benchmarks/series`, all `market.read`;
  - a reviewed product match, never a match by name;
  - the official Central Bank of Uzbekistan rate for the month of the observation;
  - VAT applied only when it is verified for both countries;
  - a stepwise adjustment table;
  - never a verdict. A domestic price is never called excessive because a foreign one is lower.
- **Tests:** `server/tests/intl` has 80 tests, all passed on session/intl `55d58ee` at 23:50 (the full gate, under the gate lock).
- **Real inputs, committed:**
  - stat.gov.kz T-15-03-M, Aug–Oct 2026: 57 food items in 20 cities;
  - World Bank PPP.

  See `data/reference/SOURCES.md` and `docs/research/international-benchmark.md`.
- **Hidden in the final:**
  - **The synthetic demo dataset `intl_demo` is no longer generated.**
    - Data takes the `intl.benchmark_demo` entry out of `DEMO_GENERATORS` (`server/src/xray/modules/sources/catalog.py`).
    - From the first snapshot built after that change, the endpoints answer with no comparison and one limitation per country ("… taqqoslash hisoblanmadi").
  - **The real Kazakhstan side is not ingested.**
    - The three committed stat.gov.kz files are `data/reference/intl/kz-stat-t15-03-m-2026-{08,09,10}.xlsx`, source `kz_stat_retail`.
    - The service compares only non-demo foreign prices (`server/src/xray/modules/intl/service.py:459`).
  - **Making it live is a next stage:**
    1. register the source, a code change in data's `server/src/xray/modules/sources/catalog.py`:
       - `catalog.SOURCES` must list `SOURCE_SPECS` from `server/src/xray/modules/intl/sources.py`;
       - nothing does today, although the comment at `intl/sources.py:112` says `catalog.py` appends it;
       - until it does, ingestion stops with «Manba topilmadi» (`server/src/xray/modules/sources/ingest.py:260–262`);
    2. ingest each file with `xray sources ingest <file> --source kz_stat_retail` (`server/src/xray/modules/sources/cli.py:249`);
    3. load the CBU KZT rates for those months. Without a rate, a comparison shows no difference and says why (`service.py:488`);
    4. rebuild the snapshot.
- **No screen of its own:**
  - no web route calls `/intl/benchmarks*`;
  - the market-watch "Xalqaro farq" column fills only from observed comparisons (`server/src/xray/modules/intl/providers.py`), so it stays hidden.

  Take no benchmark screenshot, and quote no benchmark number on a slide.
- **Superseded: the state before the final round.** At 14:24 the deployed snapshot `snp_20261203T092100_4b0329` served the benchmark over the labelled demo dataset only:
  - each country overview (KZ, KG) had 21 demo rows and 0 observed;
  - there were 4 demo sugar comparisons, with synthetic numbers that are never prices;
  - its `intl` layer held 1 dataset, 1,260 price rows, 19 product matches, 1,460 FX rates, 5 VAT rates and 55 PPP factors (`var/deploy/snapshot-r2.log`).

  None of this is shown in the final.
- **Still waiting on:**
  - data's `kzt_uzs` rates, for the hand-checked sugar comparison;
  - the user's decision on Kyrgyzstan's data, licensed CC BY-NC-SA, non-commercial. Until then Kyrgyzstan, Russia and Tajikistan have no real source.

## 5. Screenshot states worth capturing

The differentiation slide is a comparison. These states prove its OV cells. Take the exact ids from the owners'
evidence files.

| Cell it proves | URL | State |
|---|---|---|
| Competing explanations | `/tekshiruvlar/<caseId>/gipotezalar` | The demo case's hypothesis matrix: supporting, contradicting and missing evidence, and the action queue |
| Counterfactual | the same page, then "Bozor simulyatorida sinash" | The counterfactual drawer with a scenario |
| Validation | `/simulyator/<runId>` | Detector-evaluation results with their synthetic label |
| Replay | `/qayta-korish` | One replayed frame of observed prices |
| Data classes | `/monitoring` | The heatmap and the market watch: groups apart, each with its data-class badge |

The international benchmark has no screen to capture (section 4).

## 6. What a juror could raise

- **"The Greek competition authority already does this."** Partly, and we say so.
  - Its platform is confirmed for real-time price collection, dashboards and screening for prioritisation.
  - Our verifiable additions are the hypotheses, the simulation, the detector validation and the data classes.
  - We don't claim it lacks them; its material is silent on them.
- **"Nasdaq is far more mature."** Yes, for securities order books, which is a different data domain. We took its workflow ideas and declined its learned scoring.
- **"BRIAS found real cartels. Has yours?"** No.
  - Our detector metrics come from synthetic scenarios with a known ground truth.
  - No real case outcome exists for our system.
  - Real data serves as context and as leads, never as findings.
- **"Is the international comparison live?"** No. It is built and tested, and hidden in the final (section 4).
  - The real Kazakhstan statistics are committed and tested, but not ingested on the server.
  - The synthetic demo dataset is not generated for the final.
- **"Did you test these products?"** No. We used official pages and documents only, and vendor statements are marked as such.
- **Reading limits:**
  - the HCC report items are [R], not re-verified;
  - the Nasdaq and OECD items are [X], read through search extracts.

  Re-read before quoting on a slide.

## 7. Numbers in this file and where each comes from

| Number | Source |
|---|---|
| 10 surveillance rules plus the flag legend | `RULE_IDS` (`surveillance/rules.py:163`) has 11 entries: the 10 rules whose thresholds the docstring states (lines 1–30) and `matrix_view`, the matrix-flag legend. The rules are price_episode, sudden_price_increase, persistent_price_increase, sharp_price_swing, structural_price_change, abnormal_market_deviation, offered_supply_reduction, unusual_auction_premium, price_data_guard and insufficient_data. The screening evidence file says which of them emit signals. |
| 14 hypotheses | the H*.json files in `server/src/xray/modules/hypotheses/registry/definitions/` |
| 6 data classes | `server/src/xray/core/schemas.py:23` |
| 80 intl tests | `pytest tests/intl` in the full gate on session/intl `55d58ee` |
| Superseded (section 4): 21 demo rows and 0 observed, in each of the KZ and KG overviews | live `GET /api/v1/intl/benchmarks/overview?country=KZ` and `?country=KG`, snapshot `snp_20261203T092100_4b0329`, 14:24 |
| Superseded (section 4): 4 sugar comparisons, all demo: KZ +8.28 %, KG +22.37 %, RU −13.48 %, TJ +5.55 % (synthetic) | live `GET /api/v1/intl/benchmarks?product_id=sugar`, same snapshot |
| Superseded (section 4): 246 observed market-watch rows, 0 benchmark cells | live `GET /api/v1/observations/market-watch?registry=essential_goods`, same snapshot |
| Superseded (section 4): the intl layer: 1 dataset, 1,260 price rows, 19 matches, 1,460 FX rates, 5 VAT rates, 55 PPP factors | `var/deploy/snapshot-r2.log`, the snapshot build at 09:20:57 UTC (14:20:57 Tashkent) |
| HCC "thousands of products" | HCC's own wording (S1) |
| Nasdaq "70+ alerts" | the vendor's own wording |
| BRIAS "since 2006" | KFTC, through the OECD Korea note [X] |

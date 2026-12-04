# Evidence: Investigation Hypothesis Engine (directive 12, §13)

Owner: xray-hypotheses (the engine). The UI side (the observed-against-expected chart as the live API serves it, the
case workspace regions, `/qayta-korish`, `/narx-izohi` and the screenshot states) is in
[hypotheses-workspace.md](hypotheses-workspace.md) by xray-hypweb. Both files quote the same live run ids.

Code references are to platform/v1 at `628ab53` (`server/` paths are relative to `server/src/xray/`).

## 1. Detecting a rise against evaluating why it happened

- Surveillance (xray-surveillance) detects that a price moved unusually: a signal or an episode.
- The hypothesis engine takes that market event and evaluates **14 competing explanations** from a versioned
  registry. Each explanation has its own mechanism, method, data requirements, supporting and contradicting
  conditions, known confounders and falsification conditions
  (`modules/hypotheses/registry/definitions/H01.json` … `H14.json`).
- An event can come from a surveillance signal, a surveillance episode, an analyst's interval or a simulation run
  (`contracts/hypotheses.py:201`).
- Each hypothesis gets two separate results, never one score (`contracts/hypotheses.py:482-489`):
  - **evaluation status**: NOT_APPLICABLE «Qo‘llanmaydi», NOT_EVALUATED «Baholanmagan», INSUFFICIENT_DATA
    «Ma’lumot yetarli emas», EVALUATED «Baholandi», FAILED «Hisob xatosi»;
  - **evidence assessment**, only when evaluated: SUPPORTING_EVIDENCE «Qo‘llab-quvvatlovchi dalil bor»,
    CONSISTENT_WITH_AVAILABLE_DATA «Mavjud ma’lumotga zid emas», MIXED_EVIDENCE «Dalillar aralash»,
    CONTRADICTING_EVIDENCE «Mavjud ma’lumot zid», INCONCLUSIVE «Xulosa chiqarib bo‘lmaydi».
- Every evaluation carries (`contracts/hypotheses.py:643-690`, `HypothesisEvaluation`):
  - supporting, contradicting, consistent and unresolved evidence links;
  - the data it needed, had and lacked (`required_data`, `available_data`, `missing_data`);
  - the analytical tests run and the metrics computed;
  - the benchmark and model used, and the uncertainty items;
  - confounders, competing hypotheses and limitations;
  - the recommended evidence requests and analytical actions;
  - its as-of date, snapshot, data class, method and hypothesis versions, and whether it is retrospective.
- The product's message (§13): missing evidence becomes a concrete request and next action
  (`modules/hypotheses/planner.py:38`, `plan_requests`). The engine tells the analyst what evidence is needed next,
  not who is guilty.

## 2. The 14 hypotheses (registry version 1.0.0 for each)

| Id | Family | Hypothesis (uz / en) | Method (version 1.0.0) | Market types |
|---|---|---|---|---|
| H01 | cost | Umumiy ulgurji xarajat shoki / Common wholesale cost shock | `explanation.wholesale_pass_through` | retail |
| H02 | currency | Valyuta kursining uzatilishi / Exchange rate transmission | `explanation.exchange_rate_pass_through` | retail, wholesale, exchange |
| H03 | macro | Umumiy inflyatsion bosim / General inflationary pressure | `explanation.inflation` | retail, wholesale, exchange |
| H04 | supply | Taklifning qisqarishi yoki uzilishi / Supply reduction or disruption | `supply.co_movement` | exchange, wholesale |
| H05 | demand | Mavsumiy talab o‘zgarishi / Seasonal demand change | `explanation.seasonal_profile` | retail, wholesale, exchange |
| H06 | commercial | Aksiyaning tugashi yoki tijorat tuzatishi / Promotion expiration or commercial adjustment | `promotion.regular_price_return` | retail |
| H07 | product | Mahsulot tarkibi yoki qadoq o‘zgarishi / Product composition or package change | `comparability.product_identity` | retail, wholesale, exchange |
| H08 | ownership | Markazlashgan tarmoq narxlashi / Centralized chain pricing | `ownership.within_between` | retail, wholesale |
| H09 | geography | Mahalliy raqobat tuzilmasi / Local competitive structure | `geography.distance_competitors` | retail |
| H10 | strategic | Narx yetakchiligi va raqobatchi javobi / Price leadership and competitive response | `strategic.leader_follower` | retail, wholesale, exchange |
| H11 | strategic | G‘ayrioddiy qoldiq sinxronligi / Unusual residual synchronization | `screening.residual_synchronization` | retail, wholesale, exchange |
| H12 | enterprise | Korxonaga xos xarajat yoki narx siyosati o‘zgarishi / Enterprise-specific cost or pricing policy change | `enterprise.documented_cost` | retail, wholesale, exchange |
| H13 | auction | Auksion mexanizmi va talab bosimi / Auction mechanism and demand pressure | `auction.premium_baseline` | exchange |
| H14 | data_quality | Ma’lumot yaxlitligi yoki kuzatuv xatosi / Data integrity or observation error | `integrity.lineage_checks` | retail, wholesale, exchange |

These cover every mechanism the directive lists in §13: wholesale cost (H01), exchange rate (H02), general economic
conditions (H03), supply (H04), seasonal demand (H05), promotion expiration (H06), product mismatch (H07),
centralized chain pricing (H08), enterprise-specific factors (H12), auction mechanics (H13), unusual residual
synchronization (H11) and data integrity (H14). Local competition (H09) and price leadership (H10) are extra.

Source: `GET /api/v1/hypotheses/registry` on the live server, and the JSON definitions above.

## 3. Live results on the demo cases

Source for every number in this section:
- the live server https://xray.86-106-181-114.sslip.io, read on 2026-12-03 at 09:11:07 UTC by xray-hypweb, signed in as the
  judge persona Tahlilchi (read-only);
- the raw responses are in `var/presentation/raw/hypotheses-live-2026-12-03T0911Z.json` (git-ignored); the counts were
  computed from it by script;
- the endpoints are under `/api/v1/cases/{case_id}/`: `market-events`, `hypothesis-runs?event_id=`,
  `hypotheses?event_id=&run_id=` (the matrix), `evidence-graph`, `missing-evidence`, `recommended-actions`,
  `hypotheses/report` and `market-events/{event_id}/observed-expected`, each with the event and run ids below.

TK-2026-0001 and TK-2026-0002 are demo cases on the organizer's synthetic registry sample (`uzex_registry_sample`), class
synthetic_evaluation, labelled «Namuna ma’lumot». Prices are executed exchange deal prices in so‘m/t, never retail
prices. All six runs are engine `hypotheses-engine/1.0.0`, registry 1.0.0 for all 14 hypotheses, snapshot
`snp_20261203T072313_4301c8`.

### Case TK-2026-0001: Portlandsement · ЦЕМ II/В-К 32,5Н · teskari auksion (`cement~f9969744`)

| Event (id ends) | Type | Window | Change | Run id | As of | Evaluated / not applicable / insufficient data / not evaluated |
|---|---|---|---|---|---|---|
| …cd398c | sudden_price_increase | 2025-04-04 | +13.63 % (724 940 → 823 718) | `01a23ad3-e8b7-701e-9186-a610d3d0fc5e` | 2025-04-05 | 3 / 4 / 5 / 2 |
| …650172 | persistent_price_increase | 2025-07-04 – 07-14 | +18.02 % (756 759 → 893 162) | `01a23ad3-e46d-73aa-b366-a7da69f3aac4` | 2025-07-15 | 3 / 4 / 5 / 2 |
| …685ae8 | sudden_price_increase | 2025-05-02 | +46.99 % (596 175 → 876 328) | `01a23ad3-de16-7ef6-86fe-62a479761431` | 2025-05-03 | 3 / 4 / 7 / 0 |

- In …cd398c and …650172, H14 found «Jiddiy ma’lumot muammosi: bir kun va birlik uchun zid narxlar» (1 and 2
  cells), so H10 and H11 are NOT_EVALUATED until it is resolved: the gate at work. See section 7 on why this is
  over-cautious for exchange deals.
- In …685ae8, H14 found only minor issues (MIXED_EVIDENCE: two expected periods without observations), so H10 and H11
  were evaluated. They lack data: comparable daily units 1 (2 needed); verified independent owners 0 (3 needed).
- H07 (product change) is CONTRADICTING_EVIDENCE in all three: «Taqqoslash tekshiruvlari o‘tdi: bir xil mahsulot
  taqqoslangan». H04 (supply) is INCONCLUSIVE: only the sold quantity is known, not the offered quantity.
- No expected path: «Narx izohi modeli bu hodisa uchun yaroqli kutilgan harakat bermadi (dekompozitsiya yo‘q)».

### Case TK-2026-0002: Kungaboqar yog‘i · рафинированное · ingliz auksioni (`sunflower_oil~bf174a68`)

| Event (id ends) | Type | Window | Change | Run id | As of | Evaluated / not applicable / insufficient data / not evaluated |
|---|---|---|---|---|---|---|
| …db706d | sudden_price_increase | 2026-09-29 | +29.98 % (31 888 567 → 41 448 442) | `01a23ad3-f5f3-78a7-bcae-10aa7ee2fa62` | 2026-09-30 | 5 / 4 / 5 / 0 |
| …9191c5 | persistent_price_increase | 2026-09-14 – 09-29 | +42.38 % (29 111 462 → 41 448 442) | `01a23ad3-f21f-7c97-8b30-f1d1322913b5` | 2026-09-30 | 5 / 4 / 3 / 2 |
| …9d42c1 | abnormal_benchmark_deviation | 2026-09-14 – 09-29 | +42.38 % | `01a23ad3-ecc6-7a9c-a8ed-d7450bfdc377` | 2026-09-30 | 3 / 8 / 3 / 0 |

The clearest worked example is event …db706d (+29.98 % in one auction day). Its 14 rows:
- H13, auction mechanism: SUPPORTING_EVIDENCE, «Hodisa ustamasi 36.20 % bazaviy mediana + 3 MAD (6.93 %) dan
  yuqori». The premium of the executed over the starting price is far above its own history.
- H07, product change: CONTRADICTING_EVIDENCE, because the same product was compared.
- H14, data integrity: MIXED_EVIDENCE, minor issues only (two expected periods without observations).
- H02, exchange rate: INCONCLUSIVE, «USD/UZS rasmiy kursi: Dalil yetarli emas».
- H04, supply: INCONCLUSIVE, because only the sold quantity is known.
- H03, inflation: INSUFFICIENT_DATA, because the official CPI is not loaded (README decision 19).
- H05, seasonality: INSUFFICIENT_DATA, «68 kun; mavsumiylik uchun kamida ikki to‘liq yil (520) kerak».
- H10: INSUFFICIENT_DATA, no unit changed its price in the window.
- H11: INSUFFICIENT_DATA, 0 verified independent owners (3 needed).
- H12: INSUFFICIENT_DATA, no documented cost record for the seller and period.
- H01, H06, H08 and H09: NOT_APPLICABLE to an exchange market.

Compare event …9191c5 on the same product: there H13 is CONTRADICTING_EVIDENCE, «Ustama bazaviy taqsimot ichida;
narx o‘sishi boshlang‘ich narxda (2.64 %)». The same engine separates an auction-premium jump from a rise in the
starting price.

Observed against expected (the chart and diagnostics are in hypweb's file):
- …db706d: observed +29.98 %, expected −1.32 %, 95 % interval −23.35 % to +27.06 %, residual +31.71 points (z 2.14).
- …9191c5 and …9d42c1: observed +42.38 %, expected −4.25 %, 95 % interval −42.97 % to +60.76 %, residual +48.70
  points (z 1.50).
- The model is `price_explanation/1.1.0` with out-of-sample skill −0.030: it does not beat the naive forecast, so this
  is not a defensibly fitted model (§13). Show it only with that caveat, or not at all.

### Totals for TK-2026-0001 and TK-2026-0002 (6 events, 84 evaluations)

- Evaluation status: EVALUATED 22, NOT_APPLICABLE 28, INSUFFICIENT_DATA 28, NOT_EVALUATED (gated) 6.
- Evidence assessment of the 22 evaluated: SUPPORTING_EVIDENCE 5, CONTRADICTING_EVIDENCE 7, INCONCLUSIVE 8,
  MIXED_EVIDENCE 2.
- Missing evidence: 64 evidence requests: 36 from a public source not yet ingested, 23 that need authorization, 5 the
  analyst can provide. The highest-ranked, verbatim:
  - «Mahsulot va davr bo‘yicha taklif qilingan (savdoga chiqarilgan) hajmlar: birja lotlari yoki korxona hisobi»
    (H04; tells H04 from H13);
  - «Hodisa davri va mahsulot bo‘yicha birja auksion yozuvlari: boshlang‘ich narx, bajarilgan narx, lot hajmi,
    shartnoma turi» (H13; tells H13 from H04);
  - «Rasmiy oylik iste’mol narxlari indeksi (stat.uz yoki SIAT): fayl, URL, yuklab olingan sana va sha256 bilan»
    (H03; tells H03 from H12).
- Analytical actions: «Narx izohini ochish» (H02, H05) and «Simulyatorda tekshirish» (H04 offered supply, H13 local
  demand, H02 USD/UZS), each with its reason.
- The matrix says «Baholash — tahlil uchun yo‘nalish, huquqbuzarlik xulosasi emas; holatlar raqamli baho bilan
  ifodalanmaydi». The report says «Statistik signallar va gipoteza baholari tahlilchi uchun yo‘nalish, huquqbuzarlik
  xulosasi emas. Bu mustaqil tahliliy vosita: davlat yoki birja xizmati emas.»
- The runs are marked stale and retrospective, honestly:
  - stale: «Joriy snapshot boshqa (snp_20261203T082107_8e42ed)», because a newer snapshot was built after the seed;
  - retrospective: the sample's publication date is unknown (period-end fallback), and a file was received after the
    as-of date.

### The sugar case TK-2026-0003 (the deck's thread)

How it was made:
- The supervisor ran `var/presentation/commands/hypotheses_sugar_demo_case.py` on the live server at 14:28 local
  time. The script was verified on a throwaway database first.
- It linked seller S-39b7d036's five highest-priority sugar signals from the latest surveillance run on the sample,
  and created the case through the investigations module's own `create_case(..., demo=True)`.
- The case: TK-2026-0003, id `01a23b3c-031d-778e-904a-95dc3690275e`, lead hakam-investigator, member hakam-analyst,
  labelled «Namuna ma’lumot», class synthetic_evaluation. Title: «Namuna: Barqaror narx o‘sishi: 3 marta, jami
  25.62 % — S-39b7d036 · Shakar · ingliz auksioni · bitim narxi».

Source:
- read live on 2026-12-03 at 09:42:47 UTC as the judge persona Tahlilchi, read-only, with the endpoints listed above;
- raw responses in `var/presentation/raw/hypotheses-sugar-live-2026-12-03T0942Z.json` (git-ignored).

The runs are on the current snapshot `snp_20261203T092100_4b0329` and not stale. Product: Shakar · ingliz auksioni
(`sugar~d73afc36`), executed exchange deal prices in so‘m/t, never retail prices.

| Event (id ends) | Type | Window | Change | Run id | As of | Evaluated / not applicable / insufficient data / not evaluated |
|---|---|---|---|---|---|---|
| …cdd2644 | persistent_price_increase | 2026-05-28 – 06-01 | +25.62 % (14 509 704 → 18 227 765) | `01a23b3c-04f5-7d7c-9bcd-2e75c5293a56` | 2026-06-02 | 6 / 4 / 2 / 2 |
| …b0bb7 | sudden_price_increase | 2026-06-26 | +22.82 % (14 948 480 → 18 360 259) | `01a23b3c-1253-7095-90d7-7d596af7c866` | 2026-06-27 | 6 / 4 / 2 / 2 |
| …6fb7060 | abnormal_benchmark_deviation | 2026-06-26 | +22.82 % | `01a23b3c-1ce7-71a7-a444-ecbc830709b7` | 2026-06-27 | 4 / 8 / 2 / 0 |

Full event ids: `01a23b3c-0404-7887-aafe-d23cfcdd2644`, `01a23b3c-1202-70c8-b9cd-3dd954590bb7` and
`01a23b3c-1c88-7153-ade4-124ed6fb7060`.

The example to show, the one-day jump of 26.06.2026 (event …b0bb7, run `01a23b3c-1253-…`):
- **H13, auction mechanism: SUPPORTING_EVIDENCE**, «Hodisa ustamasi 17.67 % bazaviy mediana + 3 MAD (5.36 %) dan
  yuqori». The premium of the executed over the starting price is far above its own baseline.
- **H07, product change: CONTRADICTING_EVIDENCE**, «Taqqoslash tekshiruvlari o‘tdi: bir xil mahsulot taqqoslangan».
- **H02, exchange rate: CONSISTENT_WITH_AVAILABLE_DATA**, «USD/UZS rasmiy kursi: Mavjud ma’lumotga zid emas». Not
  contradicted, not supported.
- **H04 supply and H05 seasonality: INCONCLUSIVE.** H04: «Miqdor bazaviy taqsimot ichida yoki narx sezilarli
  o‘smagan». H05: «Mavsumiylik: Dalil yetarli emas».
- **H03 inflation and H12 seller's costs: INSUFFICIENT_DATA.** The official CPI is not loaded, and there is no
  documented cost record.
- **H10 price leadership and H11 residual synchronization: NOT_EVALUATED**, gated by H14 (section 7: two deals of the
  seller on one day at different prices).
- **H01, H06, H08 and H09: NOT_APPLICABLE** to an exchange market.
- **What evidence next: 8 requests.** The highest-ranked: the official monthly CPI (tells H03 from H12); the seller's
  stocks and supply plan (H04 from H12); the offered, not just sold, volumes per product and period (H04 from H13);
  the seller's purchase invoices (H12 from H01).
- **Analytical actions:** «Narx izohini ochish», and «Simulyatorda tekshirish» for four mechanisms: H13 local demand,
  H02 USD/UZS, H04 offered supply and H05 seasonal demand.
- **Observed against expected:** observed +22.82 %, expected −0.12 %, 95 % interval −7.23 % to +7.53 %, residual
  +22.97 points (z 5.49).
  - The model is `price_explanation/1.1.0`, trained on 554 daily periods.
  - Its out-of-sample skill is −0.0056, and the residuals are autocorrelated (Ljung–Box p < 0.001).
  - So the explanation `01a23b3c-1b86-7cb8-afa1-89eb760b5012` has `attribution_defensible: false` and withholds the
    driver attribution with its reason: «Model izohlay olmasa, izoh bermaydi». The residual is not a finding.
  - **Do not quote z = 5.49, or the interval, as an anomaly score.** All three sugar models have autocorrelated
    residuals (Ljung–Box p < 0.001) and no out-of-sample skill (about −0.006), so the interval is too narrow and the
    z overstates the surprise. xray-hypweb's independent pull at 09:45 UTC agrees with every figure here
    (`var/presentation/raw/hypotheses-live-sugar-2026-12-03T0945Z.json`).
- **Market DNA by id:** «Bozor DNKsi parametrlari: S-39b7d036 (yo‘q)», «Bu birlik va mahsulot uchun 26.06.2026
  holatiga saqlangan DNK parametrlari yo‘q». The run records that no parameter set was known by the event start.

The contrast within the same case is event …cdd2644, the persistent +25.62 % rise over 28.05 – 01.06.2026:
- H13 is CONTRADICTING_EVIDENCE, «Ustama bazaviy taqsimot ichida; narx o‘sishi boshlang‘ich narxda (4.51 %)». The
  rise is in the starting prices, not in the auction premium.
- H04 is INCONCLUSIVE, «Miqdor bazaviy medianadan kam emas, narx esa o‘sgan. Faqat sotilgan miqdor bo‘lgani uchun
  natija noaniq».
- The observed-against-expected model has the same caveat: expected −0.64 %, interval −11.94 % to +12.12 %, skill
  −0.0062, `attribution_defensible: false` (explanation `01a23b3c-10cd-7dbd-b9ee-bb40f5ca332b`).

Totals for TK-2026-0003 (3 events, 42 evaluations):
- evaluation status: EVALUATED 16, NOT_APPLICABLE 16, INSUFFICIENT_DATA 6, NOT_EVALUATED 4;
- assessments: SUPPORTING_EVIDENCE 4 (H14 three times, H13 once), CONTRADICTING_EVIDENCE 4 (H07 three times, H13
  once), CONSISTENT_WITH_AVAILABLE_DATA 2 (H02), INCONCLUSIVE 6;
- 22 evidence requests: 11 from public sources not yet ingested, 11 that need authorization.

The message for §13 in one line: the engine separates an auction-premium jump (H13 supported) from a rise in
starting prices (H13 contradicted) on the same product. It refuses to attribute what its model cannot explain, holds
back the coordination readings until the data question is settled, and names the evidence that would decide between
the remaining explanations.

## 4. Methodology, uncertainty and versions

- **Gates before economics.** H14 (data integrity) and H07 (product comparability) run first
  (`modules/hypotheses/registry/__init__.py:21`, `EVALUATION_ORDER`). When one of them finds a problem, the
  hypotheses it gates are NOT_EVALUATED with the reason: «… muammo topdi: iqtisodiy talqin ma’lumot yoki taqqoslash
  muammosi hal qilinguncha baholanmaydi» (`modules/hypotheses/engine.py:166-173`). H07 gates H01, H02, H05, H10 and
  H11; H14 gates H10 and H11 (the `gates` field of `H07.json` and `H14.json`).
  Tests: `tests/hypotheses/test_hypotheses_contract.py:186`, `tests/hypotheses/test_hypothesis_scenarios.py:90`.
- **No scores, probabilities or guilt words.** Titles, texts and values are checked against forbidden tokens and
  prefixes in English, Uzbek Latin and Cyrillic, and Russian (probabilit*, likelihood*, guilt*, cartel*, ehtimol*,
  aybdor*, kartel*, ball, score, ishonch, confidence; `contracts/hypotheses.py:133-142`). Allowed: «ishonch
  oralig‘i» (confidence interval). Tests: `tests/hypotheses/test_hypotheses_contract.py:123`, `:231`, `:264`,
  `:302`.
- **One source counts once.** Evidence from one source or model that several hypotheses share is marked «Bitta
  manba yoki model: mustaqil tasdiq sifatida qayta sanalmaydi» and is never counted as independent confirmation
  (`modules/hypotheses/engine.py:55`). Tests: `tests/hypotheses/test_hypothesis_scenarios.py:124`, `:140`;
  `tests/hypotheses/test_hypotheses_contract.py:389`; `tests/hypotheses/test_hypothesis_asof_view.py:173`.
- **As of a date, no hindsight.** A run reads only the observations that were available by its as-of date. A result
  that relied on the period-end fallback, a file received later or an analyst record entered later is marked
  retrospective with the reasons (`modules/hypotheses/asof.py:1-9`). Tests:
  `tests/hypotheses/test_hypothesis_scenarios.py:168`, `:189`; `tests/hypotheses/test_hypothesis_asof_view.py:144`.
- **Data classes are never mixed.** A run's mode is observed, synthetic_evaluation or simulation
  (`contracts/hypotheses.py:223`), and each evidence item keeps its class. Test:
  `tests/hypotheses/test_hypotheses_api.py:224`.
- **Gaps stay gaps.** A wholesale period with fewer than half of its trading days observed counts as missing and is
  never filled; H01 reports the thin periods as INSUFFICIENT_DATA (`modules/hypotheses/evaluators/explained.py:197`).
- **Uncertainty.** The expected movement comes from the price explanation model with its 95 % prediction interval
  and its per-period band. The residual is reported with that interval, not as a finding. Each evaluation lists its
  uncertainty items and limitations (`HypothesisEvaluation.uncertainty`, `.limitations_uz`).
- **Data quality (§20).** A quarantined or rejected observation never becomes the event's movement; it is shown as a
  dated quality marker with the reviewer's decision. Test: `tests/hypotheses/test_hypotheses_api.py:1078`.
- **Market DNA by id.** Each run records, per enterprise, the Market DNA parameter set known by the event start
  (evidence `dna:<entity_id>`), or DNA's reason when there is none. Test:
  `tests/hypotheses/test_hypotheses_api.py:1183`.
- **Reproducible and audited.** The engine version is `hypotheses-engine/1.0.0` (`modules/hypotheses/engine.py:52`).
  Each run stores its snapshot, as-of date, code version, every hypothesis, method and reused-service version, and the
  sha256 of the files it used. Every `hyp` table except evidence requests is append-only (test:
  `tests/hypotheses/test_hypothesis_schema.py:25`). A recalculation keeps each hypothesis's version unless the
  analyst asks for the current registry (test: `tests/hypotheses/test_hypotheses_api.py:541`).
- **Counterfactual.** For a mechanism, the engine prefills a simulation scenario and compares the simulated path with
  the observed one; paths that the observations cannot tell apart are grouped, not ranked (tests:
  `tests/hypotheses/test_hypothesis_counterfactual.py:40`, `:124`).

## 5. Tests

- `cd server && uv run pytest -rf --tb=short -p no:warnings tests/hypotheses`, run under `var/gate.lock` on
  `628ab53` (2026-12-03 14:11): **159 passed** in 68.7 s.
- The tests named in section 4 prove the claims made there. The scenario suite
  (`tests/hypotheses/test_hypothesis_scenarios.py`, 21 tests) runs directive 07's scenarios: missing internal costs,
  product mismatch gating the economic hypotheses, shared model evidence, future rows not changing an as-of result,
  and others.

## 6. Done and not done

Done and tested:
- the 14-hypothesis registry, versioned and insert-only;
- the engine with gates, the two-dimension result, the evidence graph, shared-evidence rules and as-of views;
- missing evidence turned into evidence requests and recommended actions; analyst records, reviews and recalculation;
- the case report; observed against expected with its chart primitives, quality markers and replay frames;
- counterfactual comparison through the simulation engine; Market DNA parameter sets recorded by id;
- a demo seed that evaluates the demo cases on the current snapshot (`modules/hypotheses/demo.py`).

Not done:
- H14 1.1.0, two known refinements:
  - on exchange deal data, several deals by one seller on one day at different prices are normal and should not
    count as conflicting prices (section 7);
  - quality findings on the exchange registry name the deal, but H14 matches them by observation id, so it does not
    see them there. The observed-against-expected chart does show them, because it matches both keys.
- The per-event inspector endpoint, the event lookup by signal or episode, and a read-only API for the AI analyst.
- H04 and H06 on retail availability and promotions: fiscal's retail contract exists, but the evaluators do not read
  it yet.
- A case on observed (real) market data is not seeded; the seeded demo cases use the labelled synthetic registry
  sample.

## 7. Risks and limitations a juror could raise

- **The demo cases are synthetic.** They run on the organizer's fictional registry sample of exchange deals,
  labelled «Namuna ma’lumot» and evaluated in synthetic_evaluation mode. They show how the engine works, not a
  finding about a real market. Their prices are exchange (wholesale) deal prices, never retail prices.
- **An assessment is not a probability or a verdict.** «Qo‘llab-quvvatlovchi dalil bor» means the available data
  is in line with the mechanism; several mechanisms can produce the same observed movement, and the matrix shows
  them side by side.
- **A residual is not proof.** An unexplained residual (H11) is a reason to request evidence, never evidence of
  unlawful pricing.
- **Many results are INSUFFICIENT_DATA.** Internal costs, receipts, ownership links and retail promotions are often
  absent. The engine says so and turns each gap into a request instead of guessing.
- **H14 is conservative by design.** When data integrity is uncertain, it gates the hypotheses that need a clean
  series (H10 price leadership, H11 residual synchronization), so a contaminated series cannot read as coordination.
  - On exchange deal data it fires because one seller can have several deals on one day at different prices, which
    is normal there. Example: cement on 2025-04-04, 866 956, 823 718 and 810 726 so‘m/t; the check is
    `modules/hypotheses/evaluators/quality.py:217-219`.
  - This gated H10 and H11 in 3 of the 6 live events. It is a known refinement (Not done) and belongs in the Q&A
    limitations.
- **No defensible model, no attribution: «Model izohlay olmasa, izoh bermaydi».**
  - The price explanation attributes a move to drivers only when they forecast better than drift by more than one
    standard error (`modules/explanation/engine.py:383-391`). Otherwise it withholds the attribution with the reason
    and keeps only the expected path and its interval (`modules/explanation/engine.py:945-947`).
  - On TK-2026-0002 the model's out-of-sample skill is −0.030: it does not beat the naive forecast. TK-2026-0001 has
    no decomposition at all. Show the observed-against-expected comparison only with that caveat.
  - Verified live at 14:22 (`GET /api/v1/price-explanations/{id}`, judge persona Tahlilchi):
    - TK-2026-0002's three explanations have `attribution_defensible: false`, with the limitation «Omillar modeli
      namunadan tashqari prognozda faqat drift modelidan bir standart xatodan ortiq aniqroq emas …». Drivers in the
      model: trend and USD/UZS. The explanations:
      - `01a23ad3-f919-73d0-ae16-5bc1322ef4a9` and `01a23ad3-f4e0-786e-9dfa-d9269ef2a123`, read by me;
      - `01a23ad3-f0d1-744c-95b6-015fb951c602`, from xray-hypweb's re-pull at 09:22:19 UTC
        (`var/presentation/raw/price-explanations-live-tk2.json`).
    - The withholding is visible in the product: the workspace and `/narx-izohi` show «Omillar bo‘yicha taqsimot
      ko‘rsatilmaydi — …» with the reason (states S2 and S7 in hypweb's file).
    - TK-2026-0001's explanation `01a23ad3-eb83-7254-9e6a-d0ae64453a96` is not decomposed at all: «Narx o‘zgarishi
      tarkibiy qismlarga ajratilmadi: hodisagacha 3 ta yaroqli o‘zgarish; model uchun kamida 24 ta kerak».
    - Every explanation also carries «Qoldiq — mavjud ma’lumot izohlamagan qism. U kartel faoliyati yoki kelishuv
      isboti emas …».
  - TK-2026-0002's residuals are autocorrelated: Ljung–Box p = 0.019 for …db706d and 0.021 for the other two. One
    more reason not to read the residual as a finding.
- **The model's fit window: the start is not shown.** The `fit_window.start` of the model reference is the event's
  baseline start, not the training start (`modules/hypotheses/evaluators/explained.py:185`, found by xray-dna). The
  lead decided on no server change: hypweb's approved UI fix builds the caption from `fit_window.end` and the model's
  `training_rows` instead («o‘qitish: bazaviy davr … gacha, 67 davr»). The training figures are 68 daily periods up to
  24.09.2026 for …db706d and 67 up to 11.09.2026 for …9191c5 and …9d42c1 (`diagnostics.training_rows`). Do not quote
  an older «moslash 11.09 – 11.09» caption.
- **TK-2026-0001 and TK-2026-0002 are stale.** A newer snapshot was built after they were seeded, and the
  workspace says so. The deck uses TK-2026-0003, whose runs are on the current snapshot `snp_20261203T092100_4b0329`.
  A later snapshot build would mark them stale too. Re-read before quoting.

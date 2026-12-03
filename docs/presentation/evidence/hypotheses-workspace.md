# Evidence: the investigation workspace and observed against expected (directive 12, §13 and §21)

Owner: xray-hypweb (UI side). The engine side, covering the 14 hypotheses, their methods, the evidence, the missing
data and the next actions, is in `hypotheses.md` (xray-hypotheses). Both files quote the same pull.

## Provenance of every number below

- **Server:** the deployed demo, `https://xray.86-106-181-114.sslip.io`.
- **Account:** the one-tap judge persona **Tahlilchi (hakam)**; no privileged session.
- **Pulled:** 2026-12-03T09:11:07Z, read-only.
- **Raw JSON:** `var/presentation/raw/hypotheses-live-2026-12-03T0911Z.json` (git-ignored). Every call returned 200:
  - `GET /api/v1/hypotheses/registry`, which lists 14 definitions;
  - `GET /api/v1/cases?limit=50`;
  - per case: `…/market-events?limit=100` and `…/hypothesis-records?limit=100`;
  - per event:
    - `…/hypothesis-runs?event_id=`
    - `…/hypotheses?event_id=&run_id=`
    - `…/evidence-graph`
    - `…/missing-evidence`
    - `…/recommended-actions`
    - `…/hypotheses/report`
    - `…/market-events/{event_id}/observed-expected?run_id=`
- **Data class:** every number here is on the organizer's **synthetic** sample (`uzex_registry_sample`, data class
  `synthetic_evaluation`). The product labels it "Sintetik baholash", and the case titles start with "Namuna". It is not
  uzex.uz data and not a retail price, and it must never be added to observed counts.
- **Re-pull:** the round 2 deploy at about 14:40 may change ids. Re-run the pull before any number goes on a slide.

## The two demo cases

Each case has 3 market events and 1 stored run per event.
- **Run settings:** methodology `hypotheses/1.0.0`, retrospective, created 2026-12-03 around 07:35Z.
- **Series:** daily, price type `executed` (bitim narxi), unit so‘m/t.

**TK-2026-0001**, case `01a23ad3-c3a2-7bf1-ad9f-83a7461391ba`. Portlandsement ЦЕМ II/В-К 32,5Н, reverse auction (teskari auksion).

| Event | Type | Change | Window | Run | Observed points | Expected path |
|---|---|---|---|---|---|---|
| `01a23ad3-e870-7b20-a6f3-f5e907cd398c` | sudden_price_increase | +13.63 % | 04.04.2025 | `01a23ad3-e8b7-701e-9186-a610d3d0fc5e` | 6 | none |
| `01a23ad3-dd3f-7a2b-8ea5-0ecb7b685ae8` | sudden_price_increase | +46.99 % | 02.05.2025 | `01a23ad3-de16-7ef6-86fe-62a479761431` | 7 | none |
| `01a23ad3-e411-7313-a35d-03a297650172` | persistent_price_increase | +18.02 % | 04.07–14.07.2025 | `01a23ad3-e46d-73aa-b366-a7da69f3aac4` | 17 (2 §20 quality markers) | none |

For all three events the API says: "Narx izohi modeli bu hodisa uchun yaroqli kutilgan harakat bermadi (dekompozitsiya
yo‘q)." The workspace then draws only the observed series and shows that sentence under "Kutilgan qiymat
ko‘rsatilmaydi" (`web/src/features/hypotheses/blocks/ObservedExpectedBlock.tsx:135`).

**TK-2026-0002**, case `01a23ad3-c3f1-7ebb-9ae1-183f2b7efd5b`. Kungaboqar yog‘i, рафинированное, English auction (ingliz auksioni).

| Event | Type | Observed | Expected (95 % interval) | Residual, z | Run | Model (`price_explanation/1.1.0`) |
|---|---|---|---|---|---|---|
| `01a23ad3-f5a6-7719-ba05-966650db706d` | sudden_price_increase, 29.09.2026 | +29.98 % | −1.32 % (−23.35 % … +27.06 %) | +31.71 %, z = 2.14 | `01a23ad3-f5f3-78a7-bcae-10aa7ee2fa62` | `01a23ad3-f919-73d0-ae16-5bc1322ef4a9` |
| `01a23ad3-f1c0-722c-b0c1-ef95389191c5` | persistent_price_increase, 14.09–29.09.2026 | +42.38 % | −4.25 % (−42.97 % … +60.76 %) | +48.70 %, z = 1.50 | `01a23ad3-f21f-7c97-8b30-f1d1322913b5` | `01a23ad3-f4e0-786e-9dfa-d9269ef2a123` |
| `01a23ad3-ec6b-7a87-85ed-98ca129d42c1` | abnormal_benchmark_deviation, 14.09–29.09.2026 | +42.38 % | −4.25 % (−42.97 % … +60.76 %) | +48.70 %, z = 1.50 | `01a23ad3-ecc6-7a9c-a8ed-d7450bfdc377` | `01a23ad3-f0d1-744c-95b6-015fb951c602` |

Path sizes per event:
- **…db706d:** 6 observed points, 4 expected-path points, 2 residual points.
- **…9191c5 and …9d42c1:** 14 observed points, 13 expected-path points, 6 residual points each.

### The model's own diagnostics (field `expected.model.diagnostics`)

| Event | Training rows | Out-of-sample RMSE (vs naive) | Out-of-sample skill | Ljung–Box p | Drivers | Stability |
|---|---|---|---|---|---|---|
| …db706d | 68 | 0.0723 (0.0702) | −0.030 | 0.019 | trend, usd_uzs | stable |
| …9191c5 / …9d42c1 | 67 | 0.0730 (0.0709) | −0.030 | 0.021 | trend, usd_uzs | stable |

**The engine's own verdict.** `GET /api/v1/price-explanations/{id}?eval=1` for all three models (pulled
2026-12-03T09:22:19Z, raw `var/presentation/raw/price-explanations-live-tk2.json`) returns
`attribution_defensible: false` with `decomposition_valid: true`, 17 factors, and the limitation "Qoldiq … kartel
faoliyati yoki kelishuv isboti emas". So by §13's own test ("where a model has been defensibly fitted") these are **not**
defensible fits, and the product says so: the factor attribution is withheld with its reason (the factor region on S2,
the waterfall on S7: "Omillar bo‘yicha taqsimot ko‘rsatilmaydi"). That withholding is itself a proof element.

**Lead's decision (2026-12-03, about 14:30).**
- The observed-against-expected chart shows *how the product reasons*. It is never a finding.
- The live withholding of the attribution («… drift modelidan … aniqroq emas») is the proof of honesty.
- For the sugar case, check `attribution_defensible` once its runs exist. If true, it can be the example; if false,
  this same framing applies.

**How to say it.**
- The skill is negative: out of sample, the expected path does no better than a naive no-change forecast on this
  sample.
- So the comparison shows *how the product reasons*: what the factors would have implied, how wide that uncertainty
  is, and that the residual is not proof.
- It is not a finding about the market.
- For …9191c5 the observed +42.38 % lies **inside** the 95 % interval.
- For …db706d the observed +29.98 % lies just above the interval's upper edge (+27.06 %).

Both readings are on screen:
- the movement chart;
- the residual line "Qoldiq … — omillar izohlamagan qism, kelishuv yoki qonunbuzarlik isboti emas"
  (`ObservedExpectedBlock.tsx:153`);
- the interval named as "95 % bashorat oralig‘i, hodisa ehtimoli emas" (`:157`).

**Same-product contrast, from the engine's assessments.** Interpretation is in `hypotheses.md`.
- On the one-day jump (…db706d), H13 "Auksion mexanizmi va talab bosimi" has supporting evidence.
- On the persistent rise (…9191c5), H13 is contradicted and H14 "Ma’lumot yaxlitligi yoki kuzatuv xatosi" is supported.
- So the same product gets different explanations for different movements.

## What the workspace shows (done, deployed, browser-checked on the live server)

Route: `/tekshiruvlar/:caseId/gipotezalar` (`web/src/features/hypotheses/routes.tsx:14`). The regions, in
`HypothesesPage.tsx`:

1. **Event strip (`:292`, `EventSummary.tsx`):**
   - the type, product, change in the market's up/down colours, and window;
   - the data-class and quality badges;
   - the retrospective as-of date;
   - "Bozorni takrorlash" (market replay);
   - details on demand.
2. **Observed against expected (`:299`, `ObservedExpectedBlock.tsx:97`):**
   - drawn on the PriceChart (lightweight-charts);
   - observed, the expected path dashed, the 95 % band edges dashed, the shaded event window;
   - baseline and as-of markers, and the §20 data-quality markers;
   - the source line (source, frequency, unit, period, data class);
   - the movement chart with the interval, the residual line, and a values table;
   - choosing a point opens the source row: file, row and sha256.
3. **Hypothesis matrix (`:320`):**
   - both status dimensions, the evaluation status and the evidence assessment;
   - supporting and contradicting counts, missing data, method and next step;
   - filters;
   - no probability anywhere (`HypothesesPage.tsx:55`).
4. **Evidence inspector (`:326`):**
   - the selected hypothesis with its evidence and source rows;
   - the meaning of its assessment, including "Bu qonunbuzarlik yo‘qligini ham, borligini ham bildirmaydi"
     (`status.ts:65`);
   - the counterfactual drawer.
5. **Factor explanation (`:338`):** withheld, with the reason, when the drivers do not beat drift.
6. **Action queue (`:339`):** the next investigative steps.

Shared elsewhere:
- **`/narx-izohi/:id`:** the same block draws the explanation run (dna's page). Synthetic runs open only in evaluation mode
  (`?eval=1`).
- **`/qayta-korish`:** steps through the recorded dates only. It has play and speed controls, a scrubber and
  annotations, and the frame is kept in the URL. Under reduced motion it steps without playback.

Tests:
- `vitest run src/features/hypotheses`: 9 files, **146 passed** at branch head 8d57e86, run under the gate lock
  on 2026-12-03 at 14:17.
- Typecheck, lint and build are green; the index chunk is 391.59 kB.

Live check, 2026-12-03 at 14:13, Tahlilchi (hakam), 1920×1080:
- states S2 (then with H14 open), S5 and S7 below render with no console errors and no failed API requests;
- the strip's change carries the up colour (`data-direction="up"`, +42,38 % on S2);
- no horizontal overflow.

## Not done, in plain words

- **Page height:** /gipotezalar is long, about 5.5 screens at 1920×1080, measured live on S2. There is no one-screen
  terminal layout (GAPS 07.VIS).
- **Residual path:** the API serves `residual_path`, but the chart does not draw it. The residual is stated in text and in
  the movement chart.
- **Factor overlay:** the economic-factor overlay still uses the older ECharts view, because PriceChart has no second axis.
- **Replay mode in production:** hidden from the deployed terminal mode switch. `/qayta-korish` opens from the event
  strip's link; the mode itself needs e79852c (session/hypweb), which is not in the final round. The replay has no map
  frames (atlas).
- **Counterfactual:** a drawer inside the inspector, not its own region (07.R6).
- **Shared canvas:** surveillance's case canvas does not compose these blocks yet (09.CANVAS).

## Screenshot states for phase B

Steps for every state:
- after the round 2 deploy, sign in at `/kirish` with one tap on **Tahlilchi** (shown as "Tahlilchi (hakam)");
- 1920×1080;
- keep every "Sintetik baholash" and "Namuna" label in frame.

| # | State | URL and steps |
|---|---|---|
| S1 | Case list with both demo cases | `/tekshiruvlar` |
| S2 | Workspace, persistent rise, H04 in the inspector (inconclusive, 2 missing items: what evidence is needed next) | `/tekshiruvlar/01a23ad3-c3f1-7ebb-9ae1-183f2b7efd5b/gipotezalar?hodisa=01a23ad3-f1c0-722c-b0c1-ef95389191c5&gipoteza=H04` (top of the page) |
| S3 | **Observed against expected** (crop of S2, element `#narx`) | Same URL. Shows the band, the window, the residual line and the model name |
| S4 | Hypothesis matrix | Same URL; scroll to "Gipotezalar jadvali" |
| S5 | The contrast: one-day jump, H13 supported | `/tekshiruvlar/01a23ad3-c3f1-7ebb-9ae1-183f2b7efd5b/gipotezalar?hodisa=01a23ad3-f5a6-7719-ba05-966650db706d&gipoteza=H13` |
| S6 | Next actions and missing evidence | S2's page, the action queue. Its "Keyingi qadam" count is the `evidence_requests` of `recommended-actions`, not `analytical_actions`; across the 6 events there are 64 requests (xray-hypotheses' count) |
| S7 | Explanation run on the same chart | `/narx-izohi/01a23ad3-f4e0-786e-9dfa-d9269ef2a123?eval=1` |
| S8 | Market replay | From S2's strip, click "Bozorni takrorlash" |

Notes on the states:
- **Target case:** the lead wants the deck on sugar. xray-hypotheses has proposed a labelled sugar demo case (likely
  TK-2026-0003, with fresh runs on the current snapshot). Once it exists, S2–S8 move to it, and its ids replace the ones
  above.
- **Inspector choice:** S2 opens H04 rather than H14. H14's support on the persistent rise comes from a check that
  counts several same-day deals at different prices as contradicting prices, which is over-cautious on exchange data
  (`hypotheses.md` states the limitation).
- **S8:** re-check it after the deploy. Before 0295bae, leaving a chart page by an in-app link crashed into the error
  boundary; 0295bae fixes that. The URL is `/qayta-korish?dataset_id=uzex_registry_sample&product_key=sunflower_oil~bf174a68&price_type=executed&from=2026-09-14&to=2026-09-29&case=01a23ad3-c3f1-7ebb-9ae1-183f2b7efd5b`.
- **Previews:** captured live on 2026-12-03 at 14:13, not for the deck, in xray-hypweb's scratchpad. Retake them in
  phase B.
- **TK-2026-0001:** don't use it for the observed-against-expected slide, since it has no expected path. It is a fair
  example of the product *declining* to draw one.

## Risks a juror could raise

1. **Data:** every hypothesis output shown is on the synthetic organizer sample; there is no observed-data case. The
   labels are on every surface; say so first.
2. **Model quality:**
   - out-of-sample skill is −0.03, so the model does not beat a naive forecast;
   - Ljung–Box p ≈ 0.02, so the residuals are autocorrelated;
   - the 95 % intervals are very wide (−43 % … +61 %).
   - Do not present the expected path as a market finding.
3. **The caption "moslash 11.09.2026 – 11.09.2026" is wrong about its start** (answered by xray-dna, 2026-12-03 ~14:25):
   - `fit_window.end` is right: it is the run's `model_spec.training_end`, the base period; training stops there.
   - `fit_window.start` is the event's own baseline (`ctx.event.baseline_period.start`, set by the hypotheses
     evaluator, `evaluators/explained.py`, `_model_reference`), not where training starts.
   - The model trains on every observed grid period before the event, from the series' first usable period to the
     base period: `diagnostics.training_rows` = 67 periods here, not one day. The run stores no training start today.
   - The honest caption is the end plus the count, e.g. "o‘qitish: bazaviy davr 11.09.2026 gacha, 67 davr"
     (UI: `ObservedExpectedBlock.tsx:159`). Not fixed: directive 12 phase A allows no product changes; the fix is
     offered to the lead. Until then, if S3 is captured, the speaker says "trained on 67 daily periods up to 11.09".
4. **Stale runs:** all 6 runs were computed on snapshot `snp_20261203T072313_4301c8`, older than the current
   `snp_20261203T082107_8e42ed` (xray-hypotheses). A stale badge shows in screenshots of these two cases; fresh runs
   (or the sugar case) avoid it.
5. **Retrospective runs:**
   - the as-of dates are after each event, and the runs were created on 2026-12-03;
   - the inspector says "Retrospektiv tahlil: real vaqt natijasi emas";
   - do not call them real-time detections.
6. **Prices:** sunflower oil at 41 448 442 so‘m/t (S3's last point) is a synthetic value.
7. **Case titles vs the opening event:**
   - the case titles quote one event: TK-2026-0001 "46.99 %" is event …685ae8, and the title uses a dot decimal;
   - the workspace opens on the first event (+13.63 % for TK-2026-0001);
   - use the `?hodisa=` URLs above so the title and the strip agree.
8. **Price axis:** PriceChart's axis prints prices without thousands separators (the legend has them). This is visible in S3.

## Claim → proof

| Claim | Proof element |
|---|---|
| We evaluate competing explanations, not just detect a rise | S2, S4, S5; the matrix in the raw JSON (run ids above) |
| We say what evidence is needed next | S2 (H04's missing items), S6; `recommended-actions` in the raw JSON |
| We show what the price would have done on the factors, with its uncertainty | S3; the model id and diagnostics above, including the negative skill |
| We withhold an attribution our model cannot defend | `attribution_defensible: false` for all 3 TK-2026-0002 models; S2's factor region and S7's waterfall say why |
| A residual is never presented as proof | `ObservedExpectedBlock.tsx:153`, `:157`; `status.ts:65`; `HypothesesPage.tsx:55` |
| Every number traces to its source row | S3, then click a point: file, row and sha256 |
| Synthetic data is never passed off as observed | the badges in S1–S7; `data_origin = synthetic_evaluation` for all 6 events |

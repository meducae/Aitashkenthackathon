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

## The slide case: sugar, TK-2026-0003

Case id `01a23b3c-031d-778e-904a-95dc3690275e`, created for the deck by xray-hypotheses through the supervisor:
- **Case:** seller S-39b7d036, Shakar, English auction (ingliz auksioni), executed price (bitim narxi), so‘m/t, daily.
  Lead hakam-investigator; hakam-analyst is a member, so Tahlilchi (hakam) sees it.
- **Runs:** methodology `hypotheses/1.0.0`, retrospective, on snapshot `snp_20261203T092100_4b0329`, not stale.
- **Data:** `uzex_registry_sample`, `synthetic_evaluation`. The case title starts with "Namuna", and the list shows
  "Namuna maʼlumot: tashkilotchining sintetik birja bitimlari namunasi, haqiqiy bozor maʼlumoti emas".
- **Pulled:**
  - my pull: 2026-12-03T09:45:06Z, `var/presentation/raw/hypotheses-live-sugar-2026-12-03T0945Z.json`;
  - the explanations: 09:45:27Z, `var/presentation/raw/price-explanations-live-tk3.json`;
  - xray-hypotheses' own pull: `hypotheses-sugar-live-2026-12-03T0942Z.json`.

| Event | Type, window | Observed | Expected (95 % interval) | Residual, z | Run | Explanation |
|---|---|---|---|---|---|---|
| `01a23b3c-1202-70c8-b9cd-3dd954590bb7` | sudden_price_increase, 26.06.2026 (**the slide example**) | +22.82 % | −0.12 % (−7.23 % … +7.53 %) | +22.97 %, z = 5.49 | `01a23b3c-1253-7095-90d7-7d596af7c866` | `01a23b3c-1b86-7cb8-afa1-89eb760b5012` |
| `01a23b3c-0404-7887-aafe-d23cfcdd2644` | persistent_price_increase, 28.05–01.06.2026 (the contrast) | +25.62 % | −0.64 % (−11.94 % … +12.12 %) | +26.43 %, z = 3.81 | `01a23b3c-04f5-7d7c-9bcd-2e75c5293a56` | `01a23b3c-10cd-7dbd-b9ee-bb40f5ca332b` |
| `01a23b3c-1c88-7153-ade4-124ed6fb7060` | abnormal_benchmark_deviation, 26.06.2026 | +22.82 % | as the sudden event | as the sudden event | `01a23b3c-1ce7-71a7-a444-ecbc830709b7` | `01a23b3c-2990-7e74-a019-e98deae2fd87` |

Path sizes:
- **Sudden and benchmark events:** 19 observed points, 2 expected-path points (25.06 → 26.06).
- **Persistent event:** 21 observed points, 4 expected-path points, 2 §20 quality markers.

Model diagnostics:

| Model | Training periods | Out-of-sample RMSE (vs naive) | Skill | Ljung–Box p | Drivers |
|---|---|---|---|---|---|
| Sudden and benchmark events | 554 (to 25.06.2026) | 0.0365 (0.0363) | −0.006 | 0 | trend, usd_uzs |
| Persistent event | 538 (to 27.05.2026) | 0.0341 (0.0339) | −0.006 | 0 | trend, usd_uzs |

`attribution_defensible` is **false** for all three explanations (`decomposition_valid` true, 17 factors). The lead's
framing applies (below): the chart shows how the product reasons, and the withholding is the proof of honesty.

**Reading the sugar chart honestly.**
- The observed rise lies far outside the 95 % interval (z = 5.49 and 3.81).
- But Ljung–Box p = 0, so the model's residuals are strongly autocorrelated. Its intervals are then too narrow, and z
  overstates the surprise. Never quote "z = 5.49" as an anomaly score.
- The skill of −0.006 means the factors add nothing over a no-change forecast.
- The product says the residual is "omillar izohlamagan qism, kelishuv yoki qonunbuzarlik isboti emas", and it
  withholds the attribution.

**Engine assessments** (interpretation in `hypotheses.md`):
- **Sudden rise:** H13 "Auksion mexanizmi va talab bosimi" is supported; H04 is inconclusive; H10 and H11 are gated
  by H14 (the over-cautious same-day-prices check, a limitation in `hypotheses.md`); 8 evidence requests and 5
  analytical actions (`recommended-actions`, checked in my pull).
- **Persistent rise:** H13 is contradicted.

## The two earlier demo cases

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

## Screenshot states for phase B (the sugar case)

Steps for every state:
- sign in at `/kirish` with one tap on **Tahlilchi** (shown as "Tahlilchi (hakam)");
- 1920×1080;
- keep every "Sintetik baholash" and "Namuna" label in frame.

All states below were checked live on 2026-12-03 at about 14:47, at 1920×1080: no console errors, no failed API
requests, no horizontal overflow.

| # | State | URL and steps | Checked live |
|---|---|---|---|
| S1 | Case list with the sugar case | `/tekshiruvlar` | TK-2026-0003 listed with its "Namuna" note |
| S2 | Workspace, sudden rise, H13 supported in the inspector | `/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e/gipotezalar?hodisa=01a23b3c-1202-70c8-b9cd-3dd954590bb7&gipoteza=H13` (top of the page) | Inspector "H13 · Auksion mexanizmi va talab bosimi … Qo‘llab-quvvatlovchi dalil bor"; page 5.2 screens tall |
| S2b | Same event, H04: what evidence is needed next | Same URL with `&gipoteza=H04` | "Xulosa chiqarib bo‘lmaydi … masala ochiq" |
| S3 | **Observed against expected** (crop of S2, element `#narx`) | S2's URL | Band, baseline and as-of markers, residual line, caption "o‘qitish: bazaviy davr 25.06.2026 gacha, 554 davr" |
| S4 | Hypothesis matrix | S2's URL; scroll to "Gipotezalar jadvali" | |
| S5 | The contrast: persistent rise, H13 contradicted | `/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e/gipotezalar?hodisa=01a23b3c-0404-7887-aafe-d23cfcdd2644&gipoteza=H13` | "Mavjud ma’lumot zid"; caption "… 27.05.2026 gacha, 538 davr"; 2 quality markers |
| S6 | Next actions and missing evidence | S2's page, the action queue | Its count is the event's `evidence_requests` (8 for the sudden rise, xray-hypotheses) |
| S7 | Explanation run on the same chart | `/narx-izohi/01a23b3c-1b86-7cb8-afa1-89eb760b5012?eval=1` | "Omillar bo‘yicha taqsimot ko‘rsatilmaydi" with its reason |
| S8 | Market replay from the case | S5's page → "Bozorni takrorlash" (the persistent event's window) | 3 recorded dates, 7 annotations; the in-app link works (0295bae) |
| S8-wide | Market replay over the whole run-up | `/qayta-korish?dataset_id=uzex_registry_sample&product_key=sugar%7Ed73afc36&price_type=executed&case=01a23b3c-031d-778e-904a-95dc3690275e&from=2026-05-15&to=2026-06-26` | 30 recorded dates, 43 annotations |

Notes on the states:
- **Use `?hodisa=`.** The workspace opens on one of the three events by itself; the URLs above pin the one the slide
  needs.
- **Not S8 from the sudden rise.** Its window is one day (26.06), so the replay has 1 recorded date.
- **Episode prices in S8.** The replay's episode list prints raw decimal strings ("14948480.0000 → 18360259.0000
  so‘m/t", `MarketReplayBlock.tsx:193`). Fixed with the lead's OK (commit after f08945f on session/hypweb), due in the
  next web round. Capture S8 after that round ships; until then crop or collapse that list.
- **Previews:** captured live, not for the deck, in xray-hypweb's scratchpad. Retake them in phase B.
- **Earlier cases:** TK-2026-0002's states (the same URLs with its ids above) still work. TK-2026-0001 has no expected
  path, and is a fair example of the product *declining* to draw one.

## Risks a juror could raise

1. **Data:** every hypothesis output shown is on the synthetic organizer sample; there is no observed-data case. The
   labels are on every surface; say so first.
2. **Model quality:**
   - out-of-sample skill is −0.006 (sugar) and −0.03 (TK-2026-0002): the model does not beat a naive forecast;
   - Ljung–Box p is 0 (sugar) and ≈ 0.02 (TK-2026-0002): the residuals are autocorrelated;
   - on sugar this makes the interval too narrow, so z = 5.49 overstates the surprise;
   - on TK-2026-0002 the intervals are very wide (−43 % … +61 %);
   - `attribution_defensible` is false for all six explanations.
   - Do not present the expected path or the z as a market finding.
3. **The caption "moslash 11.09.2026 – 11.09.2026" is wrong about its start** (answered by xray-dna, 2026-12-03 ~14:25):
   - `fit_window.end` is right: it is the run's `model_spec.training_end`, the base period; training stops there.
   - `fit_window.start` is the event's own baseline (`ctx.event.baseline_period.start`, set by the hypotheses
     evaluator, `evaluators/explained.py`, `_model_reference`), not where training starts.
   - The model trains on every observed grid period before the event, from the series' first usable period to the
     base period: `diagnostics.training_rows` = 67 periods here, not one day. The run stores no training start today.
   - The honest caption is the end plus the count, e.g. "o‘qitish: bazaviy davr 11.09.2026 gacha, 67 davr"
     (UI: `ObservedExpectedBlock.tsx:159`). **Fixed** with the lead's OK (444e8b3) and deployed: live, the sugar
     chart reads "o‘qitish: bazaviy davr 25.06.2026 gacha, 554 davr".
4. **Stale runs:** the 6 runs of TK-2026-0001 and TK-2026-0002 were computed on snapshot `snp_20261203T072313_4301c8`,
   older than `snp_20261203T082107_8e42ed` (xray-hypotheses), and show a stale badge. The sugar runs are on
   `snp_20261203T092100_4b0329` and show none (checked live).
5. **Retrospective runs:**
   - the as-of dates are after each event, and the runs were created on 2026-12-03;
   - the inspector says "Retrospektiv tahlil: real vaqt natijasi emas";
   - do not call them real-time detections.
6. **Prices:** sugar at 17 848 663 so‘m/t (S3's last point, 26.06.2026) is a synthetic sample value, as is sunflower
   oil's 41 448 442 so‘m/t on TK-2026-0002.
7. **Case titles vs the opening event:**
   - the case titles quote one event: TK-2026-0001 "46.99 %" is event …685ae8, and the title uses a dot decimal;
   - the workspace opens on the first event (+13.63 % for TK-2026-0001);
   - TK-2026-0003's title quotes the persistent rise ("3 marta, jami 25.62 %"), while the slide example is the
     sudden rise;
   - use the `?hodisa=` URLs above so the title and the strip agree, and say which event is on screen.
8. **Price axis:** PriceChart's axis prints prices without thousands separators (the legend has them). This is visible in S3.
9. **Replay episode prices:** raw decimal strings in S8's episode list, fixed for the next web round (see the S8 note).

## Claim → proof

| Claim | Proof element |
|---|---|
| We evaluate competing explanations, not just detect a rise | S2, S4, S5; the matrix in the raw JSON (run ids above) |
| We say what evidence is needed next | S2b (H04, inconclusive), S6; `recommended-actions` in the raw JSON |
| We show what the price would have done on the factors, with its uncertainty | S3; the model id and diagnostics above, including the negative skill |
| We withhold an attribution our model cannot defend | `attribution_defensible: false` for all 3 sugar and all 3 TK-2026-0002 models; S2's factor region and S7 say why |
| The same product, different movements, different explanations | S2 (H13 supported, sudden rise) against S5 (H13 contradicted, persistent rise) |
| A residual is never presented as proof | `ObservedExpectedBlock.tsx:153`, `:157`; `status.ts:65`; `HypothesesPage.tsx:55` |
| Every number traces to its source row | S3, then click a point: file, row and sha256 |
| Synthetic data is never passed off as observed | the badges in S1–S8; `data_origin = synthetic_evaluation` for all 9 events of the three cases |

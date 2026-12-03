# Evidence: the Market Digital Twin on screen (directive 12, `twin`, screens and UI)

Owner: xray-simweb. The engine, calibration, detector and impact methodology is in `twin.md` (xray-simulation); this
file gives the screen states to capture and the numbers the deployed lab shows, each with its source.

## How this was read

- Deployed product: https://xray.86-106-181-114.sslip.io, read on 2026-12-03 between 14:05 and 14:15 (Tashkent).
- Sign-in: the judge one-tap personas only (`POST /api/v1/auth/judge-sign-in`, roles `analyst` and `data_operator`).
  Both personas hold `simulation.run`, so both see the scenario editor (the rerun path).
- Browser: Chromium through Playwright at 1920×1080, read-only. No console errors and no failed API requests on any
  state below.

## The run the lab opens

`/simulyator` without a run in the link opens the newest finished showcase run whose calibration is admissible on the
current snapshot (`web/src/features/simulator/model.ts` `pickPair`).

| Item | Value | Source |
|---|---|---|
| Scenario run | `01a23b03-556b-7a52-8ea0-10918d8c91d6` (artefact `fd05461926b4…`) | `GET /api/v1/simulation/runs?showcase=sugar_market&status=succeeded&evaluation=false` |
| Paired baseline | `01a23b03-556c-7c84-96d4-8cff7b9de330` (same seed, common random numbers) | same |
| Scenario | `01a23b03-5554-7992-8f3f-6d6f5a008a4a`, «Shakar bozori — kalibrlangan raqamli egizak» | `GET /api/v1/simulation/scenarios/{id}` |
| Configuration | start 2026-11-02, 365 days, seed 20261202, 20 replicates, product `shakar`, 40 owners, 89 virtual agents in 11 virtual districts (V-1…V-11), engine `sim-engine.3` | scenario spec; run `n_agents`, `engine_version` |
| Shock | `wholesale_price` +10 % from day 90, open-ended; the server's note: «Birja ma’lumoti yo‘q: 10% — ssenariy farazi» | scenario spec `shocks[0]` |
| Calibration | run `01a23b03-4f20-7f1e-bdec-c2b32282c67d`, parameter set `01a23b03-5505-7dea-987f-1fc65000418a`, snapshot `snp_20261203T082107_8e42ed`; verdict `admissible` («Kalibrlash manbalari joriy snapshotda o‘zgarmagan») | run `summary`, `calibration_admissibility` |
| Virtual districts | 11, observed region `toshkent_shahri`, location dispersion sd 0.0339 | run `summary.virtual_districts` |
| Compute | 44.9 s wall time for the pair; detector screening on 3 replicates | run `metrics` |

Note: an older showcase pair, `01a23ae6-6335-7052-88fe-b60707b394b2` / `01a23ae6-6335-7ec5-b0a4-e7fa71676573` (one
virtual region, created 07:55 UTC), is also listed and admissible; the lab does not open it by default. Every number in
this file belongs to `01a23b03-556b-…`.

## Numbers the lab shows for that run

All are simulation outputs, labelled «Simulyatsiya» in the product, with the 2.5–97.5 % range over the 20 paired
replicates.

| Figure (as labelled) | Value | Range | Source |
|---|---|---|---|
| Oxirgi davrdagi narx farqi | +5,37 % | 4,941 … 5,696 | `POST /api/v1/simulation/compare` (weekly), fact `final_period_diff_pct` |
| Bir birlikka o‘rtacha farq | 542 so‘m/birlik | 497,67 … 598,15 | `GET /api/v1/simulation/runs/{scenario}/consumer-impact?group_by=total` |
| Qat’iy savat farqi (jami) | 1 769 065 901 so‘m | 1 646 499 515 … 1 928 058 850 | same |
| Simulyatsiya xarajati o‘zgarishi | 1 228 355 408 so‘m | 1 143 546 159 … 1 338 262 095 | same |
| Miqdor o‘zgarishi | −1,18 % | | same |
| Iste’molchi ortiqchaligi o‘zgarishi | −1 754 793 439 so‘m | −1 911 802 992 … −1 633 637 370 | same |
| Observed series (for context) | SIAT monthly average market price of `sugar~62e875a1`, 58 observations, 01.01.2022–01.10.2026, last 12 211 000 so‘m/t | | `GET /api/v1/observations/series?dataset_id=siat_3780&product_key=sugar~62e875a1&price_type=average_market&freq=month` |
| Calibration targets (examples) | monthly price growth 0,0120 ± 0,0035 (n 99, 01.01.2013–01.04.2021, siat_3780); seasonal amplitude 0,0543 ± 0,0386 (n 35) | | `GET /api/v1/calibration/runs` (the run's calibration) |
| Inspector, district V-1 | fixed basket difference 206 987 043 so‘m (191 974 680 … 225 192 067) | | consumer impact `group_by=region` |

## Screen states to capture (1920×1080, a judge persona)

Common start: open the URL, tap «Tahlilchi (hakam)» on the sign-in page, then «Bozor simulyatori» in the rail (or go to
`/simulyator`). Wait until the playback chart has drawn.

1. **Baseline against scenario (directive screenshot 8).** `/simulyator` as it opens: the title, the settings line
   (seed, horizon, agents, replicates, «Kalibrlangan to‘plam», paired baseline, artefact), the «Natija» strip (+5,37 %
   in the up colour) and «Hisoblangan holatlar» (weekly baseline and scenario paths with their ranges). For the shock's
   propagation, press play or drag the scrubber past day 90 (early February 2027): the price chain under the chart
   shows each stage's values for the selected week. Keep the «Simulyatsiya» badges and the
   «Simulyatsiya natijasi — kuzatuv emas» notice in the crop.
2. **Observed against simulated, with the verdict.** Scroll to «Tahlil»; the tab «Kuzatilgan va hisoblangan» is
   selected by default. It shows the verdict line, the observed SIAT chart (so‘m/t, «Agregat kuzatuv» badge) and, on
   its own chart, the scenario and baseline averages with the scenario's 2,5 % and 97,5 % bounds (so‘m/kg,
   «Simulyatsiya» badge). Capture both charts together; do not crop out either unit or badge.
3. **Consumer impact.** Tab «Iste’molchiga ta’sir»: the figures in the table above and the monthly fixed-basket chart.
4. **Calibration.** Tab «Kalibrlash»: the method (`direct_moments+district_level+cv_check.v2`), the activated set and
   the targets table (value ± SE, n, window, observed source).
5. **Virtual geography.** Button «Inspektor», tab «Hudud»: V-1…V-11 with per-district values and the label «Virtual
   hudud: haqiqiy tuman emas». This is the only spatial view of the twin: it is never drawn on a real map.
6. **Rerun by a judge.** «Ssenariy muharriri» opens a drawer with Mezon beside «Ssenariy qanday ishlaydi» and a copy
   of the showcase («… (nusxa)»). Change the shock (for example wholesale +10 % to +20 %), press «Tekshirish va
   saqlash», then «Ishga tushirish». The lab switches to the new run and Mezon presents beside the progress line until
   the results arrive (xray-simulation measured about 14 s for a judge rerun through the worker). The new run is the
   judge's own: its numbers differ from the showcase and must not be quoted as the showcase's.

7. **Detector evaluation (directive screenshot 9), evaluation B.** Read live at 14:45. Open
   `/simulyator?run=01a23b3d-5096-71bb-b16b-17ec402574db` (a run of the evaluation scenario
   «Detektor baholash: shakar — sintetik kelishuv va umumiy zarba (yashirin haqiqat)»), then «Tahlil» → «Detektor
   baholash». It is the test split: 5 pairs × 3 observation replicates = 15 samples, with seeds
   `split_seed(20261202, "test", 0..4)`. The ids and methodology are in `twin.md` §15. The table as deployed:

   | Detector (as labelled) | Aniqlik@5 | Qamrov@20 | Hodisa aniqligi | Hodisa qamrovi | Kechikish | Bazaviyda soxta kartalar |
   |---|---|---|---|---|---|---|
   | Chakana: kunlik sinxronlik | 20% (15/75) | 100% (15/15) | 100% (15/15) | 100% (15/15) | 0,0 kun (n=15) | – (no cards) |
   | Oddiy birga harakat (taqqoslash uchun) | 20% (15/75) | 100% (15/15) | 68% (15/22) | 100% (15/15) | 0,0 kun (n=15) | 100% (3/3) |
   | Birja: haftalik sinxronlik | 19% (14/75) | 93% (14/15) | 42% (14/33) | 93% (14/15) | 4,0 kun (n=14) | 100% (17/17) |
   | Kunlik kuzatuv qoidalari | 0% (0/75) | 0% (0/15) | 0% (0/5 707) | 0% (0/15) | – | 100% (3 425/3 425) |

   Keep the «Diqqat: Sintetik baholash» notice in the crop: these numbers describe the detectors on a synthetic
   scenario with hidden ground truth, not cartel detection accuracy on the real market. 20 % is the Aniqlik@5
   ceiling here (one hidden episode per sample, one-to-one matching, five slots), not a weak score. Daily
   surveillance's 0/15 is structural: its single-series cards cannot reach the owner match the scorer requires
   (`twin.md` §15 has the sentences to reuse). When 5a59b98 (approved, next web round) is deployed, the table adds
   «Yashirin maqsadlar» (15 for each detector), «Ssenariyda soxta kartalar» and «Umumiy zarba paytida soxta». On a
   scenario without hidden coordination it shows «o‘lchanmaydi» instead of a 0 % precision.
8. **One-month price scenario.** `/simulyator/bir-oylik`, live since round 1 (226d5c4); the rail shows «Bir oylik
   narx ssenariysi» under «Simulyatsiya — kuzatuv emas». It opens on uzex.uz price levels («Kuzatilgan · ochiq
   manba»), the first product in the open window (ammonium nitrate, a contract), «Minimal narx», and the first seller
   in its list, shown here as «Sotuvchi A». Capture or present this page with the seller's name blurred (in the
   selector, the chart title, the sellers' table and the assumptions), as the screening slide masks it as
   «Sotuvchi A»: the deck names no real enterprise. The chart shows the observed prices up to the base day 02.12.2026 as a solid line and the
   one-month conditional result as a dashed line (`POST /api/v1/simulation/price-scenario`, 200). To show an effect,
   set «USD/UZS o‘zgarishi» to 10 and «Mahalliy xarajat o‘zgarishi» to 5: the page recomputes, and the sellers'
   table shows the new value and the difference. The page says «Prognoz emas; kuzatuvlar o‘zgarmaydi», and
   «Farazlar va ularning manbasi» lists every input with its source. Sugar has no trades in the open uzex.uz window,
   so this frame cannot use the sugar example.

Not capturable as results today:

- **Sensitivity.** Tab «Sezgirlik»: no sensitivity runs exist for the showcase scenario yet.

## Done and not done (the lab's UI)

Done and deployed:
- The lab with the run list, the scenario editor (12 shock targets), the playback of baseline against scenario with
  ranges, the price chain, the response, consumer impact, calibration, detector evaluation and sensitivity tabs, and
  the inspector.
- Observed against simulated on PriceChart, the calibration verdict on every run (decision 13), and the showcase
  opening by default.
- The selected run held in the terminal state (`?run=`).

Deployed with round 1 (226d5c4): the one-month page in production, and the run's live context in the workspace rail
(id, status, period, calibration and scenario, or the one-month page's title).

Not done:
- A shared time axis between the observed and simulated charts: they are two separate charts.
- The Simulation mode in the shared terminal layout's panels.
- A spatial schematic of V-1…V-11 beyond the inspector's list.

## Risks and limitations a juror could raise

- **"Is this a forecast?"** No. The page says «Prognoz emas» and every result is labelled as simulation output on
  virtual agents, not real enterprises.
- **"Why do the observed and simulated charts use different units?"** SIAT publishes so‘m per tonne, the model works
  in so‘m per kilogram. Each chart keeps its published unit, and nothing is converted in the browser. The calibrated
  level is consistent: 12 211 000 so‘m/t observed for October 2026, against a first simulated weekly average of
  12 272,72 so‘m/kg on 2026-11-02 and 13 801,49 so‘m/kg on 2027-11-01, over 53 weeks
  (`GET /api/v1/simulation/runs/01a23b03-556b-7a52-8ea0-10918d8c91d6/results?freq=week`, table `price_paths`,
  `price_wavg`).
- **"Is the +10 % shock real?"** No. It is a scenario assumption, as the server's own note says: there is no exchange
  data for sugar in the open uzex.uz window.
- **"Are V-1…V-11 real districts?"** No. They are virtual, sized from Tashkent city's calibration sample, and never
  named or mapped as real districts.
- **"Where are the detector metrics?"** None have been computed on the deployed server (see above). Directive 12 §15
  allows only computed metrics, and `twin.md` gives the methodology and any metrics computed elsewhere with their
  scope.
- **The consumer-impact totals are large numbers.** They depend on the model's demand assumptions (agent counts and
  demand shares are scenario assumptions, as the inspector says). They are simulated differences, not national
  consumer losses or cartel damages.
- **The one-month page shows the unit as «unknown»** («Narx, unknown», «378 182,00 unknown»): the uzex.uz lot prices
  carry no unit, and the server sends the word `unknown`. Fixed in c4c0827 ( the page then says
  «birlik ko‘rsatilmagan»), approved for the next web round. Until it is deployed, crop the axis label.
- **PriceChart's screen-reader summary** says «N ta kuzatuv» for simulated points too (web's component,
  `web/src/charts/price/PriceChartView.tsx:451`). It is not visible on the slide, but worth a wording fix.

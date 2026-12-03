# Claim-to-evidence report (directive 12 §32)

Owner: xray-review. Every number on a slide is checked against the deployed server, read through a judge persona
(«Tahlilchi (hakam)», GET only), never a privileged session.

**Pass 1: slides 1–7**
- Deck: `presentation/deck/deck.html` at platform/v1 `6d62009`.
- Server: https://xray.86-106-181-114.sslip.io, snapshot **`snp_20261203T092100_4b0329`**, read 2026-12-03 14:24–14:50.

**Verdicts**

| Mark | Meaning |
|---|---|
| ✅ live | re-read on the live server in this pass |
| ✅ ev | from an evidence file; not re-read, because the call is a POST or a long computation |
| ⚠ | true, but the wording should be qualified |
| ❌ | wrong or unsupported; fix or remove |

**Result of pass 1:** 0 ❌, 3 ⚠ (nits), every number accounted for.

## Whole-deck checks

| Check | Result |
|---|---|
| Overclaiming words («birinchi», «yagona», first, only, unique, isbot, kartel) | none found in slides 1–7 |
| Detector metrics (precision@5, recall@20) | none shown ✅. `GET /detector-evaluations` is still 0; keep it that way unless an evaluation is stored |
| Observed and synthetic never summed | ✅ slide 4 keeps 2 035 / 729 / 67 575 / 500 000 apart. The 2 529-day CBU base-rate step series is left out, as data.md advises |
| Real seller name masked | ✅ «Sotuvchi A» on slide 5 |
| Snapshot cited | ✅ slides 4 and 5 cite `4b0329`, the live snapshot. Slide 6 cites the calibration snapshot `8e42ed`, and the run is admissible on `4b0329` (see slide 6) |

## Slide 1, title

No numbers.
- ✅ The emblem attribution is present: «Wikimedia Commons, jamoat mulki».
- ✅ The disclaimer is present: «mahsulot davlat yoki UZEX xizmati emas».

## Slide 2, the problem

No numbers. The slide states that time, staff and loss figures are deliberately left out ✅.

⚠ «Skrining algoritmini sinab ko‘radigan nazoratli muhit esa umuman yo‘q» is an absolute claim about the status quo.
Its only source is the team's own workflow description. Suggest qualifying it: «… bizga ma’lum ish jarayonida yo‘q».

## Slide 3, the approach

No numbers. The menu names match `web/src/workspace/nav.ts` ✅.

## Slide 4, the data

| Claim on slide | Proof | Re-read | Verdict |
|---|---|---|---|
| 2 035 observed exchange prices = 1 804 monitoring + 231 weekly quotes, 05.10–02.12.2026 | `GET /sources/datasets` | uzex_monitoring 1 804 (05.11–02.12), uzex_weekly_quotes 231 (05.10–16.11) | ✅ live |
| 729 daily USD/UZS rates, 29.12.2023–03.12.2026 | same | cbu_rates 729, 2023-12-29..2026-12-03 | ✅ live |
| 67 575 aggregated prices: narx.stat.uz 14 regions, 206 districts, 9 weeks; SIAT Tashkent since 2013 | same | narxstat_weekly 62 094 + siat_3780 5 481 = 67 575 | ✅ live; regions, districts and weeks from data.md §3 ✅ ev |
| 30 simulation parameters: 7 estimated, 23 assumptions; 3 calibrations succeeded | `GET /simulation/parameters` → counts; `GET /calibration/runs` | estimated_from_data 7, scenario_assumption 23; 3 runs, all `succeeded` | ✅ live |
| 500 000 organizer deals, not real, not retail | `GET /sources/datasets` | uzex_registry_sample 500 000, synthetic_evaluation | ✅ live |
| 21 quality findings; 6 rows quarantined (USD in a so‘m row); 1 325 empty SIAT cells not filled | `GET /sources/datasets/{id}/quality` | narxstat local_extreme 14 + weekly quotes stated_currency 6 + scale_break 1 = 21; weekly quotes `quarantined: 6`; SIAT `missing_published_values` 1 325 | ✅ live |

⚠ The class label «Baholangan» sits on the 30-parameter figure, and 23 of those parameters are assumptions, not
estimates. The line under the figure says so, so this is acceptable. A tighter label would be «Baholangan va
faraz».

## Slide 5, screening on real uzex.uz monitoring

| Claim on slide | Proof | Re-read | Verdict |
|---|---|---|---|
| Sotuvchi A, ammonium nitrate «Б» in bags, upper bound: +4,15 %, 3 701 234 → 3 855 000 so‘m/t | `GET /surveillance/price-episodes?dataset_id=uzex_monitoring`, episode `3d3b6369…` | cumulative_pct 4.154452, before 3 701 234, end 3 855 000, unit t | ✅ live |
| Ongoing episode 24.11–02.12.2026, 7 rises, price_episode v3 | same | start 2026-11-24, end 2026-12-02, ongoing, increases 7, rule_version 3 | ✅ live |
| One-day jump +8,08 % (11.11.2026), sudden_price_increase v1 | `GET /surveillance/signals?dataset_id=uzex_monitoring` | change_pct 8.0789, 3 701 000 → 4 000 000, previous day 10.11 | ✅ live |
| 0 comparable sellers | same signal, `baseline` | benchmark_series 0 | ✅ live |
| 4 alternative explanations; ownership not verified | screening.md §4 | — | ✅ ev |
| Test table: +8/0 → group-specific d = +8,0 pp; +8/+8 → common shock; +4/+2 → not distinct | `server/tests/screening/signals/test_signals_grouping.py` | — | ✅ ev |
| Sample: LPG, week of 03.08.2026, group +6,07 %, control +7,41 % → common shock; labelled «Sintetik baholash» | `GET /analysis/synchronization?dataset_id=uzex_registry_sample` (a 20 s computation) | — | ✅ ev, labelled ✅ |

## Slide 6, the market simulator

| Claim on slide | Proof | Re-read | Verdict |
|---|---|---|---|
| +5,37 % final-period difference, range 4,94…5,70 % | `POST /simulation/compare` (twin.md) | — (POST, not run by review) | ✅ ev |
| +541,77 so‘m/kg, range 497,67…598,15 | `GET /simulation/runs/01a23b03-556b…/consumer-impact?group_by=total` | interval 497.667…598.149 over 20 replicates | ✅ live (interval), point ✅ ev |
| 1 kg a day buyer: +197 746 so‘m a year | same | `illustrative_units_per_day` 1.0 | ✅ ev |
| 89 virtual agents, 11 virtual districts V-1…V-11; 365 days; seed 20261202; sim-engine.3; 20 paired replicates | `GET /simulation/runs/01a23b03-556b…` | n_agents 89, horizon 365, seed 20261202, engine sim-engine.3, replicates 20, role scenario, succeeded | ✅ live |
| Shock +10 % from day 90, an assumption | scenario spec (twin.md) | — | ✅ ev, labelled as an assumption ✅ |
| Calibration valid on the current snapshot | run `calibration_admissibility` | status `admissible`, «Kalibrlash manbalari joriy snapshotda o‘zgarmagan», on `4b0329` | ✅ live |

⚠ «Kalibrlash SIAT oylik narxlari bo‘yicha» is incomplete. The calibration also uses the CBU USD/UZS path and narx.stat.uz's
district cost level (twin.md §14). Suggest: «Kalibrlash: SIAT, MB kursi va narx.stat.uz».

ℹ Unit: the API labels the per-unit effect «so‘m/birlik». The slide and twin.md say so‘m/kg, because the price level
is set per kg. This is consistent; xray-simulation can confirm in one line.

## Slide 7, the live demo and QR

| Claim on slide | Proof | Re-read | Verdict |
|---|---|---|---|
| One tap as a judge, no login or password | `GET /auth/judges` | 200, 6 personas «… (hakam)» | ✅ live |
| QR opens xray.86-106-181-114.sslip.io | `presentation/assets/qr/demo-qr.png`, decoded independently with Core Image CIDetector (the generator uses Vision) | exactly 1 code = `https://xray.86-106-181-114.sslip.io`; GET / 200, no redirect; Let's Encrypt certificate valid to 2027-03-03; `/auth/session` 204, so no session is embedded | ✅ live |
| Readable URL under the code | slide text «xray.86-106-181-114.sslip.io» | — | ✅ |

**Pending:** the scan from the exported PDF page (§29), at deck v1.

## Pending for pass 2 (deck v1, 17:00)

- Every slide added after slide 7, against `claims_probe.py` (re-run at the time of the pass).
- The QR scanned from the rendered PDF page.
- The visual pass (§33) on the rendered pages.

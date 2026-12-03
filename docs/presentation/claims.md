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

## Pass 1b: deck b80c895, 13 slides

xray-landing's local render, `exports/deck/deck.pdf` (14:47). Slide numbers follow this render. Live reads were taken
at about 15:00 on snapshot `4b0329`.

Status of pass 1's three nits: xray-landing accepted all three (slide 2 qualified; «Baholangan va faraz»; «Kalibrlash:
SIAT, MB kursi va narx.stat.uz»).

| Slide | Claim | Proof | Re-read | Verdict |
|---|---|---|---|---|
| 5 terminal | Sugar, narx.stat.uz weekly: 12 655 261 → 12 222 712 so‘m/t | `GET /observations/series?dataset_id=narxstat_weekly&product_key=sugar~25740219&price_type=average_market&freq=week` | 9 rows, first 2026-09-28 12 655 261.43, last 2026-11-23 12 222 711.84 | ✅ live |
| 6 where | Toshkent shahri +0,68 % | `GET /observations/regions?dataset_id=narxstat_weekly&product_key=sugar~25740219&price_type=average_market` | 12 419,26 vs 12 335,93 so‘m/kg, +0.68 %, +83,33 so‘m | ✅ live |
| 6 where | Yashnobod −83,33 so‘m/kg; lines 4515 and 4522 | `GET /geographic-markets/observations?…&region_id=toshkent_shahri&price_type=district_average` | 13 000 → 12 916,67 so‘m/kg, −83,333…, −0,64 %, source narx.stat.uz/data; lines from demo.md (`sed -n 4515p`) | ✅ live; lines ✅ ev |
| 8 DNA | 554 profiles; 15 512 parameters: 1 392 observed, 44 estimated, 14 076 not identifiable | `GET /market-dna/profiles?dataset_id=uzex_monitoring&latest=true` | 554 profiles (total). The per-state counts come from dna.md's paged aggregation and add up: 1 392 + 44 + 14 076 = 15 512 | ✅ live (count), ✅ ev (states) |
| 8 DNA | Up frequency 49,5 % (Wilson 44,7–54,4 %), 406 changes, on the sample, labelled «Sintetik baholash · tashkilotchi namunasi» | `GET /market-dna/decision-history` (dna.md §2) | — | ✅ ev, labelled ✅ |
| 9 hypotheses | TK-2026-0003, sugar, English auction, 26.06.2026: 14 948 480 → 18 360 259 so‘m/t, +22,82 %; «Namuna ma’lumot», exchange deal price, not retail | `GET /cases/01a23b3c-031d-…/market-events` (investigator persona) | event `01a23b3c-1202…` sudden_price_increase, before 14 948 480, after 18 360 259 (ratio +22,82 %), baseline 25.06, as of 27.06; run on `4b0329` | ✅ live |
| 9 hypotheses | The 14 rows: H14 and H13 supporting; H07 contradicting; H02 consistent; H04 and H05 inconclusive; H03 and H12 insufficient data; H10 and H11 not evaluated (H14 gate); H01, H06, H08 and H09 not applicable; 8 requests | `GET /cases/{id}/hypotheses?event_id=…&run_id=01a23b3c-1253…`, `/recommended-actions` | identical, row for row; evidence_requests 8 | ✅ live |
| 9 hypotheses | H13 premium 17,67 % | evidence graph of the same run | — | ✅ ev |
| 10 simulator | as slide 6 of pass 1 | — | — | ✅ (the calibration nit is accepted) |
| 11 AI analyst | 11 895 000 → 11 920 000, about +0,2 %, 4 of 7 weeks, unit not stated; stored session 03.12.2026 13:52, said aloud | analyst.md §2 | — | ✅ ev |
| 12 differentiation | C, NV and OV marks per capability; the allowed sentence («O‘qigan rasmiy materiallarimizda … tasvirlamaydi») | differentiation.md §2–3 | every cell matches the evidence matrix | ✅ ev |
| 13 demo | QR on the exported PDF page | Core Image decode of page 13 | 1 code = the exact URL at 1440×810 (QR 314 px, 39 % of the page height) and at half size (157 px) | ✅ live |

**⚠ Slide 9, important: H14 is shown as a real data problem.**
- The slide headlines «MA’LUMOT MUAMMOSI BIRINCHI», and H14 reads «bir kunda 2 ta zid narx». The engine's own evidence
  file (hypotheses.md §6–7) says this check is over-cautious on exchange deals: one seller's several deals on one day at
  different prices are normal there. A fix (H14 1.1.0) is planned.
- On TK-2026-0003, H14 is «supporting» on all 3 events, and that gate is why H10 and H11 are not evaluated.
- A juror who asks «what data problem?» gets a known false alarm.
- Suggest one caption line, e.g. «H14 1.0.0 ehtiyotkor: birjada bir kunda bir nechta bitim odatiy; tuzatish
  rejalashtirilgan», or keep the gate message without calling it a data problem.
- Q&A Q16 already carries this limitation.

**⚠ Slide 9: the runs are retrospective.**
- All three runs are marked retrospective (as of 27.06 and 02.06, created on 03.12).
- The slide text has no «Retrospektiv»; the product page shows it. Keep the label in any screenshot, and never call it
  a real-time detection.

**⚠ Slide 12: the source line says «OECD DAF/COMP/WP3 (2022) tekshirilgan: 03.12.2026».**
- The OECD notes were read only through search-engine extracts: one.oecd.org answered 403 (differentiation.md, mark [X]).
- So «tekshirilgan» overstates it. Suggest «qidiruv ko‘chirmasi orqali o‘qilgan» or drop the OECD reference; epant.gr
  was read directly [V].

## Detector evaluation, now stored live (read about 15:05)

Source: `GET /detector-evaluations` lists 4 evaluations, all `succeeded`, test split, job `01a23b3c-49b9-7d7b…`.
- **Scenario** `01a23b3c-49ac…`, «Detektor baholash: shakar — sintetik kelishuv va umumiy zarba (yashirin haqiqat)».
- **Population:** 40 owners with 1–3 branches (89 virtual stores) in 11 virtual districts; one product, shakar;
  180 days from 2026-11-02.
- **Built-in events:** a common wholesale shock of +10 % from day 30, and a hidden coordination of 4 owners, +8 %, on
  days 100–113.
- **Size:** 5 independent runs × 3 replicates = 15 samples with 15 targets. Only the seeds are held out: the
  population and the event design are the same in both splits.

| Detector | Event recall | Event precision | False during common shock | Delay | Cards (scenario / baseline) |
|---|---|---|---|---|---|
| `retail_daily_sync` v1 | 15/15 | 15/15 | 0/15 | 0 days | 15 / 0 |
| `exchange_weekly_sync` v2 | 14/15 (0,93) | 14/33 (0,42) | 6/33 (18 %) | 4 days | 33 / 17 |
| `naive_comovement` v1 (baseline) | 15/15 | 15/22 (0,68) | 5/22 (23 %) | 0 days | 22 / 3 |
| `daily_surveillance` v1 (per-series, not a group detector) | 0/15 | 0/5 707 | 2 848/5 707 | — | 5 707 / 3 425 |

**Rules for any slide that uses these numbers:**
- Say «sintetik ssenariy, 15 namuna, bitta dizayn». It is never real-market accuracy.
- precision@5 cannot exceed 0,2 here, because every sample has one target and the metric always divides by 5.
  Do not show 0,2 without that note; better, show event precision.
- The naive baseline beats `exchange_weekly_sync` on precision. A comparison slide must show that, not hide it.
- Most of `exchange_weekly_sync`'s false cards come from same-owner branches (10) and independent moves (7).

## Speaker script check (var/directives/12-speaker-script-uz.md, 8 slides)

The full list went to the supervisor at about 15:05, and the user approved every correction («Ha, hammasini kirit»).
The exchange-rate line stays a question, with no result quoted. Pass 2 checks that each correction is in the PDF.

| # | Script claim | Verdict | Correction to look for |
|---|---|---|---|
| S0 | The product named FAIRTECH | ⚠ The Competition Committee has an official «FAIR TECH» system | the product is not presented as a state system: «FairTech tanlovi uchun…», or «davlat tizimi emas» |
| S2 | «…umumiy iqtisodiy omillar bilan izohlanishini» | ⚠ | «izohlanadimi-yo‘qmi, tekshirishga yordam beradi» |
| S4a | «ulgurji narxga kechikib javob beradi» | ⚠ not identifiable on any live profile | an observed parameter, or «valyuta kursiga kechikib (namunada baholangan)» |
| S5a | «sinxronlik, benchmark, chastota va sezgirlikni birgalikda tahlil qilamiz» | ⚠ separate methods; sync and benchmark cannot run on real data (one seller per spec) | «alohida usullar bilan» |
| S5b | «risk signallari» | ⚠ | «tekshiruv signallari (ustuvorlik tartibi, ehtimollik emas)» |
| S6a | «10 ta sotuvchi, 3 ta hudud, 3 ta mahsulot va 180 kunlik sinov ma’lumotlari» | ❌ no such dataset | 40 owners (89 virtual stores), 11 virtual districts, 1 product (shakar), 180 days, a common shock and a hidden coordination |
| S6b | «bir nechta sotuvchining narxi bir vaqtda oshganini ko‘ryapmiz» | ⚠ real data cannot show this | «sintetik sinovda» |
| S6c | «tizim ularni alohida tahlil uchun ajratadi», as a live demo | ⚠ API and evaluation only, no UI screen | shown as the evaluation result or the test table |
| S7a | «ulgurji narx 10 foizga oshsa…» | ✅ +5,37 % (4,94–5,70) and +541,77 so‘m/kg, from a stored run; 10 % is an assumption | «virtual chakana bozorda» |
| S7b | «Valyuta kursi o‘zgarsa…» | ⚠ the engine supports `usd_uzs`, but no stored run exists | kept as a question with no result (user's decision) |
| S8a | «…jarayonini tezlashtirish» | ⚠ not measured | «tezlashtirishga yordam berish maqsadida» |
| S8b | «Keyingi bosqichda real ma’lumotlar bilan validatsiya» | ⚠ undersells | «ochiq real manbalarda ishlaydi; keyingi bosqich — real holatlarda validatsiya va ruxsatli sotuvchi/chek ma’lumotlari» |

True as written: slides 1 and 3; slide 4's «odatiy xatti-harakatidan farq»; slide 5's principle and «hech kimni
ayblamaydi»; slide 7's «algoritmlarni sinash mumkin» (now measured) and «AI raqamlarni to‘qib chiqarmaydi»; slide 8's
integration plan.

## Pass 2: the 8-slide pitch, session/landing 5a9b9d3

- PDF: `presentation/exports/pitch/pitch.pdf`, sha256 `159d9bb870e6fb4302377b6457b6260158571b3e70072c24226e17813dfb449e` (verified).
- Script: `docs/presentation/script-uz.md`.
- **Verdict: PASS**, with 5 visual or wording nits (below).

### The approved corrections (S0–S8b): 12/12 applied

| # | On the slides | In the spoken script |
|---|---|---|
| S0 | «Narxlar skriningi»; FairTech only as the challenge name; «mahsulot davlat yoki UZEX xizmati emas» on slides 1 and 8 | «Narxlar skriningi» throughout |
| S2 | «Umumiy iqtisodiy omillar bilan izohlanadimi-yo‘qmi» | ✅ |
| S4a | not on the slides | removed: «tez-tez o‘zgartiradi … bozor o‘rtachasidan farq qiladi» |
| S5a, S5b | «Tekshiruv signallari: ustuvorlik tartibi, ehtimollik emas» | «alohida usullar bilan», «tekshiruv signallarini (ustuvorlik tartibi, ehtimollik emas)» |
| S6a | «40 ta ega (89 ta virtual do‘kon), 11 ta virtual tuman, 1 mahsulot (shakar), 180 kun», labelled «Sintetik sinov ma’lumoti» | the same |
| S6b, S6c | the result on the slide; no live click | «sintetik sinovda»; «Slaydda (jonli bosish o‘rniga)» |
| S7a | «virtual chakana bozorda» | the same |
| S7b | «Valyuta kursi o‘zgarsa…? — keyingi ssenariy savoli», no result | a question only |
| S8a, S8b | «tezlashtirishga yordam berish»; «Bugun platforma ochiq real manbalarda ishlaydi…» | the same |

The three flags from pass 1b are resolved: the H14 «ma’lumot muammosi» wording is gone, «retrospektiv tahlil» is on
slide 5, and the OECD line is gone.

### Numbers

| Slide | Figures | Verdict |
|---|---|---|
| 3 | 12 655 261 → 12 222 712; 2 035; 729; 67 575; 500 000 (synthetic, apart) | ✅ live |
| 4 | 49,5 % [44,7–54,4], 406 changes (synthetic); 554 profiles; 1 392 / 44 / 14 076 of 15 512 | ✅ live and ✅ ev |
| 5 | the test table; LPG +6,07 % against +7,41 % (synthetic); Sotuvchi A +4,15 %, 3 701 234 → 3 855 000, 24.11–02.12, 7 rises; TK-2026-0003 +22,82 %, H13 17,67 %, 8 requests, retrospective | ✅ live and ✅ ev |
| 6 | 15/15 events, 0 days delay, 0 false during the common shock (`retail_daily_sync`, scenario 01a23b3c-49ac…) | ✅ live (`/detector-evaluations`, read 15:05) |
| 7 | +5,37 % [4,94–5,70]; +541,77 so‘m/kg [497,67–598,15]; +197 746 so‘m; 89 agents, 11 districts, 365 days, seed 20261202; analyst 11 895 000 → 11 920 000, about +0,2 % | ✅ live and ✅ ev |
| 8 | «testlar: server 1 525, veb 1 144» | ⚠ `pytest --collect-only` on platform/v1 (my branch base) collects 1 532; the web count is not confirmed. Suggest «1 500+ server, 1 000+ veb», or name the commit and the command |

### QR (§29)

Decoded from the PDF pages themselves with Core Image:
- page 6: 199 px at 1440×810, and 100 px at half size;
- page 8: 146 px, and 72 px at half size.

Both decode to exactly `https://xray.86-106-181-114.sslip.io`; the readable URL is printed under each code. The site
answers 200 over valid TLS with no session embedded. **PASS.**

### Visual pass (§33), PASS with nits

Pages were rendered at 1920×1080 from the PDF and inspected one by one. The composition varies from slide to slide:
dark, light and split grounds, with no repeated card grid. Type is readable; the Uzbek ‘ and ’ render correctly; there
is no overflow, and the PDF holds all 8 pages.

1. Slide 7: the AI-analyst screenshot is clipped mid-sentence at the right edge.
2. Slides 4 and 6: the synthetic headline figures (49,5 %, 15/15, 0) are in green, while the deck's own README reserves
   copper or gold with hatching for synthetic data. The labels are present.
3. Slide 6: the monitoring screenshot begins with a half-cut signal card at the top left.
4. Slide 3: callouts 1, 3 and 4 cover values. The screenshot's watch shows «Paxta yog‘i −0,00 %» in red: the product's
   rounding colours a change that rounds to zero as a fall.
5. Slide 8: the test counts (see the numbers table).

## Pass 3: the pitch at session/landing 08fdfd5 (final candidate)

- PDF sha256 `7c0c02ac7295825ef5ba65129ebc59734e57998b07dfac8924a2d68e365314f3`, verified.
- Pages 1, 2 and 5 render byte-identical to 5a9b9d3. Only slides 3, 4, 6, 7 and 8 changed, and each was inspected at
  1920×1080.
- **Verdict: PASS. No open item.**

| Pass 2 nit | Now | Verdict |
|---|---|---|
| Slide 7: the analyst screenshot was clipped | the whole answer column, ending «…7 haftadan faqat 4 tasida kuzatuv bor.»; nothing cut | ✅ |
| Slide 8: test counts | «testlar: server 1 500+, veb 1 000+» (1 532 server tests collected on platform/v1) | ✅ |
| Slides 4 and 6: synthetic figures in green | 49,5 % in copper; 15/15 and 0 in gold, beside the hatched mark | ✅ |
| Slide 6: a half-cut card | the crop starts below it, without the sidebar | ✅ |
| Slide 3: callouts over values | the callouts sit beside their elements; the TradingView caption stays legible | ✅ |

**QR:** decoded again from PDF pages 6 and 8, at full and half size: exactly `https://xray.86-106-181-114.sslip.io`. ✅

**Known and non-blocking:** «Paxta yog‘i −0,00 %» in red inside the slide 3 screenshot. This is the product's rounding:
a change that rounds to zero is coloured as a fall. xray-landing reported it to the lead.

## Still open

- Re-check only the slides that change after 5a9b9d3, and repeat the QR scan on the final export.

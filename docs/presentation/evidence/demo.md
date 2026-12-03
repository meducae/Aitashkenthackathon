# Evidence: the live demo path (directive 12 §28)

Owner: xray-accept06, with xray-narx06. Verified on the public demo **https://xray.86-106-181-114.sslip.io** on
2026-12-03, 14:10–14:19 (Tashkent), before the round-2 deploy. The browser was Chrome 1920×1080 driven by Playwright,
with reduced motion on. The only session was the judge persona «Tahlilchi» (analyst; one tap on /kirish, no password,
display name «Tahlilchi (hakam)»). Market-watch snapshot: `snp_20261203T082107_8e42ed` (`built_at` 2026-12-03T08:21:07Z,
from `GET /api/v1/observations/market-watch`). Every value below was read from the deployed screen or its API, never
typed in by hand. Re-check after each deploy (§6).

## 1. Path in one line

Sign in as «Tahlilchi» → /monitoring (sugar) → /hududlar → Toshkent shahri → Yashnobod, −83 from two source rows →
Chilonzor on 18 Nov → «Keyingi tekshiruv» → exchange side (sugar is absent from the open uzex.uz window; the case shown
is the labelled synthetic sample) → case TK-2026-0001 → «Gipotezalar» (14 hypotheses, evidence, missing data, next
steps) → /simulyator (the calibrated sugar twin, the baseline against the scenario) → the stored AI analyst session as
the labelled fallback.

## 2. Steps, exact navigation and the verified result

| # | §28 step | Presenter does | Screen shows (verified) | Source |
|---|---|---|---|---|
| 1 | Open the product | Open `https://xray.86-106-181-114.sslip.io/kirish`. Under «Hakamlar uchun», tap **«Tahlilchi»** (its text is «Bozor tahlili, signallar, AI tahlilchi va tekshiruv ochish.»). | You land on **/monitoring**, «Monitoring markazi». The header shows «Tahlilchi (hakam)». | `POST /api/v1/auth/judge-sign-in` |
| 2 | Select a monitored commodity | Stay on /monitoring. Sugar is the default product of the regional panels. | Market watch reads «Shakar: 12 222 712 so‘m/t, o‘rtacha bozor narxi, 23.11.2026, haftalik. O‘zgarish 16.11–23.11: −0,64%. Chakana. Manba: narx.stat.uz…». The page has the panels «Hududlar bo‘yicha narx: Shakar» and «Narx dinamikasi: Shakar». | `GET /observations/market-watch?registry=essential_goods`, `GET /observations/regions?dataset_id=narxstat_weekly&product_key=sugar~25740219&price_type=average_market` |
| 3a | Inspect actual geographic price behaviour | In the sidebar, click **«Mahalliy bozorlar»** (/hududlar). On the republic map or the ranked table, choose **«Toshkent shahri»**, then on the district map click **«Yashnobod»**. Keyboard alternative: Tab 28×, Enter, Tab 3×, Enter. | `?region=1726&district=1726290`. The evidence sheet reads «Shakar, Yashnobod»: **12 917 so‘m/kg**, 25-noyabr 2026, **▼ −83 so‘m**. It also shows «Aniq farq: −83.333333333334 so‘m/kg (manba qatorlaridan qayta hisoblangan); butun so‘mgacha yaxlitlangan, yarmi juft songa». Current row: `narxtahlil-2026-11-25.csv` line **4515**, sha256 6da1e8441ca08dd5…. Previous row: `narxtahlil-2026-11-18.csv` line **4522**, 943c22bc6791072d…. «Manbadagi satr (o‘zgartirilmagan)» opens the verbatim rows. The check line reads «Farq shu ikki manba satridan olingan: 4515-satr 12916.666666666666 − 4522-satr 13000 = −83.333333333334 so‘m/kg». | `GET /geographic-markets/observations?dataset_id=narxstat_weekly&product_key=sugar~25740219&region_id=toshkent_shahri`; `GET /sources/lineage?dataset_id=narxstat_weekly&observation_id=1726290:174:2026-11-23:district_average` (and …-16); the files match `sed -n 4515p` and `shasum -a 256` (NARX-NAZORATI.md §9.2) |
| 3b | (one selection, one source) | On the date strip press **←** (18 Nov), then click **«Chilonzor»**. | `?region=1726&district=1726294&frame=2026-11-16`: **12 400 so‘m/kg, ▼ −200**. Current row: `narxtahlil-2026-11-18.csv` line **4523**. Previous row: `narxtahlil-2026-11-11.csv` line **4528**, 6b814ec2fbefc63c…. Value, file, line and hash change together. The SIAT panel says «Davrlar mos emas: bu manba oylik (oxirgi oy okt 2026), tuman narxlari haftalik…». | Same endpoints |
| 4a | Sugar on the exchange (real) | In the sidebar, click **«Muhim tovarlar»** (/tovarlar). In the VMQ-716 list, click **«Shakar»** (row 9; `/tovarlar/01a23a6c-8422-7d34-89dc-236c33a95903`). Scroll to **«Narx dinamikasi» → «Ulgurji va birja»**. | «Shakar (TS-2 toifali): Birja kotirovkasi (joriy narx)», **11 920 000** on 16.11.2026. «4 ta kuzatuv, 19.10.2026–16.11.2026; oxirgi qiymat 11 920 000 birlik ko‘rsatilmagan.» «Kuzatilgan · ochiq manba», source uzex.uz haftalik kotirovkalari (mahsulot darajasi). Coverage reads 5 davr, 4 with an observation. The page also says «Ulgurji va chakana narxlar yonma-yon ko‘rsatiladi, o‘rtachalanmaydi», and the method line says the product level is the median across subjects and the unit is not guessed. The page carries the legal basis: VMQ-716, position 9, the revision of 16.12.2025, sha256 72f984f46784…. | `GET /regulatory/products?registry_id=essential_goods`; `GET /observations/series?dataset_id=uzex_weekly_quotes&product_key=sugar~ee79ebe7&price_type=exchange_quote` |
| 4 | Open a significant price movement | Under the /hududlar sheet, «Keyingi tekshiruv» → «Birja kuzatuvi» states «Birjada shakar: ochiq uzex.uz oynasida (05.11–02.12.2026) bu tovar yo‘q.» (no seller-level sugar trades in the open window). Then click **«Tekshiruvlar»** in the sidebar and open **TK-2026-0003** (`/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e`). | «Namuna: Barqaror narx o‘sishi: 3 marta, jami 25.62 % — S-39b7d036 · Shakar · ingliz auksioni · bitim narxi», labelled **«Namuna maʼlumot: tashkilotchining sintetik birja bitimlari namunasi, haqiqiy bozor maʼlumoti emas»**. «Ustuvorlik: Yuqori» (rule case_priority v1, rule 2: «kamida ikki mustaqil yo‘nalishdagi o‘rta darajali signallar bir davrda ustma-ust tushadi»; «ustuvorlik navbat tartibi, ehtimollik emas»). 5 contributing signals, all «Sintetik baholash»: persistent_price_increase 28.05–01.06.2026 (3 marta, jami 25.62 %), abnormal_market_deviation +21.27 and +22.52 foiz punkti, sudden_price_increase 20.22 % and 22.82 %. | `GET /cases/01a23b3c-031d-778e-904a-95dc3690275e` (created 14:28 by xray-hypotheses) |
| 5 | Inspect the enterprise or market profile | In the sidebar, click **«Korxonalar va Market DNA»**. The page asks «Bir nechta narx turi bor: turlar aralashtirilmaydi». Choose **«Narx turi» → «Minimal narx»**. | The default unit is MAKSAM CHIRCHIK (ammonium nitrate, contract 463665): observed 27.11–02.12.2026, **4 observations, 0 price decisions**. Frequencies show «—» with «kamida 10 ta interval kerak». See risk R3: weak for a demo. | `GET /market-dna/units…`; `GET /market-dna/decision-history…&price_type=range_min` (without `price_type`, 422 `price_type_required`, which the page handles with the picker) |
| 6 | Open the hypothesis evaluation | On TK-2026-0003, open **«Gipotezalar»** (`/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e/gipotezalar`). | Event «Benchmarkdan g‘ayrioddiy chetlanish · Shakar · ingliz auksioni», **+22,82 %**, 26.06.2026, «retrospektiv holat sanasi 27.06.2026». Counts: **5** signal · **3** bozor hodisasi · **14** gipotezalar · **4** analitik testlar · **8** dalillar · **5** yetishmayotgan ma’lumot · **6** keyingi qadam. Filters: Hal qilinmagan 3 · Qo‘llab-quvvatlovchi dalil bor 1 · Mavjud ma’lumotga zid emas 1 · Mavjud ma’lumot zid 1 · Xulosa chiqarib bo‘lmaydi 1 · Baho yo‘q 10. The page says «holatlar raqamli baho bilan ifodalanmaydi» and «Retrospektiv tahlil: real vaqt natijasi emas». | `GET /cases/{id}/hypotheses?event_id=01a23b3c-1c88-7153-ade4-124ed6fb7060`, `…/evidence-graph?run_id=01a23b3c-1ce7-71a7-a444-ecbc830709b7` |
| 7 | Inspect supporting and missing evidence | Same page: «Kuzatilgan va kutilgan narx», then «Gipotezalar matritsasi», then «Dalillar inspektori». | On 26.06.2026: observed **17 848 663 so‘m/t**, expected **14 930 743** (interval 13 868 102 – 16 074 808). «Qoldiq **+22,97 % (z = 5,49)**: omillar izohlamagan qism, kelishuv yoki qonunbuzarlik isboti emas.» «95 % bashorat oralig‘i, hodisa ehtimoli emas · price_explanation/1.1.0 · o‘qitish: bazaviy davr 25.06.2026 gacha, 554 davr». Source `uzex_registry_sample`, 19 daily observations, 13.06–26.06.2026, «Sintetik baholash». Clicking a point opens its file, line and sha256. | `…/market-events/01a23b3c-1c88-…/observed-expected?run_id=…`; `GET /price-explanations/01a23b3c-2990-7e74-a019-e98deae2fd87` |
| 8 | Execute or inspect a reproducible scenario | In the sidebar, click **«Bozor simulyatori»** (/simulyator). The newest calibrated sugar run opens. | «Simulyatsiya natijasi — kuzatuv emas». «Shakar bozori — kalibrlangan raqamli egizak», 365 kun · 20 replikatsiya. **Oxirgi davrdagi narx farqi +5,37 %** (20 replikatsiya oralig‘i 4,941 … 5,696). **Bir birlikka o‘rtacha farq 542 so‘m/birlik** (497,67 … 598,15). **Qat’iy savat farqi (jami) 1 769 065 901 so‘m** (1 646 499 515 … 1 928 058 850). Weekly price path: baseline and scenario with a 2,5–97,5% band. | `GET /simulation/runs`, `POST /simulation/compare`, `GET /simulation/runs/01a23b03-556b-7a52-8ea0-10918d8c91d6/consumer-impact?group_by=total`, runs 01a23b03-556b-… and 01a23b03-556c-… (scenario 01a23b03-5554-7992-8f3f-6d6f5a008a4a, created 08:26Z) |
| 9 | Demonstrate the detector evaluation result | Open **`https://xray.86-106-181-114.sslip.io/simulyator?run=01a23b3d-5096-71bb-b16b-17ec402574db`** (`/simulyator/01a23b3d-5096-71bb-b16b-17ec402574db` redirects there). Then «Tahlil» → tab **«Detektor baholash»**. Do not use the default /simulyator view, and never press «Baholashni boshlash» (R7). | Run «Detektor baholash: shakar — sintetik kelishuv va umumiy zarba (yashirin haqiqat)»: seed 3950355577385226514, 180 kun from 02.11.2026, 91 virtual agents in 11 regions, 3 replications, paired baseline (bir xil tasodifiy sonlar), artifact 6b76d240cf97. The tab says «Sintetik baholash: virtual bozorda detektorlar xatti-harakati. Haqiqiy kartel aniqlash aniqligi emas; ball — tartib, ehtimol emas.» It shows the test split («Sinov»), created 03.12.2026 14:28:<br>• **Chakana: kunlik sinxronlik**: Aniqlik@5 20% (15/75) · Qamrov@20 **100% (15/15)** · Hodisa aniqligi **100% (15/15)** · Hodisa qamrovi 100% (15/15) · Kechikish 0,0 kun (n=15) · Bazaviyda soxta kartalar –<br>• **Birja: haftalik sinxronlik**: 19% (14/75) · 93% (14/15) · 42% (14/33) · 93% (14/15) · 4,0 kun (n=14) · 100% (17/17)<br>• **Oddiy birga harakat (taqqoslash uchun)**: 20% (15/75) · 100% (15/15) · 68% (15/22) · 100% (15/15) · 0,0 kun (n=15) · 100% (3/3)<br>• **Kunlik kuzatuv qoidalari**: 0% (0/75) · 0% (0/15) · 0% (0/5 707) · 0% (0/15) · – · 100% (3 425/3 425)<br>Aniqlik@5 cannot exceed 20 % here, so 15/75 is the maximum (R8, with the presenter sentence). In the baseline every card is a false lead by construction, so the count matters (3 425 vs 17 vs 3), not the 100 %. | `GET /detector-evaluations` → 4 × `succeeded` on scenario 01a23b3c-49ac-7bb7-8a3c-f1ff8d6426ab (ids 01a23b3c-49b9-7ed0…, -7003…, -7c3c…, -70d3…) |
| 10 | Show the next recommended action | On TK-2026-0003 «Gipotezalar»: «Tekshiruv harakatlari» and the «Keyingi qadam» column. | **6** recommended next steps. Each hypothesis row has its own «Keyingi qadam». | `GET /cases/{id}/recommended-actions?run_id=01a23b3c-1ce7-71a7-a444-ecbc830709b7` |
| AI | Claude, with the fallback | In the sidebar, click **«AI tahlilchi»**. Open the stored session «uzex.uz haftalik birja kotirovkasida shakar (TS-2) narxi 2026-10-05 – 2026-11-16 davrda qanday o‘zgardi?» (03.12.2026 13:52; `/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe`). Say aloud that it was computed earlier. | «…shakar (TS-2) narxi deyarli o‘zgarmadi: birinchi kuzatuv (2026-10-19) **11 895 000**, oxirgisi (2026-11-16) **11 920 000**. Bu taxminan **0,2 %** ga oshish. 7 haftadan faqat 4 tasida kuzatuv bor.» It is labelled «Kuzatilgan · ochiq manba» and cites `uzex_weekly_quotes`, 4 observations, 05.10–16.11.2026. Its «Cheklov» says the unit is not published, offer and deal prices are not distinguished, and this is a wholesale quote, not a retail price. The 13:11 refusal session was removed at 14:35 (R6); it is the only session in the list. | `GET /analyst/sessions?limit=50`; `GET /analyst/sessions/01a23b1a-…` |

## 3. What is done and what is not

- **Re-verified after the 14:20:44 web deploy:** the /hududlar steps 3a and 3b are unchanged (this session at 14:31, xray-narx06 at 14:32, 0 API errors). «Keyingi tekshiruv» links: «Birja kuzatuvi» → /uzex?dataset=uzex_monitoring (no observed sugar episode in the open window; synthetic sets are never linked), «Do‘kon DNKsi» → /korxonalar, «Bir oylik narx ssenariysi» → /simulyator/bir-oylik.
- **Moved (14:30):** steps 4, 6, 7 and 10 now use xray-hypotheses' labelled sugar demo case TK-2026-0003, verified on live at 14:30. TK-2026-0001 (Portlandsement, synthetic) stays in the queue as a second example. Step 9 is filled from evaluation B, verified live at 14:33.

- **Done, verified on live:** sign-in as a judge persona; the sugar commodity on /monitoring; the district evidence path
  with −83 recomputed from two source rows, the line, file and hash, and the period mismatch; Chilonzor from one
  selection; the honest «sugar not in the open uzex.uz window» line; sugar's real TS-2 weekly exchange quotes on /tovarlar; the labelled synthetic case with 14 hypotheses,
  evidence, missing data and next steps; the calibrated sugar twin with the baseline against the scenario and consumer
  impact. All §9 checks of /hududlar also pass on live (NARX-NAZORATI.md §9.2).
- **Not done on live:**
  - A strong enterprise profile with decisions (R3).
  - Nothing else on the path. The one-month scenario page `/simulyator/bir-oylik` was not in production at 14:16. Since
    the 14:20:44 deploy it is: «Bir oylik narx ssenariysi», «Agent modeli (simulyator) · Hisoblangan, shartli», «Prognoz
    emas; kuzatuvlar o‘zgarmaydi» (`POST /simulation/price-scenario` 200, verified 14:31). It opens on uzex_monitoring
    ammonium nitrate by default, not sugar. The DemoPath on /hududlar links to it.

## 4. Screenshot states for phase B (1920×1080, judge «Tahlilchi»)

1. `/monitoring`: the Shakar panels.
1a. `/tovarlar/01a23a6c-8422-7d34-89dc-236c33a95903`: «Ulgurji va birja», the TS-2 chart.
2. `/hududlar?region=1726&district=1726290`, with both «Manbadagi satr» blocks opened: the −83 sheet.
3. `/hududlar?region=1726&district=1726294&frame=2026-11-16`: Chilonzor, with the SIAT note visible.
4. `/uzex?dataset=uzex_monitoring`: the 554-row header.
5. `/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e`: case TK-2026-0003 with the «Namuna maʼlumot» label and «Ustuvorlik: Yuqori».
6. `/tekshiruvlar/01a23b3c-031d-778e-904a-95dc3690275e/gipotezalar`: the counts strip, observed against expected with the residual line, and the matrix.
7. `/simulyator`: «Natija», with the three consumer-impact figures and the weekly path.
7a. `/simulyator?run=01a23b3d-5096-71bb-b16b-17ec402574db` → «Detektor baholash»: the four detector rows.
8. `/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe`: the stored sugar TS-2 session.

## 5. Gaps, risks and what a juror may raise

- **G1 (resolved 14:29):** the detector evaluation B is on live (step 9). Open it only by its run link.
- **R1, sugar on the exchange.** Sugar has real exchange data at product level: uzex.uz weekly quotes TS-2, 4 quotes 19.10–16.11.2026, 11 895 000 → 11 920 000, unit not published (step 4a). What is missing are seller-level trades: the open uzex.uz monitoring window (05.11–02.12.2026) has no sugar, so the seller-level case material is the organizer's labelled synthetic sample. Never mix the two, and never call the sample market prices.
- **R2, thin real movers.** The top observed mover on /grafik is «Portlandsement +32,31% 24.11–02.12». It rests on
  **2 observations**, and the unit is «birlik ko‘rsatilmagan» (`cement~9a154c1d`, contract 78970). Do not present it
  as a significant movement without that caveat.
- **R3, DNA default unit.** /korxonalar opens on MAKSAM CHIRCHIK with 4 observations and 0 decisions, and it needs an
  extra price-type click (the 422 is handled). Pick a unit with history from the dna evidence file before capture.
- **R4, server restarts.** One live run at 13:18:30 got a burst of 502s for about 30 s during a server change. Never
  demo during a deploy window; keep the screenshots as the fallback.
- **R7, «Baholashni boshlash» on the showcase.** Never press it during the demo. The showcase scenario has no hidden episode, so every detector would show «Aniqlik@5 0 % (0/75)» by construction, which reads as failure. Open evaluation B by its run link instead (xray-simulation).
- **R6 (resolved 14:35):** xray-analyst soft-deleted the 13:11 refusal session (01a23af5) through the app. Verified live: `GET /analyst/sessions/01a23af5-…` → 404 `session_not_found`, and the persona's list now holds only 01a23b1a, the TS-2 fallback, which still returns its figures.
- **R8 (resolved 14:37, xray-simulation, twin.md §15 cb67368):** 20 % is the ceiling of Aniqlik@5 for evaluation B.
  - Each of the 15 samples (run × observation replicate) holds exactly one hidden episode.
  - A card can match an episode only once (`match()`, `server/src/xray/modules/simulation/evaluation/scoring.py:76-99`, the `taken` set).
  - The denominator is a fixed `K_PRECISION = 5` (`scoring.py:36`).
  - Presenter sentence (Uzbek): «Har bir hisob va kuzatuv replikatsiyasida bitta yashirin epizod bor, uni faqat bitta karta topa oladi, maxraj esa doim 5. Shuning uchun Aniqlik@5 bu yerda 20 % dan oshmaydi; 20 % (15/75) — epizod 15 holatning hammasida birinchi 5 kartaga kirgan degani.»
  - Presenter sentence (English): "Each sample holds one hidden episode and a card can match it only once, so Aniqlik@5 cannot exceed 20 % (1 of 5) here; 20 % (15/75) means the episode was among the top 5 cards in all 15 samples."
  - «Kunlik kuzatuv qoidalari» 0/75 and 0/15 are structural, not a miss. A match needs owner Jaccard ≥ 0.75 (`JACCARD_MIN`, `scoring.py:34`), and a surveillance card covers one series. Against the 4 owners it reaches at most 0.25. The row shows the volume of per-series leads: 5 707 in the scenario against 3 425 in the baseline.
  - «Bazaviyda soxta kartalar» is 100 % whenever there is a card, because the baseline has no episode. Cite the counts: – / 0 (retail), 3 (naive), 17 (weekly), 3 425 (surveillance).
  - The link is any of the scenario's 10 runs. 01a23b3d-5096-… is the baseline of pair 4, seed 3950355577385226514, and twin.md lists all 5 pairs.
- **R5, the hypothesis case (TK-2026-0003) is retrospective and synthetic.** The page says so («Retrospektiv tahlil», «Sintetik
  baholash»). The 14 hypotheses are lines of inquiry, not findings, and the states are not probabilities.

## 6. Re-verification

Before capture (after the round-2 deploy, about 14:40), rerun steps 1–10 on live. Update a row where a value changed,
and record the new snapshot id. The /hududlar figures come from the narx.stat.uz files and do not change. The market
watch, cases and simulator values can change after a deploy or a new run.

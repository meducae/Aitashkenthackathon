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
| 4 | Open a significant price movement | Under the sheet, in **«Keyingi tekshiruv»**, click **«Birja kuzatuvi»** (/uzex?dataset=uzex_monitoring). The sheet itself says «Birjada shakar: ochiq uzex.uz oynasida (05.11–02.12.2026) bu tovar yo‘q.» Then click **«Tekshiruvlar»** in the sidebar and open **TK-2026-0001**. | /uzex: «Kuzatilgan · ochiq manba · uzex.uz narx darajalari (shartnoma bo‘yicha min/maks) · 05.11.2026 – 02.12.2026 · **554 narx qatori**». TK-2026-0001 reads «Namuna: Keskin narx o‘sishi 46.99 % — S-a41f5f19 · Portlandsement · ЦЕМ II/В-К 32,5Н · teskari auksion · bitim narxi», labelled **«Namuna maʼlumot: tashkilotchining sintetik birja bitimlari namunasi, haqiqiy bozor maʼlumoti emas»**. Priority «O‘rta» (rule case_priority v1, «ustuvorlik navbat tartibi, ehtimollik emas»), 5 contributing signals (sudden_price_increase ×4, persistent_price_increase ×1, 04.04–14.07.2025). | `GET /surveillance/uzex/matrix?dataset_id=uzex_monitoring…`; `GET /cases/01a23ad3-c3a2-7bf1-ad9f-83a7461391ba` |
| 5 | Inspect the enterprise or market profile | In the sidebar, click **«Korxonalar va Market DNA»**. The page asks «Bir nechta narx turi bor: turlar aralashtirilmaydi». Choose **«Narx turi» → «Minimal narx»**. | The default unit is MAKSAM CHIRCHIK (ammonium nitrate, contract 463665): observed 27.11–02.12.2026, **4 observations, 0 price decisions**. Frequencies show «—» with «kamida 10 ta interval kerak». See risk R3: weak for a demo. | `GET /market-dna/units…`; `GET /market-dna/decision-history…&price_type=range_min` (without `price_type`, 422 `price_type_required`, which the page handles with the picker) |
| 6 | Open the hypothesis evaluation | On TK-2026-0001, open **«Gipotezalar»** (`/tekshiruvlar/01a23ad3-c3a2-7bf1-ad9f-83a7461391ba/gipotezalar`). | Counts: **5** signal · **3** bozor hodisasi · **14** gipotezalar · **3** analitik testlar · **5** dalillar · **15** yetishmayotgan ma’lumot · **12** keyingi qadam. Status filters: Hal qilinmagan 8 · Qo‘llab-quvvatlovchi dalil bor 1 · Mavjud ma’lumot zid 1 · Xulosa chiqarib bo‘lmaydi 1 · Baho yo‘q 11. The page also says «Retrospektiv tahlil: real vaqt natijasi emas» and «holatlar raqamli baho bilan ifodalanmaydi». | `GET /cases/{id}/hypotheses?event_id=01a23ad3-e870-7b20-a6f3-f5e907cd398c`, `…/evidence-graph?run_id=01a23ad3-e8b7-701e-9186-a610d3d0fc5e`, `…/recommended-actions?run_id=…` |
| 7 | Inspect supporting and missing evidence | Same page: «Kuzatilgan va kutilgan narx», «Gipotezalar matritsasi», «Dalillar inspektori». | Observed **810 726 so‘m/t** on 04.04.2025 (4 observations, 24.03–04.04.2025, source `uzex_registry_sample`, «Sintetik baholash»). «Kutilgan qiymat ko‘rsatilmaydi: Narx izohi modeli bu hodisa uchun yaroqli kutilgan harakat bermadi (dekompozitsiya yo‘q).» Clicking a point opens its file, line and sha256. | `…/market-events/{event}/observed-expected?run_id=…` |
| 8 | Execute or inspect a reproducible scenario | In the sidebar, click **«Bozor simulyatori»** (/simulyator). The newest calibrated sugar run opens. | «Simulyatsiya natijasi — kuzatuv emas». «Shakar bozori — kalibrlangan raqamli egizak», 365 kun · 20 replikatsiya. **Oxirgi davrdagi narx farqi +5,37 %** (20 replikatsiya oralig‘i 4,941 … 5,696). **Bir birlikka o‘rtacha farq 542 so‘m/birlik** (497,67 … 598,15). **Qat’iy savat farqi (jami) 1 769 065 901 so‘m** (1 646 499 515 … 1 928 058 850). Weekly price path: baseline and scenario with a 2,5–97,5% band. | `GET /simulation/runs`, `POST /simulation/compare`, `GET /simulation/runs/01a23b03-556b-7a52-8ea0-10918d8c91d6/consumer-impact?group_by=total`, runs 01a23b03-556b-… and 01a23b03-556c-… (scenario 01a23b03-5554-7992-8f3f-6d6f5a008a4a, created 08:26Z) |
| 9 | Demonstrate the detector evaluation result | **Pending evaluation B** (xray-simulation, started through the supervisor). Open `https://xray.86-106-181-114.sslip.io/simulyator/<B run id>` by link, then «Tahlil» → **«Detektor baholash»**. The default /simulyator view opens the showcase, which has no evaluation. | **Not available on live at 14:21:** `GET /api/v1/detector-evaluations` → `[]`, and the showcase tab reads «Bu ssenariy uchun detektor baholashi hali yo‘q.». Once B runs, the tab shows B's detector rows on a derived scenario with a hidden 4-owner coordination episode (synthetic). Columns: Aniqlik@5 (share of the top-5 cards that match the hidden episode, 5 per replicate), Qamrov@20, Hodisa aniqligi / qamrovi, Kechikish (days from the episode start), Bazaviyda soxta kartalar (cards in the matched baseline without an episode, each a false lead). Say aloud: synthetic, never real cartel-detection accuracy, and scores are ranks. Figures to be filled from the live screen. | `GET /detector-evaluations` |
| 10 | Show the next recommended action | Back on TK-2026-0001 «Gipotezalar»: «Tekshiruv harakatlari» and the «Keyingi qadam» column. | 12 recommended next steps for this case. Each hypothesis row has a «Keyingi qadam». | `GET /cases/{id}/recommended-actions?run_id=…` |
| AI | Claude, with the fallback | In the sidebar, click **«AI tahlilchi»**. Open the stored session «uzex.uz haftalik birja kotirovkasida shakar (TS-2) narxi 2026-10-05 – 2026-11-16 davrda qanday o‘zgardi?» (03.12.2026 13:52; `/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe`). Say aloud that it was computed earlier. | «…shakar (TS-2) narxi deyarli o‘zgarmadi: birinchi kuzatuv (2026-10-19) **11 895 000**, oxirgisi (2026-11-16) **11 920 000**. Bu taxminan **0,2 %** ga oshish. 7 haftadan faqat 4 tasida kuzatuv bor.» It is labelled «Kuzatilgan · ochiq manba» and cites `uzex_weekly_quotes`, 4 observations, 05.10–16.11.2026. Its «Cheklov» says the unit is not published, offer and deal prices are not distinguished, and this is a wholesale quote, not a retail price. **Do not open the 13:11 session**: it is a refusal («Tahlil uchun shart bajarilmagan», written before the weekly quotes reached the snapshot), and its text contains «to‘qilgan». | `GET /analyst/sessions?limit=50`; `GET /analyst/sessions/01a23b1a-…` |

## 3. What is done and what is not

- **Pending (lead, 14:20):** steps 4–7 and 10 move to xray-hypotheses' labelled sugar demo case TK-2026-0003 («Namuna ma’lumot») once it exists on the server; not there at 14:21. Step 9 waits for the detector-evaluation run on scenario 01a23b03-5554-7992-8f3f-6d6f5a008a4a (xray-simulation; started through the supervisor). Both rows will be re-verified and updated here.

- **Done, verified on live:** sign-in as a judge persona; the sugar commodity on /monitoring; the district evidence path
  with −83 recomputed from two source rows, the line, file and hash, and the period mismatch; Chilonzor from one
  selection; the honest «sugar not in the open uzex.uz window» line; sugar's real TS-2 weekly exchange quotes on /tovarlar; the labelled synthetic case with 14 hypotheses,
  evidence, missing data and next steps; the calibrated sugar twin with the baseline against the scenario and consumer
  impact. All §9 checks of /hududlar also pass on live (NARX-NAZORATI.md §9.2).
- **Not done on live:**
  - The detector evaluation (G1).
  - A strong enterprise profile with decisions (R3).
  - The one-month scenario page `/simulyator/bir-oylik`, which is not in production: the link opens /simulyator with
    «Havoladagi hisob ro‘yxatda topilmadi. Eng so‘nggi tayyor hisob ko‘rsatilmoqda.». The DemoPath link on live already
    points to `/simulyator`.

## 4. Screenshot states for phase B (1920×1080, judge «Tahlilchi»)

1. `/monitoring`: the Shakar panels.
1a. `/tovarlar/01a23a6c-8422-7d34-89dc-236c33a95903`: «Ulgurji va birja», the TS-2 chart.
2. `/hududlar?region=1726&district=1726290`, with both «Manbadagi satr» blocks opened: the −83 sheet.
3. `/hududlar?region=1726&district=1726294&frame=2026-11-16`: Chilonzor, with the SIAT note visible.
4. `/uzex?dataset=uzex_monitoring`: the 554-row header.
5. `/tekshiruvlar/01a23ad3-c3a2-7bf1-ad9f-83a7461391ba`: case TK-2026-0001 with the «Namuna maʼlumot» label.
6. `/tekshiruvlar/01a23ad3-c3a2-7bf1-ad9f-83a7461391ba/gipotezalar`: the counts strip and the matrix.
7. `/simulyator`: «Natija», with the three consumer-impact figures and the weekly path.
8. `/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe`: the stored sugar TS-2 session.

## 5. Gaps, risks and what a juror may raise

- **G1, no detector evaluation on live.** The twin owner (xray-simulation) must run one on the deployed scenario before
  capture, or §28 step 9 is dropped. Never show a number that is not there.
- **R1, sugar on the exchange.** Sugar has real exchange data at product level: uzex.uz weekly quotes TS-2, 4 quotes 19.10–16.11.2026, 11 895 000 → 11 920 000, unit not published (step 4a). What is missing are seller-level trades: the open uzex.uz monitoring window (05.11–02.12.2026) has no sugar, so the seller-level case material is the organizer's labelled synthetic sample. Never mix the two, and never call the sample market prices.
- **R2, thin real movers.** The top observed mover on /grafik is «Portlandsement +32,31% 24.11–02.12». It rests on
  **2 observations**, and the unit is «birlik ko‘rsatilmagan» (`cement~9a154c1d`, contract 78970). Do not present it
  as a significant movement without that caveat.
- **R3, DNA default unit.** /korxonalar opens on MAKSAM CHIRCHIK with 4 observations and 0 decisions, and it needs an
  extra price-type click (the 422 is handled). Pick a unit with history from the dna evidence file before capture.
- **R4, server restarts.** One live run at 13:18:30 got a burst of 502s for about 30 s during a server change. Never
  demo during a deploy window; keep the screenshots as the fallback.
- **R7, «Baholashni boshlash» on the showcase.** Never press it during the demo. The showcase scenario has no hidden episode, so every detector would show «Aniqlik@5 0 % (0/75)» by construction, which reads as failure. Open evaluation B by its run link instead (xray-simulation).
- **R6, the 13:11 analyst session** is a refusal whose text contains «to‘qilgan» (the user ordered no «to‘qima» wording where judges look). Owner xray-analyst: hide or remove it before the demo.
- **R5, the hypothesis case is retrospective and synthetic.** The page says so («Retrospektiv tahlil», «Sintetik
  baholash»). The 14 hypotheses are lines of inquiry, not findings, and the states are not probabilities.

## 6. Re-verification

Before capture (after the round-2 deploy, about 14:40), rerun steps 1–10 on live. Update a row where a value changed,
and record the new snapshot id. The /hududlar figures come from the narx.stat.uz files and do not change. The market
watch, cases and simulator values can change after a deploy or a new run.

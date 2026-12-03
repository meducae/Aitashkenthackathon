# International price benchmark: sources, method and checks

Session intl, 2026-12-03. Directive 09 §6.7, README decisions 48, 52 and 53. Code: `server/src/xray/modules/intl/`,
contract `server/src/xray/contracts/intl.py`, tests `server/tests/intl/`.

The benchmark compares one catalogue product in one month between Tashkent city and a foreign city. It is context, not a
finding. A lower foreign price is never a reason to call a domestic price excessive, and no field, label or note carries
a verdict (`VERDICT_TERMS` in the contract refuses such words in every text).

## 1. Sources checked

Fetched on 2026-12-03 with a generic User-Agent, one request at a time. No login, captcha or paywall was involved.

| Country | Source | Terms | Used | Why |
|---|---|---|---|---|
| Kazakhstan | Bureau of National Statistics, series 15, table T-15-03-M "Розничные цены на основные продовольственные товары", monthly xlsx: <https://stat.gov.kz/ru/industries/economy/prices/spreadsheets/?name=19087> | <https://stat.gov.kz/ru/description/>: "Пользователи могут использовать официальную статистическую информацию для любых целей … свободно, бесплатно, бессрочно … в том числе копировать, публиковать, распространять со ссылкой на источник, видоизменять и объединять с другой информацией". robots.txt (HTTP 200) disallows only Bitrix service paths and query patterns, nothing under `/ru/industries/` or `/upload/`. | **Yes** | Official retail averages, 57 food items, the republic and 20 cities, in tenge. Monthly, like SIAT 3780. |
| Kazakhstan | The same bureau's weekly price table (one file read, sha256 `a04314c4…4ee93`) | as above | No | The domestic series is monthly; a weekly foreign series would need a frequency change on one side only. |
| Kyrgyzstan | National Statistical Committee, <https://stat.gov.kg/ru/daily-prices/> and the food security bulletin | Site licence CC BY-NC-SA 4.0 (<https://stat.gov.kg/ru/ATTRIBUTION-NONCOMMERCIAL-SHAREALIKE-4-INTERNATIONAL/>), source citation mandatory. robots.txt returns 404. | **No** | Non-commercial licence: whether this product may use it is the user's decision (raised through the lead). The price file could not be opened, so its goods, units, period and geography are unverified. |
| Russia | Rosstat average consumer prices (<https://rosstat.gov.ru/statistics/price>) | not read | No | Not checked in depth this round. |
| Tajikistan | Agency on Statistics | not read | No | Not checked in depth this round. |
| All | World Bank WDI `PA.NUS.PRVT.PP`, PPP conversion factor for private consumption (LCU per international $), API v2 JSON, 2017–2025 | CC BY 4.0 for this indicator (World Bank data terms). The dataset terms page is dated 2018 and partly placeholder text. | **Yes** (price-level view only) | A published PPP, never derived by us. Years after 2021 may be ICP extrapolations; the document does not mark them per value. |
| Uzbekistan | Tax Code art. 258, <https://lex.uz/ru/docs/4674902> (page sha256 `8f514eab…0aac5f`) | official legal text | **Yes** (rate stated) | VAT 12 %: "солиқ ставкаси 12 фоиз миқдорида белгиланади". Art. 243 (exempt turnover) does not list the compared staples; temporary exemptions in separate acts were not checked. |
| KZ, KG, RU, TJ | VAT in their tax codes | not read | No | Not verified (adilet.zan.kz opens only with JavaScript; no Kyrgyz or Tajik legal portal could be fetched). The VAT step shows "stavka tasdiqlanmagan". |
| Exchange rates | Central Bank of Uzbekistan official daily rates, <https://cbu.uz/uz/arkhiv-kursov-valyut/> | official | Requested | Session data owns the CBU adapter. Factor ids requested: `kzt_uzs`, `kgs_uzs`, `rub_uzs`, `tjs_uzs` (so‘m per 1 unit, daily, dataset `cbu_rates`). |

Where no verified foreign data exists for a product and country, the benchmark runs wholly on the demo dataset (§4).

## 2. Committed files

`data/reference/intl/`, listed in `data/reference/SOURCES.md`:

| File | sha256 | What |
|---|---|---|
| `kz-stat-t15-03-m-2026-08.xlsx` | `cbfd78c6fab5a8e8f0426e29c784cf60c4daf88b412c615bf32b72257ca515a2` | T-15-03-M, August 2026 |
| `kz-stat-t15-03-m-2026-09.xlsx` | `8d101d499a437d2b1cd718427aefc9d173904c9121c2687fa9775976a271eb85` | T-15-03-M, September 2026 |
| `kz-stat-t15-03-m-2026-10.xlsx` | `242c71ece9ed846f436df3505c2af6dc664ee2cf2b36cecec386414afb2313da` | T-15-03-M, October 2026 (published 09.11.2026) |
| `wb-pa-nus-prvt-pp-2026-12-03.json` | `59d46a96bbb155a36fb96c73c463266af4148be095dd6f3233ca5f0c4da95d41` | World Bank API answer, UZB, KAZ, KGZ, RUS, TJK, 2017–2025 |

The adapter (`adapters/kz_stat.py`) reads all three months without a record error: 57 items, 1,194 to 1,195 prices per
month. Missing cells ("...", "-", "х") are never prices. An item whose name ends in its own unit (", литр",
", десяток", ", 350 грамм") uses that unit, and a unit the adapter does not convert (tonnes, cubic metres, tablets) is
reported, never guessed.

## 3. Method (`engine.py`): one comparison, one table of steps

1. **Source price**, foreign: as published, with dataset, month, line and file.
2. **Unit**, foreign: to 1 kg, 1 l or 1 piece from the stated unit only (a dozen eggs ÷ 10). Litres and kilograms are
   never converted into each other.
3. **Currency**: the mean of the CBU's daily official rates inside the observation month. The step states the number of
   rates and the first and last dates. Without that month's rates there is no difference, and the reason says so. A
   rate from another month is never used.
4. **Source price and unit**, domestic: the canonical reader's monthly value (`observations.series`), so‘m per tonne ×
   0.001 to so‘m per kg.
5. **VAT**: removed only when both sources state that their prices include VAT and both rates are verified, so both sides
   are treated alike. Otherwise both sides stay at prices as paid, and the step names the reason (today neither table
   states VAT inclusion, and Kazakhstan's rate is not verified).
6. **Comparison**: domestic − foreign in so‘m per unit, and the percentage, stated in plain words ("…% yuqori/past").
7. **Price level (PPP)**, a separate view: (domestic ÷ PPP_UZ) ÷ (foreign in its own currency ÷ PPP_country), using
   the newest published year at or before the month, with the year stated. It never replaces step 6.
8. **Geography, logistics, quality**: caveats. Tashkent city is paired with Astana (capital) and Almaty (largest city),
   city with city; the Kazakhstan republic average is not compared. No logistics or quality data is stored, so nothing
   is adjusted for them; the match's specification notes are shown.

Rules enforced by the contract (`BenchmarkComparison` validator): one data class on both sides; demo on both sides or
neither; observed data never in the synthetic classes; retail with retail only (wholesale never with retail); the same
month on both sides.

## 4. Matching and the demo dataset

**Matching.** `reference/matches.json` holds 19 curated pairs of a published Kazakh item and a SIAT 3780 series:
- 11 approved: sugar, flour, sunflower oil, butter, onions, carrots, potatoes, cucumbers, tomatoes, apples and lemons;
- 7 need review: eggs, rice, beef, mutton, poultry, cabbage and bread (a different grade, cut or form);
- 1 rejected: packaged 2.2–2.5 % milk against fresh milk.

A pair is matched by the exact published text (whitespace and case only), never by name similarity: a test shows that
«Сахар песок» does not pick up the published «Сахар-песок». Only approved pairs are compared; the others are listed
under `pending_review` with their reason. Analysts decide through `POST /intl/matches/{id}/decisions`
(entities.review, audited, append-only); a decision takes effect at the next snapshot build.

**Demo dataset** (`intl_demo`, decision 53). Where a country has no verified data for a product, the comparison runs on
generated data. The domestic side, the foreign side, the daily exchange rates and the price levels are generated
together, with class `synthetic_evaluation`, `demo=true` and the badge "Namuna ma’lumot". The base levels are invented
round numbers, not read from any source. The output is deterministic: random streams come from the build's demo context
and the months end at its anchor date. A demo comparison never combines observed and generated values, and a country
with verified data never falls back to demo.

## 5. Checks

**Arithmetic, with fixture domestic values and rates** (`test_intl_service.py::test_sugar_astana_october_checked_by_hand`).
The foreign price is the real Astana value of 439 tenge per kg in the October 2026 file. The domestic value of
14 200 000 so‘m per tonne and the KZT rates of 24.00 + 0.01 × day are fixtures:
- mean rate = 24.16;
- 439 × 24.16 = 10 606.24 so‘m/kg;
- 14 200 − 10 606.24 = 3 593.76 so‘m/kg;
- 14 200 ÷ 10 606.24 − 1 = 33.88 %.

The engine returns the same figures.

**Real comparison, October 2026, sugar.** Two of the three inputs are real:

| Input | Value | Source |
|---|---|---|
| Tashkent city | 12 211 so‘m/kg | SIAT 3780, row 073 «Shakar», column 2026-M10 (`data/reference/siat-3780-2026-11-16.csv`) |
| Astana | 439 KZT/kg | stat.gov.kz T-15-03-M, October 2026, «Сахар-песок» |
| Almaty | 423 KZT/kg | stat.gov.kz T-15-03-M, October 2026, «Сахар-песок» |
| KZT rate | not yet in a snapshot | the October 2026 mean of the CBU's daily rates, from session data's `kzt_uzs` series |

The third input, the official KZT rate, waits for session data's `kzt_uzs` series. Once it is in a snapshot, the
comparison is `12 211 − 439 × r`, where r is that October mean. The hand check will be recorded here against
`GET /intl/benchmarks?product_id=sugar&period=2026-10-01&country=KZ`.

**Tests:** `server/tests/intl/` has 49 tests. They cover:
- the adapter on built grids and on the real files;
- units, the arithmetic, the month's rate, and VAT both ways;
- the verdict guard;
- matching and the never-by-similarity rule;
- demo all-or-nothing and determinism;
- the empty state of a snapshot built before this layer;
- seed idempotency, append-only tables, audited decisions and route permissions.

## 6. Limits

- One foreign country has verified data (Kazakhstan); Kyrgyzstan waits for the licence decision, Russia and Tajikistan
  for a source check. Until then they are shown on demo data, badged.
- Both statistics offices publish category averages across many outlets, not shelf prices of one product. Brand,
  packaging, grade and outlet mix may differ; the quality step shows what the match notes record.
- The VAT step is not applied, because neither table states VAT inclusion and Kazakhstan's rate is unverified.
- The PPP view uses a 2025 factor for 2026 months, as stated in the step.

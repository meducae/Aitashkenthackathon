# Public reference data (real, `real_public`)

Copied on 2026-12-02 from the team's research folder `~/Desktop/hackathonuzdec2/data/reference`, where they were
collected from the public sources below. The adapters in `server/src/xray/modules/sources` read these snapshots
offline and can refresh them from the same sources when `XRAY_ALLOW_NETWORK_SOURCES=true`.

| File | sha256 (first 16) | Source | What it is | Limits |
|---|---|---|---|---|
| `siat-3780-2026-11-16.csv` | 41c3d8390c9cae5a | [SIAT dataset 3780](https://siat.stat.uz/data/3780/) ([raw CSV](https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_3780.csv)) | Average monthly market prices in Tashkent city, 41 products, Jan 2013 to Oct 2026 (166 months), updated 2026-11-16 | Category averages: no sellers, no SKU. 1,325 zero cells are missing values, not prices. Context only, never a seller control group. |
| `tuman-kuzatuv.csv` | 4d1191576368e2e4 | [narxtahlil.uz weekly price file](https://www.narxtahlil.uz/) (`/api/weekly-price-excel/?date=…`) | Weekly district-level retail prices for staple goods in Tashkent districts | A few weeks only; district averages, not sellers. **Quarantined** (`ingest.QUARANTINED`): every row cites `narxtahlil.uz/api/weekly-price-excel/`, a path robots.txt closes to bots, and nothing records that a person downloaded it. Stored and verifiable by sha256; never in a snapshot. Replaced by the person-downloaded narx.stat.uz files (`docs/data/NARXSTAT.md`). |
| `usd-iyul-2024.csv` | 3b1ce2ef27f65166 | [Central Bank of Uzbekistan rates](https://cbu.uz/uz/arkhiv-kursov-valyut/) | Official USD/UZS rate for three days in July 2024 | Seed only; the CBU adapter fetches the full history. |

## International benchmark (`intl/`, session intl, fetched 2026-12-03)

Used only in the snapshot's `intl` schema (never in `obs.*`). Sources, terms and checks: `docs/research/international-benchmark.md`.

| File | sha256 (first 16) | Source | What it is | Limits |
|---|---|---|---|---|
| `intl/kz-stat-t15-03-m-2026-08.xlsx`, `-09`, `-10` | cbfd78c6fab5a8e8, 8d101d499a437d2b, 242c71ece9ed846f | [stat.gov.kz T-15-03-M](https://stat.gov.kz/ru/industries/economy/prices/spreadsheets/?name=19087), Bureau of National Statistics of Kazakhstan | Monthly average retail prices of 57 food items, the republic and 20 cities, tenge (`aggregated_observations`) | Category averages, not shelf prices. VAT inclusion not stated. Terms ([stat.gov.kz/ru/description](https://stat.gov.kz/ru/description/)): any purpose, with a reference to the source. |
| `intl/wb-pa-nus-prvt-pp-2026-12-03.json` | 59d46a96bbb155a3 | [World Bank API, PA.NUS.PRVT.PP](https://api.worldbank.org/v2/country/UZB;KAZ;KGZ;RUS;TJK/indicator/PA.NUS.PRVT.PP?format=json&date=2017:2025&per_page=100) | PPP conversion factor, private consumption (LCU per international $), 2017–2025 | CC BY 4.0. Years after 2021 may be ICP extrapolations. Used only for the separate price-level view. |

Checked and not used: Kyrgyzstan's National Statistical Committee (site licence CC BY-NC-SA 4.0, non-commercial: waits for
the user's decision); Rosstat and Tajikistan (not checked in depth). VAT: Uzbekistan 12 % verified (Tax Code art. 258);
Kazakhstan, Kyrgyzstan, Russia and Tajikistan not verified.

## Person-downloaded files (not committed)

| Files | Source | What it is | Where |
|---|---|---|---|
| `narxtahlil-2026-09-30.csv` … `narxtahlil-2026-11-25.csv` (9 weeks) | [narx.stat.uz/data](https://narx.stat.uz/data), "To‘liq narx to‘plami" (Milliy statistika qo‘mitasi) | Weekly average prices of 37 products by region and district (`aggregated_observations`). Downloaded in a browser by the user on 02.12.2026: the site's `/api/` is closed to bots. No licence stated; cite narx.stat.uz | Read in place from the user's Downloads by `xray sources ingest … --source narxstat_weekly`; sha256 list and mapping in `docs/data/NARXSTAT.md`. Tests use two 8-row excerpts (`server/tests/sources/fixtures/`) |

## Derived and example files

| File | sha256 (first 16) | Derived from | What it is |
|---|---|---|---|
| `examples/price-observations-v1.csv` | see git | — | A five-row illustration of the CSV v1 columns (retail shelf and listed prices). Illustrative only: never ingested by `xray sources seed`, never shown as data. |

The organizer's sample registry (`UZEX(saralash)/uzex_spot_data`, 500,000 deals) is **not** in git. It is read in place
through `XRAY_REGISTRY_DIR`, and its own README says every record is fictional (see `docs/data/INVENTORY.md`).

## Removed files

| File | sha256 | Removed | Reason |
|---|---|---|---|
| `uzex-shakar-2024.csv` | `c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba` | 2026-12-03 | Daily minimum and maximum uzex.uz monitoring prices, TS-2 sugar, contracts 17065 and 2374, 2024 (508 rows). Fetched on 2026-12-02 by `hackathonuzdec2/collect_uzex.py` for a 2024 window, older than uzex.uz's open 4-week window ("4 haftadan avvalgi ma’lumotlar pulli obuna asosida", seen on 02.12.2026). |
| `uzex-shakar-2024.v1.csv` | `1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b` | 2026-12-03 | The same 508 rows in price observation CSV v1, derived from the file above. |

- **Decision:** README decision 13, the user's words of 2026-12-02 (~16:18): "ochiq 4 haftalik ma'lumot bilan davom
  eting yana malumotlarni topla imkoni bolsa yoki nimadir qil". uzex.uz data is used only from the open 4-week
  window.
- **History** is not rewritten: both files stay in earlier commits.
- **Re-delivered copies:** both sha256 values stay in `ingest.QUARANTINED`. A copy delivered again is stored for
  verification but admits no record, and its run and dataset notes give the reason
  (`server/tests/sources/test_ingest.py::test_a_redelivered_2024_copy_is_held_back`).
- **Replacements:**
  - uzex.uz monitoring history accumulates from the open window: `docs/data/LIVE_REFRESH.md`, `docs/data/DAILY_COLLECTION.md`.
  - Tests use the synthetic `server/tests/sources/fixtures/uzex-synthetic-monitoring*.csv`.
  - `usd-iyul-2024.csv` (official CBU rates) and the 2024 editions of the regulatory documents stay. They are open
    sources, not exchange history behind a subscription.

## Retail sources evaluated (directive 09 §6.1, decision 40)

Session fiscal (retail and fiscal intelligence) checked these on 2026-12-03.
- Pages read: only the homepage, `/robots.txt`, the terms page, and at most two catalogue pages per site.
- Method: a generic User-Agent, no login, no forms, and no undocumented API. A page that refused was not retried.
- Quotes from Uzbek and Russian are translated.

| Site | Prices and scope | Identifiers on the page | robots.txt (catalogue paths) | Terms | Verdict |
|---|---|---|---|---|---|
| [korzinka.uz](https://korzinka.uz/) | Catalogue in so‘m with a region selector ("Toshkent shahri va Toshkent viloyati"), not a store. Prices are not in the server HTML. | Not readable | `Disallow: /*.php/` only | No terms page found | Public pages; not prohibited. Needs the owner's permission. |
| [makromarket.uz](https://makromarket.uz/) (MCHJ «DARVOZA SAVDO») | Region filter ("Toshkent va viloyat / Butun tarmoq"); the catalogue is a JavaScript shell | Not readable | `Allow: /` | No terms page found | Public pages; not prohibited. Needs the owner's permission. |
| [havasfood.uz](https://havasfood.uz/) | Weekly offers in server HTML, with a validity date ("Narx 02.12.2026 dan amal qiladi"); some offers are for one store; mostly non-food | Pack in the name only | `Disallow: /wp-admin/` only | No terms page found | Public pages; not prohibited. Needs the owner's permission. |
| [lavka.yandex.uz](https://lavka.yandex.uz/) (ИП ООО "Y UB LAVKA") | Category prices in server HTML; asks for a delivery address (address dependence not verified) | Pack in the name only; no barcode, brand field, old price or stock | Catalogue paths not disallowed; `/api/` disallowed | [Terms](https://yandex.uz/legal/termsofuse_lavka): no clause on automated access | Public pages; not prohibited. Needs the owner's permission. |
| [uzum.uz](https://uzum.uz/) (marketplace; sellers set prices, clause 6.2.5) | Prices without login; assortment by city | Old price and discount shown; marketplace SKU (no EAN); pack in the name | `Disallow: /product/`, `/category/`, `/uz/api`, `/uz/search` | [User agreement](https://legal.uzum.uz/user-agreement-uz.html): no scraping clause found in the part read | **Not used.** Robots states the intent to disallow product pages. |
| eda.yandex.uz | Empty homepage (HTTP 200, no body) | — | `/api`, `*/web-api/*` disallowed | Not reached | Unreadable |
| carrefouruzbekistan.uz, baraka.uz, barakamarket.uz, narx.uz, price.uz | DNS failure, HTTP 522, an expired certificate or a reset connection | — | — | — | Unreadable |

No site documents a public API, data feed or open-data offer.

**Decision (decision 40).**
- No collector adapter is written. "Not prohibited" is not permission, and none of these sources gives an owner's
  permission.
- Retail observations come from two places until then:
  - authorized retailer exports, uploaded by an analyst as `observed_authorized` (`retail_export v1`,
    `docs/data/RETAIL.md`);
  - the labelled synthetic demo (`demo_retail`, decision 53), never presented as real.
- A recurring collector for any site above needs two things first: the owner's permission (or a documented feed) and
  the user's confirmation of the source, the frequency and the evidence, through the supervisor.

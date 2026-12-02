# Public reference data (real, `real_public`)

Copied on 2026-12-02 from the team's research folder `~/Desktop/hackathonuzdec2/data/reference`, where they were
collected from the public sources below. The adapters in `server/src/xray/modules/sources` read these snapshots
offline and can refresh them from the same sources when `XRAY_ALLOW_NETWORK_SOURCES=true`.

| File | sha256 (first 16) | Source | What it is | Limits |
|---|---|---|---|---|
| `siat-3780-2026-11-16.csv` | 41c3d8390c9cae5a | [SIAT dataset 3780](https://siat.stat.uz/data/3780/) ([raw CSV](https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_3780.csv)) | Average monthly market prices in Tashkent city, 41 products, Jan 2013 to Oct 2026 (166 months), updated 2026-11-16 | Category averages: no sellers, no SKU. 1,325 zero cells are missing values, not prices. Context only, never a seller control group. |
| `uzex-shakar-2024.csv` | c340f7757b1fbc81 | [uzex.uz monitoring](https://uzex.uz/home/monitoring) (contracts 17065, 2374) | Daily minimum and maximum exchange prices for TS-2 sugar in 50 kg bags, two sellers (Angren Shakar, Xorazm Shakar), 2024 | Two sellers only: too few for a group screen (at least three independent owners are required). Price range, not deal-level data. Fetched on 2026-12-02 by `hackathonuzdec2/collect_uzex.py` for a 2024 window, which is older than uzex.uz's open 4-week window ("4 haftadan avvalgi ma’lumotlar pulli obuna asosida", seen on 02.12.2026). **Quarantined** (README decision 13): stored and verifiable by sha256, counted with the reason in run stats and dataset notes, never in a snapshot (`ingest.QUARANTINED`). |
| `tuman-kuzatuv.csv` | 4d1191576368e2e4 | [narxtahlil.uz weekly price file](https://www.narxtahlil.uz/) (`/api/weekly-price-excel/?date=…`) | Weekly district-level retail prices for staple goods in Tashkent districts | A few weeks only; district averages, not sellers. **Quarantined** (`ingest.QUARANTINED`): every row cites `narxtahlil.uz/api/weekly-price-excel/`, a path robots.txt closes to bots, and nothing records that a person downloaded it. Stored and verifiable by sha256; never in a snapshot. Replaced by the person-downloaded narx.stat.uz files (`docs/data/NARXSTAT.md`). |
| `usd-iyul-2024.csv` | 3b1ce2ef27f65166 | [Central Bank of Uzbekistan rates](https://cbu.uz/uz/arkhiv-kursov-valyut/) | Official USD/UZS rate for three days in July 2024 | Seed only; the CBU adapter fetches the full history. |

## Person-downloaded files (not committed)

| Files | Source | What it is | Where |
|---|---|---|---|
| `narxtahlil-2026-09-30.csv` … `narxtahlil-2026-11-25.csv` (9 weeks) | [narx.stat.uz/data](https://narx.stat.uz/data), "To‘liq narx to‘plami" (Milliy statistika qo‘mitasi) | Weekly average prices of 37 products by region and district (`aggregated_observations`). Downloaded in a browser by the user on 02.12.2026: the site's `/api/` is closed to bots. No licence stated; cite narx.stat.uz | Read in place from the user's Downloads by `xray sources ingest … --source narxstat_weekly`; sha256 list and mapping in `docs/data/NARXSTAT.md`. Tests use two 8-row excerpts (`server/tests/sources/fixtures/`) |

## Derived and example files

| File | sha256 (first 16) | Derived from | What it is |
|---|---|---|---|
| `uzex-shakar-2024.v1.csv` | 1e4d2287e0e45975 | `uzex-shakar-2024.csv` (sha256 `c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba`) | The same 508 uzex.uz rows in price observation CSV v1 (`docs/data/PRICE_OBSERVATION_CSV.md`), so the file can be uploaded as-is with class `observed_public`. **Quarantined** with its source file (same reason, decision 13); surveillance is moving its upload sample to a synthetic fixture. |
| `examples/price-observations-v1.csv` | see git | — | A five-row illustration of the CSV v1 columns (retail shelf and listed prices). Illustrative only: never ingested by `xray sources seed`, never shown as data. |

Mapping used for `uzex-shakar-2024.v1.csv` (one output row per input row, same order, no value changed):

| CSV v1 column | Value |
|---|---|
| `date` | `sana` |
| `entity` | `sotuvchi` (Angren Shakar, Xorazm Shakar: the names uzex.uz publishes) |
| `owner` | empty: independent ownership is not verified |
| `product` | `sugar` (every row has `mahsulot` = Shakar) |
| `spec` | `nav_qadoq` (TS-2 · 50 kg qop) |
| `unit` | `t` (every row has `birlik` = so‘m/t, so the price is per tonne) |
| `price_type` | `narx_turi` Minimum → `range_min`, Maksimum → `range_max` |
| `price` | `narx`, unchanged |
| `quantity` | empty: the monitoring page publishes no quantity |
| `region` | empty: every row has `hudud` = Hudud ajratilmagan |
| `source_row` | the row's line number in `uzex-shakar-2024.csv` (the header is line 1, data starts at 2) |

The conversion asserts the constant columns above, so a different input file fails rather than being mapped silently.

The organizer's sample registry (`UZEX(saralash)/uzex_spot_data`, 500,000 deals) is **not** in git. It is read in place
through `XRAY_REGISTRY_DIR`, and its own README says every record is fictional (see `docs/data/INVENTORY.md`).

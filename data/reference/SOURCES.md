# Public reference data (real, `real_public`)

Copied on 2026-12-02 from the team's research folder `~/Desktop/hackathonuzdec2/data/reference`, where they were
collected from the public sources below. The adapters in `server/src/xray/modules/sources` read these snapshots
offline and can refresh them from the same sources when `XRAY_ALLOW_NETWORK_SOURCES=true`.

| File | sha256 (first 16) | Source | What it is | Limits |
|---|---|---|---|---|
| `siat-3780-2026-11-16.csv` | 41c3d8390c9cae5a | [SIAT dataset 3780](https://siat.stat.uz/data/3780/) ([raw CSV](https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_3780.csv)) | Average monthly market prices in Tashkent city, 41 products, Jan 2013 to Oct 2026 (166 months), updated 2026-11-16 | Category averages: no sellers, no SKU. 1,325 zero cells are missing values, not prices. Context only, never a seller control group. |
| `uzex-shakar-2024.csv` | c340f7757b1fbc81 | [uzex.uz monitoring](https://uzex.uz/home/monitoring) (contracts 17065, 2374) | Daily minimum and maximum exchange prices for TS-2 sugar in 50 kg bags, two sellers (Angren Shakar, Xorazm Shakar), 2024 | Two sellers only: too few for a group screen (at least three independent owners are required). Price range, not deal-level data. |
| `tuman-kuzatuv.csv` | 4d1191576368e2e4 | [narxtahlil.uz weekly price file](https://www.narxtahlil.uz/) (`/api/weekly-price-excel/?date=…`) | Weekly district-level retail prices for staple goods in Tashkent districts | A few weeks only; district averages, not sellers. |
| `usd-iyul-2024.csv` | 3b1ce2ef27f65166 | [Central Bank of Uzbekistan rates](https://cbu.uz/uz/arkhiv-kursov-valyut/) | Official USD/UZS rate for three days in July 2024 | Seed only; the CBU adapter fetches the full history. |

The organizer's sample registry (`UZEX(saralash)/uzex_spot_data`, 500,000 deals) is **not** in git. It is read in place
through `XRAY_REGISTRY_DIR`, and its own README says every record is fictional (see `docs/data/INVENTORY.md`).

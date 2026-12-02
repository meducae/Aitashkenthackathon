# narx.stat.uz weekly prices (`narxstat_weekly`)

The National Statistics Committee's weekly price file, "To‘liq narx to‘plami", from <https://narx.stat.uz/data>:
average prices of 37 products for each of the 14 regions (`daraja` = `viloyat`) and their districts (`daraja` = `tuman`).
Class `aggregated_observations`: these are statistical averages, never sellers.

## How the files arrive

The page builds the CSV from `/api/`, and narx.stat.uz's robots.txt closes `/api/` to bots. So nothing here fetches
it. A person downloads each week's file in a browser, and the file is ingested through the manual path:

```sh
cd server
uv run xray sources ingest ~/Downloads/narxtahlil-2026-11-25.csv --source narxstat_weekly
```

`ingest` reads the file in place and never moves or edits it. It stores a copy content-addressed by sha256, and
re-ingesting the same bytes is a no-op. The source's catalog entry is `integration_state = manual_upload`, and
`xray sources refresh` refuses it with the reason. The site names the download `narxtahlil-<date>.csv`; the name does
not change the source.

No licence is stated on the site (checked 02.12.2026). Cite the source as "narx.stat.uz (Milliy statistika
qo‘mitasi)". The dataset note says the files were "inson tomonidan yuklab olingan" (downloaded by a person).

### Files downloaded on 02.12.2026

The user downloaded these files in a browser. They are not committed: whether 6.7 MB of them belongs in git history is
the user's decision. Their sha256 values match the supervisor's manifest.

| File | Rows | Bytes | sha256 |
|---|---|---|---|
| `narxtahlil-2026-09-30.csv` | 6,886 | 745,753 | `e401ed81acc31bb940176d0cd79e986d096bf9b71ad03a716a0c88f9171af677` |
| `narxtahlil-2026-10-07.csv` | 6,888 | 745,920 | `ca29b955bcc9def5bb1763ec1722f83722e456e95a237112a0be178e924e4c15` |
| `narxtahlil-2026-10-14.csv` | 6,892 | 746,663 | `8a1e6bdbbeb428542f57f0a80e369ee68917db2503106f28c084adce77755cee` |
| `narxtahlil-2026-10-21.csv` | 6,913 | 748,795 | `8803d324ae69904a94eeb8f53f8c64ac3e32f78ddcb8b63e42255b3581c385cd` |
| `narxtahlil-2026-10-28.csv` | 6,900 | 747,691 | `480498af16f42ad0daa4193dc8855aef10bf24a93fa3cf3c15ccb83087080796` |
| `narxtahlil-2026-11-04.csv` | 6,916 | 749,520 | `017b73f47f21371e1d60e1ecc4fd13438842956741034e44353be6cf7577a972` |
| `narxtahlil-2026-11-11.csv` | 6,908 | 749,086 | `6b814ec2fbefc63c87cd2da0bd8400cb90b9956e77f5e0c4ac749e6d57acf5c2` |
| `narxtahlil-2026-11-18.csv` | 6,899 | 746,376 | `943c22bc6791072d52c83efddac4181b9e571dfa9ad04dafa299ddfe0d26ee5d` |
| `narxtahlil-2026-11-25.csv` | 6,892 | 745,757 | `6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1` |

Together that is 62,094 rows: 58,314 district averages and 3,780 region averages, over 220 districts, 14 regions and
37 products. All 62,094 rows were accepted, with no record errors, unknown units or unknown regions. Re-parsing the
stored files reproduced all 62,094 snapshot rows field by field (`sources.verify`), checked in a throwaway database on
02.12.2026.

Tests use two excerpts of these files, `server/tests/sources/fixtures/narxstat-2026-11-{18,25}-excerpt.csv`. Each has
the header and 8 rows with their original bytes; the fixture README maps their lines to the full files.

## Format and mapping (adapter `public.parse_narxstat_csv`)

The files are UTF-8 with BOM, use CRLF line endings, separate fields with `;`, and have no final newline. The header
must be exactly `sana;mahsulot_kodi;mahsulot;birlik;toifa;daraja;saoto;hudud;viloyat_saoto;viloyat;narx_som`.
Otherwise the file is refused with the code `header`.

| Field | From |
|---|---|
| `obs_date` | the Monday of the week of `sana`. `sana` (a Wednesday) is the observation's period in `ref.*` and `notes.published_date` |
| `entity_id` | `narxstat:<saoto>`, the SOATO code verbatim: 7 digits for a district, 4 for a region. Join maps on this code, not on names (`hudud` carries "tumani") |
| `entity_type`, `price_type` | `tuman`: `district_aggregate`, `district_average`. `viloyat`: `region_aggregate`, `average_market`. Both are aggregate types for detectors and the observations API, never sellers |
| `region_id` | `viloyat` resolved by `regions.resolve`; `district` = `hudud` for districts |
| `unit`, `price` | from `birlik`: `kg` → so‘m/t (× 1000), `litr` → so‘m/l, `m³` → so‘m/m³, `10 dona` → so‘m per piece (÷ 10) |
| `raw_value` | `narx_som` exactly as published, e.g. `12916.666666666666`. Nothing is rounded before storage; `price` is DECIMAL(18,4) |
| `product_key` | one per product code (`spec_key = narxstat <mahsulot_kodi>`), so AI-92 and AI-95, or oliy-nav and 1-nav flour, never share a series |
| identity | `(saoto, product code, week)`: a week published again in a newer file replaces the older row, never doubles it |

A product code maps to a catalogue product only while the file still publishes the name the mapping was made for
(`NARXSTAT_PRODUCTS`); a code with no mapping yet stays in `ref.*` as published. A row the adapter cannot vouch for is
rejected with its line and reason (`src.ingestion_errors`), never stored half-understood: `invalid_record` (fewer or
more fields than the header, a date or price that is not an explicit number), `unknown_level`, `non_positive_price`,
`unknown_region`, `unknown_unit` (a unit is never assumed) and `product_name_changed`.

### VMQ-716 list (labelled, never equated)

| narx.stat.uz | Product | 716 position | Status |
|---|---|---|---|
| 114 "1-navli bug'doy unidan non" | `bread` | 2 "Qolipli non" | `needs_review`: bread from first-grade flour is not qolipli non |
| 127 "Yangi sog'ilgan sut" | `milk_fresh` | 10 "Sut (qadoqlangan)" | `needs_review`: fresh milk is not packaged milk |
| 100, 1180, 1220, 135, 1301, 1302, 174, 4001/4002 | rice, beef, poultry, eggs, cottonseed oil, sunflower oil, sugar, flour | 8, 3, 4, 5, 6, 7, 9, 1 | `confirmed` (unchanged) |

The `bread` → position 2 mapping used to be `confirmed`. It is now `needs_review` (`regulatory.documents.MAPPINGS`), so
neither product is projected into `obs.monitored_products` until an analyst decides. A database loaded earlier gets the
correction on its next `xray regulatory load`, but only for rows the curated catalogue wrote itself; an analyst's
decision is never overwritten.

### Weekly series against the 30-day rule

The series is weekly. A 4-week change spans 28 days, which is not the 30-day window of the 716 rule's sharp-swing
requirement; the dataset note says so. Screens compute changes over the stored values. For example, Yashnobod tumani
sugar is 13 000 on 18.11.2026 (line 4522) and 12 916.666… on 25.11.2026 (line 4515), a change of −83.33 so‘m/kg, or
−83 at whole so‘m.

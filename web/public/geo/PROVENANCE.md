# Tashkent city district boundaries: provenance

## `toshkent-tumanlari.osm.geojson`

| Field | Value |
|---|---|
| Source | OpenStreetMap administrative boundary relations (`boundary=administrative`, `admin_level=6`), the 12 districts of Tashkent city |
| Retrieved | 2026-12-02T11:19:52Z, verbatim response of the Nominatim lookup API (`/lookup?osm_ids=R…&format=geojson&polygon_geojson=1&extratags=1&namedetails=1`), not modified |
| sha256 | `f0d063261483887bebb7be1b49b712b091140e2a7fdf76660ca4f07beadee509` |
| Licence | Open Database License 1.0 (ODbL). Attribution on every map view: «© OpenStreetMap contributors» linking to https://www.openstreetmap.org/copyright. If this extract is redistributed it stays under ODbL. |
| Size | 150,972 bytes, 12 features (11 Polygon, 1 MultiPolygon) |

| District (OSM `name`) | Relation | Version | Last edit (UTC) | Wikidata |
|---|---|---|---|---|
| Yashnobod Tumani | 1751444 | 128 | 2026-09-17T19:12:12Z | Q2908405 |
| Mirobod Tumani | 2447634 | 97 | 2026-07-06T17:31:00Z | Q6873830 |
| Chilonzor Tumani | 2441810 | 88 | 2026-05-06T11:11:52Z | Q2637617 |
| Olmazor Tumani | 2441651 | 82 | 2026-09-16T13:17:39Z | Q23830419 |
| Bektemir Tumani | 2447560 | 51 | 2026-05-29T14:49:18Z | Q9652890 |
| Mirzo Ulug‘bek Tumani | 5620904 | 59 | 2026-05-29T11:57:41Z | Q6874961 |
| Sergeli tumani | 2447546 | 38 | 2026-05-06T17:41:43Z | Q7453928 |
| Uchtepa Tumani | 2434059 | 55 | 2026-05-06T11:11:52Z | Q2877277 |
| Yakkasaroy Tumani | 2443769 | 61 | 2026-04-17T20:19:09Z | Q8047128 |
| Yunusobod Tumani | 2448072 | 51 | 2026-09-17T19:12:12Z | Q8061403 |
| Shayhontohur Tumani | 2439529 | 118 | 2026-05-03T13:12:08Z | Q7491682 |
| Yangi hayot Tumani | 12030887 | 16 | 2026-09-16T13:17:39Z | (none; `start_date=2020`) |

Versions and edit times come from the OSM API (`/api/0.6/relations?relations=…`) on the same day.

## Checks

- **Names.** The narxtahlil.uz districts Mirobod, Yashnobod and Chilonzor match OSM `name` without the suffix
  «Tumani». Spelling differs elsewhere («Shayhontohur» in OSM, «Shayxontohur» on Wikidata; «Yangi hayot» against
  the usual «Yangihayot»), so the UI matches districts by an explicit key table, not by string similarity.
- **Geographic fit.** Each Wikidata district coordinate (P625) falls inside the OSM polygon of the same district:
  11 of 11 (Yangihayot has no coordinate on Wikidata).
- **Topology.** No two OSM districts overlap by more than 0.001 km².
- **Area.** OSM Yashnobod is 78 km², larger than older references (about 34 km² in 2018). The OSM boundary is
  current, which suggests territory was added after 2018. Not verified against a legal act.

## Rejected candidate: OCHA COD-AB `uzb_admbnda_adm2_2018b` and geoBoundaries `UZB-ADM2` (built from it)

- Licence: CC BY 3.0 IGO on HDX (`cod-ab-uzb`). geoBoundaries' metadata says CC BY 3.0 IGO and points to an HDX page
  that now returns 404, while geoBoundaries' own HDX listing says ODbL. The two records disagree.
- Names: official Uzbek names in `ADM2_UZ` (Mirobod, Yashnobod, Chilonzor). 11 districts; Yangihayot (2020) is absent.
- **Fit: failed.** The Tashkent city contours are shifted about 2.5 km west and 4 km south. None of the 11 Wikidata
  district coordinates falls in its own district (0 of 11). Chilonzor's coordinate lands in Shayxontohur, and
  Mirobod's lands in Yashnobod. This file is not used.

## District codes (SOATO) → relations

Observations join the map by SOATO code. The OSM relations carry no `ref:soato` tag, so the key table
(`web/src/features/local/districts.ts`, `TASHKENT_DISTRICTS`) pairs each code with a relation once, by hand, and
keeps both names.

- Codes: the narx.stat.uz weekly file `narxtahlil-2026-11-25.csv` (the user's browser download; sha256
  `6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1`; `;`-separated, header line 1). Columns `saoto`
  and `hudud` of the rows with `daraja` = tuman and `viloyat` = Toshkent shahri: lines 125–135 hold the 11 pre-2020
  districts (1726262 Uchtepa … 1726294 Chilonzor), and line 6228 holds Yangihayot (1726292). Re-read on 2026-12-02.
- Cross-check: the 11 pre-2020 codes equal OCHA COD-AB `ADM2_PCODE` without the country prefix and the leading 17
  (UZ26262 … UZ26294 ↔ 1726262 … 1726294), and the district names agree. COD-AB has no Yangihayot.
- Pairing with relations: by district name (stat spelling ↔ OSM `name`, e.g. «Sirg‘ali tumani» ↔ «Sergeli tumani»),
  confirmed by the geographic fit check above for the 11 districts that have a Wikidata coordinate. Yangihayot
  (1726292) is paired by name and by elimination: relation 12030887 «Yangi hayot Tumani» is the twelfth relation
  of the file, the one left after the 11 checked pairs.
- Tested: `web/src/features/local/districts.test.ts` checks that the file's sha256 matches, that its 12 relations are
  exactly the key table's, and that each label point lies inside its own district.

## Not yet present

- No store or branch points: no verified coordinates exist.
- No basemap tiles, glyphs or sprites. The map draws boundaries on a paper background. A PMTiles extract is optional
  (decision 12) and is not built yet.

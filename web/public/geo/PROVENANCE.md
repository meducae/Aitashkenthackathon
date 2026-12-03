# Boundaries of Uzbekistan, its regions and districts: provenance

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

## `uzbekiston-viloyatlari.osm.geojson`

The 14 first-level units of Uzbekistan (12 regions, Toshkent shahri, Qoraqalpog‘iston Respublikasi) for the national
heat view.

| Field | Value |
|---|---|
| Source | OpenStreetMap: the 14 `subarea` members of the country relation 196240 «Oʻzbekiston» (version 495, 2026-11-29T04:13:36Z). Qoraqalpog‘iston is tagged `admin_level=3`; the other 13 are `admin_level=4`. |
| Retrieved | 2026-12-02T16:00:15Z, Nominatim lookup API (`/lookup?osm_ids=R…&format=geojson&polygon_geojson=1&extratags=1&namedetails=1`). Raw response: 1,024,055 bytes, sha256 `8827daf893f5d420ac06ea5ed8a3eb54d66e2a606e605056bc1e218ae6af864b`, 41,043 points. Not committed; this file is derived from it. |
| Derivation | `web/scripts/geo/simplify_regions.py <raw> <keys> <out> 0.004 4`: topology-preserving Douglas–Peucker. Borders are split into arcs at junctions, and each shared arc is simplified once, so neighbours keep identical edges. Tolerance 0.004° (about 340 m east–west, 440 m north–south: under one pixel for the whole country on a 1440 px map). Coordinates rounded to 4 decimals. Deterministic: a rerun gives the same bytes. A ring that rounding would collapse gets its arcs at a finer tolerance on both sides of each shared edge, or the run stops (none needed one here). Tests: `web/scripts/geo/test_simplify_regions.py`. Properties: `soato`, `osm_id` only. |
| sha256 | `4a9669bd914d84d135b25e271af9f4a571e1595f6cc92a631f97c5de34146697` |
| Size | 65,026 bytes (19.4 kB gzip), 14 features (11 Polygon, 3 MultiPolygon), 21 rings, 3,564 points |
| Licence | ODbL 1.0, as above: «© OpenStreetMap contributors» on every map view. The derived file stays under ODbL. |

| SOATO | narx.stat.uz `hudud` (line) | Relation | Version | Last edit (UTC) | ISO 3166-2 | Wikidata |
|---|---|---|---|---|---|---|
| 1703 | Andijon viloyati (2) | 178016 | 60 | 2026-08-03T06:02:15Z | UZ-AN | Q487384 |
| 1706 | Buxoro viloyati (19) | 1670973 | 57 | 2026-09-16T14:18:21Z | UZ-BU | Q487372 |
| 1708 | Jizzax viloyati (33) | 196254 | 106 | 2026-06-28T04:17:59Z | UZ-JI | Q488811 |
| 1710 | Qashqadaryo viloyati (44) | 1670974 | 62 | 2026-03-14T20:00:53Z | UZ-QA | Q487577 |
| 1712 | Navoiy viloyati (60) | 196246 | 66 | 2026-01-11T21:07:43Z | UZ-NW | Q487570 |
| 1714 | Namangan viloyati (71) | 178017 | 83 | 2026-06-18T09:54:39Z | UZ-NG | Q474876 |
| 1718 | Samarqand viloyati (84) | 196249 | 65 | 2026-01-11T21:07:13Z | UZ-SA | Q487532 |
| 1722 | Surxondaryo viloyati (101) | 196248 | 72 | 2026-03-13T17:43:27Z | UZ-SU | Q487537 |
| 1724 | Sirdaryo viloyati (117) | 196253 | 78 | 2026-08-18T21:43:46Z | UZ-SI | Q487547 |
| 1726 | Toshkent shahri (124) | 2216724 | 121 | 2026-09-23T12:30:07Z | UZ-TK | Q269 |
| 1727 | Toshkent viloyati (136) | 196251 | 239 | 2026-08-18T21:43:46Z | UZ-TO | Q487585 |
| 1730 | Farg‘ona viloyati (153) | 178018 | 83 | 2026-11-09T03:33:43Z | UZ-FA | Q487089 |
| 1733 | Xorazm viloyati (173) | 196242 | 60 | 2026-12-01T20:47:10Z | UZ-XO | Q487561 |
| 1735 | Qoraqalpog‘iston Respublikasi (185) | 196241 | 100 | 2026-12-01T20:47:10Z | UZ-QR | Q484245 |

- **Codes.** Column `saoto` of the rows with `daraja` = viloyat in `narxtahlil-2026-11-25.csv` (sha256 `6da1e844…`, as
  above), at the first line of each region (the line in brackets). Re-read on 2026-12-02. Never inferred.
- **Pairing.** By name: the stat spelling against the relation's `name:uz` or `name`, with apostrophes and the words
  viloyati/respublikasi/shahri removed. It must come out one to one, or the pairing stops. Toshkent shahri and
  Toshkent viloyati share the stem, so they are told apart by ISO 3166-2 (UZ-TK city, UZ-TO region). Versions and edit
  times come from the OSM API (`/api/0.6/relations.json?relations=…`) on the same day.
- **Checks** (`web/scripts/geo/check_regions.py`, on the raw and the simplified file, 2026-12-02):
  - Fit: each region's Wikidata coordinate (P625) lies inside its own polygon: 14 of 14. Each region's capital (P36,
    its P625) lies inside the region: 12 of 12. Toshkent shahri has no P36, and Toshkent viloyati's P36 is Q269 (the
    city itself, a separate unit), so neither is checked.
  - Area (sinusoidal equal-area) against Wikidata P2046: within ±4% for 12 units, Namangan −7.3%. Toshkent shahri
    is 634 km² against Wikidata's 334.8 km², which matches the city's growth since 2020 (see the Yashnobod note above).
  - Simplification changes no area by more than 0.6% (Toshkent shahri −0.56%).
  - Overlap: on a 280 × 140 grid over the country, no point lies in two regions, in either file. 11 of 13,136 points
    change region after simplification (0.08%), all on borders.
  - No proper crossing between any two segments of the simplified file (3,543 segments).
  - The city and its districts agree: of 587 sampled district vertices (every tenth), the 26 that a point-in-polygon
    test puts outside the raw city polygon lie exactly on its border (0 m). After simplification 64 fall outside, at
    most 312 m from the border (median 113 m), within the tolerance. The district map uses its own file.
- **Tested:** `web/src/features/local/regions.test.ts` checks the file's sha256, that its 14 features are exactly the
  key table's codes and relations, and that each label point lies inside its own region.

## The other 13 regions' districts: `tumanlar/`

One file per region with the drawn districts of the 206 narx.stat.uz district codes (201 drawn; 5 district-level
cities without an OSM boundary are listed, never drawn), simplified at 0.001° with crossing repair. Source, pairing
evidence for every code, checks and sha256: `tumanlar/PROVENANCE.md`.

## Not yet present

- No store or branch points: no verified coordinates exist.
- No basemap tiles, glyphs or sprites. The map draws boundaries on a paper background. A PMTiles extract is optional
  (decision 12) and is not built yet.

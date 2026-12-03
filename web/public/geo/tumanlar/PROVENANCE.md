# District boundaries of Uzbekistan: provenance

`NNNN.osm.geojson` holds the drawn districts of one region (NNNN: the region's SOATO code, the first four digits of
its districts' codes). Toshkent shahri's districts stay in `../toshkent-tumanlari.osm.geojson` (`../PROVENANCE.md`).
The web key table `web/src/features/local/nationalDistricts.ts` pairs every narx.stat.uz district code with the
relation drawn and records each file's sha256; the browser checks a file against it before drawing.

## Source

| Field | Value |
|---|---|
| Source | OpenStreetMap administrative boundary relations (`boundary=administrative`, `admin_level=6`): the subareas of the 14 region relations (`../PROVENANCE.md`), and 10 relations found by Nominatim search where a region's subareas had no match for a code (below) |
| Retrieved | 2026-12-02T20:41:19Z, Nominatim lookup API (`/lookup?osm_ids=R…&format=geojson&polygon_geojson=1&extratags=1&namedetails=1`), 5 requests of at most 50 ids |
| Raw responses | 925,253 B `275cc74c165a168a47352b67005e42d7fa85da82bd64328da15e9990f52a0731`; 1,355,875 B `68354701602d7c9c12da45f6c0858936b4ec7365c436891d98ab9f75ed804b28`; 1,415,046 B `60134212de71b11b867a4d38a8e0e1ba256030116dd952fe3395ed7c933cb407`; 806,420 B `4afa240ebfd8f619429d370304f67b33948df50039a3f1f85565a0187c260d79`; 13,036 B `e7c2d23b98a19c1c6953450847015037912f24da8640e6133707e8810a8da9e7`. Not committed. |
| Merged | The five responses' features in order (50 + 50 + 50 + 50 + 1) as one FeatureCollection, written by Python `json.dumps(…, ensure_ascii=False)` with no final newline: 4,881,358 bytes, sha256 `69f317fca870864fbd040ec6d74eae6044509033e085592bbdd0fa745aba9960`, 201 features (189 Polygon, 12 MultiPolygon), 178,384 points. Not committed. |
| Licence | Open Database License 1.0 (ODbL). «© OpenStreetMap contributors» on every map view, linking to https://www.openstreetmap.org/copyright. The derived files stay under ODbL. |

## Derivation

1. `python3 -I web/scripts/geo/simplify_regions.py <merged> web/scripts/geo/tumanlar/district-keys.json <national> 0.001 5`:
   all 201 districts at once, so a border shared across two regions is the same line in both files. Tolerance
   0.001° (about 85 m east–west, 110 m north–south: under one pixel for a region drawn 900 px wide). Coordinates
   rounded to 5 decimals (about 1 m): at 4 decimals the rounding alone made one crossing next to the source's own
   (below). Result: 239 rings, 38,506 points; 4 arcs simplified at a finer tolerance because they would have crossed
   another arc; 1 crossing kept from the source.
2. `python3 -I web/scripts/geo/split_districts.py <national> web/scripts/geo/tumanlar/district-keys.json web/public/geo/tumanlar 1726`
3. `python3 -I web/scripts/geo/district_table.py web/scripts/geo/tumanlar/stat-districts.json web/scripts/geo/tumanlar/district-keys.json web/public/geo/tumanlar web/src/features/local/nationalDistricts.ts 1726`

Every step is deterministic: a rerun gives the same bytes (checked on 2026-12-03 for all 13 files and the table).
Tests: `web/scripts/geo/test_simplify_regions.py` (crossing repair, collapse repair), `test_district_files.py`
(split, table, and no crossing in the committed files except the source's own), and
`web/src/features/local/nationalDistricts.test.ts` (sha256 of every file, relations per region equal the table's, every
label point inside its own district, the Tashkent rows equal `districts.ts`).

| File | Region | Districts | Points | Bytes | sha256 |
|---|---|---|---|---|---|
| `1703.osm.geojson` | Andijon viloyati | 16 | 2,380 | 48,950 | `de1c6b6b278512c16de818dfdb0999c678c50ce4bb0c2ebb15492f7422a2a50c` |
| `1706.osm.geojson` | Buxoro viloyati | 13 | 1,727 | 35,796 | `b08eaad83dbdfe4f60c2b2189f79636a3fb9aa0583c58a88af697cb4ab4e6294` |
| `1708.osm.geojson` | Jizzax viloyati | 12 | 2,045 | 41,886 | `41c04d95dd9e7df25744cf749488d160d231e48c6138e5504cfa8447292a7801` |
| `1710.osm.geojson` | Qashqadaryo viloyati | 16 | 4,278 | 86,519 | `6d646c0e82c786c224754f1b92d21cbf02f809f695faacf91201a6a35e4d6d3e` |
| `1712.osm.geojson` | Navoiy viloyati | 11 | 2,064 | 42,185 | `835a40220b361f764d785a730de822977cd863891d80bbf62747bca02ed38f3b` |
| `1714.osm.geojson` | Namangan viloyati | 12 | 2,292 | 46,809 | `166687d2ee4cdf5e874d9550fe94b2cc11b8eba6d2d0e7fe51d29b59cf772a26` |
| `1718.osm.geojson` | Samarqand viloyati | 16 | 4,392 | 88,848 | `653e6f948fa7c146b115f332bb0306ef39906334514bdb135cdcc318092c6f40` |
| `1722.osm.geojson` | Surxondaryo viloyati | 14 | 4,171 | 84,171 | `10d2df80ce7bd96b55f8aa9a3de99bd8af3e5600e4d35262bd33bdfa5bd3f1b3` |
| `1724.osm.geojson` | Sirdaryo viloyati | 10 | 971 | 20,450 | `960043db1b605f439f83a7259e2f51cdab21fdafafa34d007ae6ccc0fd0440dd` |
| `1727.osm.geojson` | Toshkent viloyati | 22 | 6,174 | 124,744 | `e5ab1cdbb3d21bdb52406c8fa19f3802b0471f9f79f17d2fa0c94c2da991757e` |
| `1730.osm.geojson` | Farg‘ona viloyati | 19 | 2,514 | 52,055 | `5581e048983dffcf5debd63e558c211516fc18acb0bfdbe9d382020b4b2fd0a4` |
| `1733.osm.geojson` | Xorazm viloyati | 11 | 1,031 | 21,712 | `00d95c31f41eb2d3272967f7e663473801a772cde0362446dbb5fbca8f24a178` |
| `1735.osm.geojson` | Qoraqalpog‘iston Respublikasi | 17 | 3,957 | 80,265 | `cfcb635ed4477458009ad9caeaf0986ab001d5026a20d045ab5a9580badec106` |

## Codes and pairing

- **Codes.** The narx.stat.uz weekly file `narxtahlil-2026-11-25.csv` (the user's browser download, sha256
  `6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1`), rows with `daraja` = tuman: 206 codes, 175
  «… tumani» and 31 «… shahri» (`web/scripts/geo/tumanlar/stat-districts.json`: code, name, first line, region).
  The snapshot's `narxstat_weekly` rows carry the same 206 codes (`entity_id` = `narxstat:<SOATO>`) with the same
  names, each region's codes under one `region_id` (checked on 2026-12-03 against `snp_20261202T210713_a617ff`).
- **Pairing** (`web/scripts/geo/tumanlar/district-keys.json`, one row per drawn district): 190 by name (the stat
  spelling against the relation's `name` or `name:uz`, one apostrophe form, the words tumani/shahri/rayonı set
  aside; one to one within the region, or the pairing stops); 10 by a Nominatim search for the stat name, where the
  region's subareas had no match (the relation's own name and region are recorded in `how`); 1 by its region's
  subareas: Bo‘zatov, named in Karakalpak («Bozataw rayonı», `name:ru` «Бозатауский район»).
- **Independent support for every pair** (the table below):
  - Wikidata: the district's coordinate (P625) lies inside its own polygon for 152 pairs.
  - COD-AB `uzb_admbnda_adm2_2018b`: its `ADM2_PCODE` is the SOATO code with `UZ` for the leading `17`. On a grid
    inside each OSM polygon, the majority COD-AB code equals the paired code for 160 pairs (forward); for 15 more,
    the paired code's COD-AB polygon lies mostly inside the paired OSM polygon (reverse)
    (`web/scripts/geo/check_codab_identity.py`). COD-AB polygons are never drawn: they are shifted by kilometres in
    places (`../PROVENANCE.md`).
  - Of the 49 pairs without the Wikidata support, 43 have the COD-AB support. The other 6: Guliston shahri,
    Ohangaron shahri, Nukus shahri and Bo‘zatov tumani, whose own Wikidata entities (Q609649, Q769537, Q489898,
    Q12820397; found by name, since their OSM relations link none) have their coordinate inside the paired polygon;
    Tuproqqal’a tumani (its entity Q111937661 has a copy of Bo‘zatov's coordinate; 73% of its OSM polygon lay in
    Xazorasp tumani, the unit it was formed from, in COD-AB 2018); and Yangihayot tumani, by elimination within
    Toshkent shahri (`../PROVENANCE.md`).
  - The units created after 2018 have no COD-AB code (7: Ko‘kdala, G‘ozg‘on shahri, Bandixon, Yangihayot,
    Tuproqqal’a, Bo‘zatov, Taxiatosh). Ko‘kdala lies mostly in COD-AB's Chiroqchi, G‘ozg‘on in Nurota, Bandixon in
    Qiziriq and Taxiatosh in Xo‘jayli: the units they were formed from.
- **Five district-level cities have no OSM boundary** (no relation with their name at any admin level in the region):
  Jizzax shahri, Termiz shahri, Shirin shahri, Urganch shahri and Xiva shahri. They are listed in their region's
  table with their own values and never drawn. Their OSM place points (`place=city|town|village`) lie in no
  polygon (Jizzax: the 0.27% of Jizzax viloyati that no district covers), in Termiz tumani, in Boyovut tumani, in
  Urganch tumani and in Xiva tumani; a city's value is never drawn on the district around it.
- **OSM relations without a code, not drawn:** Davlatobod tumani (14348867) and Yangi Namangan tumani (14354025,
  `start_date=2021-05`) in Namangan viloyati, whose area the 12 drawn units already cover (no uncovered area, no
  overlap); Yangi Toshkent Tumani (17389398, `start_date=2024`), the 30.9% of Toshkent shahri that none of its 12
  coded districts covers.

## Checks (`web/scripts/geo/check_districts.py`, `check_simplified.py`; 2026-12-03)

- **Coverage per region** (grid of 160 rows over each region's bounding box, the region polygon from
  `../uzbekiston-viloyatlari.osm.geojson`'s raw source). Raw: every region fully covered except Jizzax viloyati
  (0.27%: the city of Jizzax) and Toshkent shahri (30.94%: Yangi Toshkent); overlap 0.00% except Samarqand viloyati
  (0.03%: the crossing below); no district spills out of its region. Simplified: 0.00–0.18% uncovered outside those
  two (Jizzax viloyati 0.29%, Toshkent shahri 31.10%), 167 of 281,531 grid points spilling over a region border, all
  on borders; overlap unchanged.
- **Wikidata P625** (176 districts have a Wikidata coordinate; 152 lie inside their own polygon, the same in the raw
  and the simplified file). The 24 inside another district: 8 in Andijon viloyati, all rounded to whole minutes
  (Ulug‘nor and Paxtaobod share one coordinate); 5 in the city of the same name (Kogon, Shahrisabz, Kattaqo‘rg‘on,
  Guliston and Yangiyo‘l tumani) and O‘rtachirchiq's in Nurafshon shahri; 3 far from the unit (Kogon shahri's in
  Konimex, Buvayda's in To‘raqo‘rg‘on and Amudaryo's in Qorovulbozor, both in another region); and Karmana's in
  Navbahor, Qo‘shrabot's in Nurota, Qiziriq's in Jarqo‘rg‘on, Uzun's in Denov, Oqoltin's in Sayxunobod, Zangiota's
  in Yangiyo‘l tumani, Qo‘shtepa's in Farg‘ona tumani. Every one of the 24 has the COD-AB support.
- **Simplification** (`check_simplified.py <merged> <national> 400`): area change median 0.041%, largest +1.131%
  (G‘ozg‘on shahri, a small unit); 93 of 109,665 grid points (0.08%) in another district after simplification, all
  on borders; one grid point in two districts in both files.
- **Crossings.** The OSM data has one: Samarqand tumani (15589850) and Oqdaryo tumani (15594144) cut through each
  other near 39.727° N, 67.006° E. It is kept as drawn, not repaired by hand. The simplified files have no other
  crossing (tested).

## Districts

| SOATO | narx.stat.uz `hudud` (line) | Relation | OSM `name` | Version | Last edit (UTC) | Paired by | Wikidata P625 | COD-AB 2018 |
|---|---|---|---|---|---|---|---|---|
| 1703202 | Oltinko‘l tumani (3) | 15534807 | Oltinkoʻl tumani | 10 | 2026-08-03T06:03:34Z | name | in Asaka tumani | forward |
| 1703203 | Andijon tumani (4) | 15534511 | Andijon tumani | 16 | 2026-04-29T10:20:35Z | name | in Izboskan tumani | forward |
| 1703206 | Baliqchi tumani (5) | 15534236 | Baliqchi tumani | 4 | 2023-03-12T23:31:54Z | name | none | forward |
| 1703209 | Bo‘ston tumani (6) | 15534185 | Boʻston tumani | 5 | 2023-03-22T18:00:33Z | name | own polygon | forward |
| 1703210 | Buloqboshi tumani (7) | 15534706 | Buloqboshi tumani | 3 | 2023-03-12T23:31:54Z | name | in Jalaquduq tumani | forward |
| 1703211 | Jalaquduq tumani (8) | 15534554 | Jalaquduq tumani | 10 | 2025-02-12T21:59:47Z | name | in Andijon tumani | forward |
| 1703214 | Izboskan tumani (9) | 15534555 | Izboskan tumani | 4 | 2024-04-18T21:17:44Z | name | none | forward |
| 1703217 | Ulug‘nor tumani (10) | 15352128 | Ulug’nor tumani | 10 | 2023-09-05T16:18:38Z | name | in Qo‘rg‘ontepa tumani | forward |
| 1703220 | Qo‘rg‘ontepa tumani (11) | 15534235 | Qoʻrgʻontepa tumani | 13 | 2025-03-19T08:35:57Z | name | own polygon | forward |
| 1703224 | Asaka tumani (12) | 15534829 | Asaka tumani | 3 | 2026-04-08T10:42:37Z | name | none | forward |
| 1703227 | Marxamat tumani (13) | 15534828 | Marhamat tumani | 3 | 2023-11-07T18:42:04Z | name | own polygon | forward |
| 1703230 | Shaxrixon tumani (14) | 15534808 | Shahrixon tumani | 5 | 2026-04-08T10:44:49Z | name | in Baliqchi tumani | forward |
| 1703232 | Paxtaobod tumani (15) | 15534556 | Paxtaobod tumani | 6 | 2024-04-18T21:17:44Z | name | in Qo‘rg‘ontepa tumani | forward |
| 1703236 | Xo‘jaobod tumani (16) | 15534707 | Xoʻjaobod tumani | 9 | 2026-04-24T11:36:27Z | name | in Ulug‘nor tumani | forward |
| 1703401 | Andijon shahri (17) | 15534510 | Andijon shahri | 16 | 2026-05-13T14:24:16Z | name | own polygon | reverse |
| 1703408 | Xonobod shahri (18) | 15534184 | Xonobod shahri | 9 | 2026-10-24T18:41:13Z | name | own polygon | reverse |
| 1706204 | Olot tumani (20) | 11178494 | Olot tumani | 10 | 2026-09-16T14:18:21Z | name | own polygon | forward |
| 1706207 | Buxoro tumani (21) | 11180733 | Buxoro tumani | 14 | 2025-04-29T05:38:27Z | name | own polygon | forward |
| 1706212 | Vobkent tumani (22) | 15626687 | Vobkent tumani | 6 | 2026-04-07T08:47:13Z | name | own polygon | forward |
| 1706215 | G‘ijduvon tumani (23) | 15627513 | G'ijduvon tumani | 4 | 2026-04-07T08:43:21Z | name | own polygon | forward |
| 1706219 | Kogon tumani (24) | 11177967 | Kogon tumani | 7 | 2025-04-29T05:38:27Z | name | in Kogon shahri | reverse |
| 1706230 | Qorako‘l tumani (25) | 15639559 | Qorako’l tumani | 6 | 2026-03-02T18:00:56Z | name | own polygon | forward |
| 1706232 | Qorovulbozor tumani (26) | 11159957 | Qorovulbozor tumani | 8 | 2025-01-04T22:56:48Z | name | own polygon | forward |
| 1706240 | Peshku tumani (27) | 15635297 | Peshku tumani | 1 | 2023-03-23T23:33:18Z | name | own polygon | forward |
| 1706242 | Romitan tumani (28) | 15634764 | Romitan tumani | 5 | 2026-02-18T11:24:51Z | name | own polygon | forward |
| 1706246 | Jondor tumani (29) | 15638585 | Jondor tumani | 2 | 2024-05-20T22:37:36Z | name | own polygon | forward |
| 1706258 | Shofirkon tumani (30) | 15630286 | Shofirkon tumani | 4 | 2026-04-07T08:46:01Z | name | own polygon | forward |
| 1706401 | Buxoro shahri (31) | 13070474 | Buxoro shahri | 14 | 2026-03-05T08:05:22Z | name | own polygon | both differ |
| 1706403 | Kogon shahri (32) | 15624670 | Kogon shahri | 4 | 2024-09-04T10:29:06Z | name | in Konimex tumani | forward |
| 1708201 | Arnasoy tumani (6126) | 6990291 | Arnasoy Tumani | 18 | 2024-09-04T09:11:43Z | name | own polygon | forward |
| 1708204 | Baxmal tumani (34) | 7587151 | Baxmal Tumani | 19 | 2025-10-12T21:28:14Z | name | own polygon | forward |
| 1708209 | G‘allaorol tumani (35) | 7592938 | G'allaorol Tumani | 9 | 2025-03-26T16:30:07Z | name | none | forward |
| 1708212 | Sharof Rashidov tumani (6129) | 7593143 | Sharof Rashidov Tumani | 11 | 2025-03-26T16:30:07Z | name | none | forward |
| 1708215 | Do‘stlik tumani (36) | 6990314 | Do'stlik Tumani | 12 | 2024-09-04T09:12:06Z | name | own polygon | forward |
| 1708218 | Zomin tumani (37) | 7587152 | Zomin Tumani | 32 | 2026-06-28T04:17:59Z | name | own polygon | forward |
| 1708220 | Zarbdor tumani (38) | 7591363 | Zarbdor Tumani | 2 | 2017-09-20T12:11:53Z | Nominatim search | none | forward |
| 1708223 | Mirzacho‘l tumani (39) | 7626174 | Mirzacho`l Tumani | 11 | 2023-10-09T13:18:57Z | name | none | forward |
| 1708225 | Zafarobod tumani (6134) | 6990287 | Zafarobod Tumani | 24 | 2025-05-25T02:55:41Z | name | own polygon | forward |
| 1708228 | Paxtakor tumani (40) | 7629494 | Paxtakor Tumani | 4 | 2017-10-05T10:51:47Z | Nominatim search | own polygon | forward |
| 1708235 | Forish tumani (41) | 7629998 | Forish Tumani | 40 | 2025-05-25T02:55:41Z | name | own polygon | forward |
| 1708237 | Yangiobod tumani (42) | 7590755 | Yangiobod Tumani | 3 | 2018-10-08T10:41:43Z | name | none | forward |
| 1708401 | Jizzax shahri (43) | – | – | – | – | no OSM boundary: listed, not drawn | – | – |
| 1710207 | G‘uzor tumani (45) | 15607705 | Gʻuzor tumani | 8 | 2026-12-02T11:43:22Z | name | own polygon | forward |
| 1710212 | Dehqonobod tumani (46) | 15607704 | Dehqonobod tumani | 6 | 2026-03-14T20:00:53Z | name | own polygon | forward |
| 1710220 | Qamashi tumani (47) | 9037690 | Qamashi tumani | 19 | 2026-12-02T11:43:22Z | name | own polygon | forward |
| 1710224 | Qarshi tumani (6015) | 13618732 | Qarshi tumani | 8 | 2023-11-09T14:15:35Z | name | own polygon | forward |
| 1710229 | Koson tumani (48) | 15610731 | Koson tumani | 4 | 2023-11-09T14:50:03Z | name | own polygon | forward |
| 1710232 | Kitob tumani (49) | 8655517 | Kitob tumani | 13 | 2026-04-07T09:03:19Z | name | own polygon | forward |
| 1710233 | Mirishkor tumani (50) | 11857775 | Mirishkor tumani | 11 | 2024-09-04T09:23:35Z | name | own polygon | forward |
| 1710234 | Muborak tumani (51) | 15610732 | Muborak tumani | 7 | 2026-04-07T08:51:06Z | name | own polygon | forward |
| 1710235 | Nishon tumani (52) | 10764730 | Nishon tumani | 12 | 2026-03-12T14:25:49Z | name | own polygon | forward |
| 1710237 | Kasbi tumani (53) | 11856183 | Kasbi tumani | 16 | 2024-09-04T09:17:41Z | name | own polygon | forward |
| 1710240 | Ko‘kdala tumani (54) | 15603118 | Ko'kdala tumani | 3 | 2023-03-17T17:46:42Z | name | own polygon | absent (after 2018) |
| 1710242 | Chiroqchi tumani (55) | 13342290 | Chiroqchi tumani | 9 | 2026-08-27T09:43:10Z | name | own polygon | forward |
| 1710245 | Shahrisabz tumani (56) | 8660162 | Shahrisabz tumani | 17 | 2026-08-27T09:43:10Z | name | in Shahrisabz shahri | forward |
| 1710250 | Yakkabog‘ tumani (57) | 8827580 | Yakkabog' tumani | 9 | 2025-03-26T11:22:04Z | name | own polygon | forward |
| 1710401 | Qarshi shahri (58) | 15606915 | Qarshi shahri | 5 | 2025-01-17T01:11:53Z | name | own polygon | both differ |
| 1710405 | Shahrisabz shahri (59) | 15602076 | Shahrisabz shahri | 6 | 2026-04-07T08:34:30Z | name | none | forward |
| 1712211 | Konimex tumani (61) | 2186085 | Konimex tumani | 14 | 2023-03-22T18:00:02Z | name | own polygon | forward |
| 1712216 | Qiziltepa tumani (62) | 11158844 | Qiziltepa tumani | 10 | 2024-09-04T09:15:26Z | name | own polygon | forward |
| 1712230 | Navbahor tumani (63) | 11157435 | Navbahor tumani | 9 | 2024-09-04T09:14:05Z | name | own polygon | reverse |
| 1712234 | Karmana tumani (64) | 11158845 | Karmana tumani | 11 | 2023-03-24T06:59:17Z | name | in Navbahor tumani | forward |
| 1712238 | Nurota tumani (65) | 11158818 | Nurota tumani | 14 | 2026-04-07T09:06:31Z | name | own polygon | forward |
| 1712244 | Tomdi tumani (66) | 2186086 | Tomdi tumani | 19 | 2023-03-20T16:04:16Z | name | own polygon | forward |
| 1712248 | Uchquduq tumani (67) | 2186087 | Uchquduq tumani | 18 | 2023-11-09T14:07:11Z | name | own polygon | forward |
| 1712251 | Xatirchi tumani (68) | 11158813 | Xatirchi tumani | 11 | 2024-09-04T09:14:41Z | name | own polygon | forward |
| 1712401 | Navoiy shahri (69) | 15613446 | Navoiy shahri | 8 | 2026-09-28T15:15:47Z | name | own polygon | both differ |
| 1712408 | Zarafshon shahri (70) | 15623085 | Zarafshon shahri | 4 | 2025-03-20T22:56:32Z | name | own polygon | both differ |
| 1712412 | G‘ozg‘on shahri (6033) | 15614705 | G'ozg'on shahri | 2 | 2024-09-04T10:28:02Z | name | own polygon | absent (after 2018) |
| 1714204 | Mingbuloq tumani (72) | 15544194 | Mingbuloq tumani | 8 | 2026-05-18T15:45:07Z | name | own polygon | forward |
| 1714207 | Kosonsoy tumani (73) | 15551388 | Kosonsoy tumani | 5 | 2026-04-27T10:51:02Z | name | own polygon | forward |
| 1714212 | Namangan tumani (74) | 15550188 | Namangan tumani | 4 | 2026-04-25T14:40:39Z | name | own polygon | forward |
| 1714216 | Norin tumani (75) | 15544193 | Norin tumani | 3 | 2023-03-12T23:59:15Z | name | own polygon | forward |
| 1714219 | Pop tumani (76) | 15551713 | Pop tumani | 5 | 2026-06-18T09:54:39Z | name | own polygon | forward |
| 1714224 | To‘raqo‘rg‘on tumani (77) | 15551387 | Toʻraqoʻrgʻon tumani | 4 | 2026-04-25T14:40:39Z | name | own polygon | forward |
| 1714229 | Uychi tumani (78) | 15550187 | Uychi tumani | 4 | 2026-04-23T13:42:02Z | name | own polygon | forward |
| 1714234 | Uchqo‘rg‘on tumani (79) | 15544192 | Uchqoʻrgʻon tumani | 4 | 2023-03-12T23:59:15Z | name | own polygon | forward |
| 1714236 | Chortoq tumani (80) | 15550826 | Chortoq tumani | 3 | 2026-04-27T11:54:12Z | name | own polygon | forward |
| 1714237 | Chust tumani (81) | 15551712 | Chust tumani | 2 | 2023-03-12T23:59:15Z | name | own polygon | forward |
| 1714242 | Yangiqo‘rg‘on tumani (82) | 15550827 | Yangiqoʻrgʻon tumani | 8 | 2026-04-27T12:31:18Z | name | own polygon | forward |
| 1714401 | Namangan shahri (83) | 15550186 | Namangan shahri | 14 | 2026-04-27T12:31:18Z | name | own polygon | reverse |
| 1718203 | Oqdaryo tumani (85) | 15594144 | Oqdaryo tumani | 11 | 2026-01-19T20:22:12Z | name | own polygon | forward |
| 1718206 | Bulung‘ur tumani (86) | 15593551 | Bulungʻur tumani | 6 | 2025-01-17T11:02:52Z | name | own polygon | forward |
| 1718209 | Jomboy tumani (87) | 15593552 | Jomboy tumani | 8 | 2026-01-19T20:22:12Z | name | own polygon | forward |
| 1718212 | Ishtixon tumani (88) | 15597882 | Ishtixon tumani | 4 | 2024-04-07T18:45:35Z | name | own polygon | forward |
| 1718215 | Kattaqo‘rg‘on tumani (89) | 15600409 | Kattaqo'rg'on tumani | 5 | 2023-11-09T21:46:58Z | name | in Kattaqo‘rg‘on shahri | forward |
| 1718216 | Qo‘shrabot tumani (90) | 15598196 | Qoʻshrabot tumani | 2 | 2023-03-17T17:46:42Z | name | in Nurota tumani | forward |
| 1718218 | Narpay tumani (91) | 15601409 | Narpay tumani | 4 | 2023-11-09T21:46:58Z | name | own polygon | forward |
| 1718224 | Payariq tumani (92) | 15596342 | Payariq tumani | 5 | 2024-04-07T18:46:43Z | name | own polygon | forward |
| 1718227 | Pastdarg‘om tumani (93) | 15590527 | Past Dargʻom tumani | 11 | 2024-12-04T15:22:48Z | name | own polygon | forward |
| 1718230 | Paxtachi tumani (94) | 12474376 | Paxtachi tumani | 9 | 2023-11-09T22:02:07Z | name | own polygon | forward |
| 1718233 | Samarqand tumani (95) | 15589850 | Samarqand tumani | 8 | 2026-01-19T20:22:12Z | name | own polygon | forward |
| 1718235 | Nurobod tumani (96) | 15601869 | Nurobod tumani | 11 | 2024-12-04T15:22:48Z | name | own polygon | forward |
| 1718236 | Urgut tumani (97) | 15590676 | Urgut tumani | 4 | 2023-11-09T15:12:06Z | name | own polygon | forward |
| 1718238 | Tayloq tumani (98) | 15590675 | Toyloq tumani | 4 | 2024-05-18T23:27:53Z | name | own polygon | forward |
| 1718401 | Samarqand shahri (99) | 15589846 | Samarqand shahri | 9 | 2025-10-19T11:41:29Z | name | own polygon | reverse |
| 1718406 | Kattaqo‘rg‘on shahri (100) | 15596345 | Kattaqo'rg'on shahri | 8 | 2025-10-19T11:41:29Z | name | own polygon | both differ |
| 1722201 | Oltinsoy tumani (102) | 11149913 | Oltinsoy Tumani | 12 | 2026-03-06T08:21:19Z | name | own polygon | forward |
| 1722202 | Angor tumani (103) | 11184154 | Angor Tumani | 9 | 2025-03-26T15:01:29Z | name | own polygon | forward |
| 1722203 | Bandixon tumani (104) | 11183885 | Bandixon Tumani | 6 | 2025-03-26T15:01:29Z | Nominatim search | own polygon | absent (after 2018) |
| 1722204 | Boysun tumani (105) | 11114153 | Boysun Tumani | 27 | 2026-03-17T05:14:02Z | name | own polygon | forward |
| 1722207 | Muzrabot tumani (106) | 11184259 | Muzrabot Tumani | 9 | 2026-04-22T15:42:59Z | name | own polygon | forward |
| 1722210 | Denov tumani (107) | 11180683 | Denov Tumani | 9 | 2026-04-07T08:57:58Z | name | own polygon | forward |
| 1722212 | Jarqo‘rg‘on tumani (108) | 11184121 | Jarqoʻrgʻon Tumani | 15 | 2026-03-09T10:48:50Z | name | own polygon | forward |
| 1722214 | Qumqo‘rg‘on tumani (109) | 11123658 | Qumqoʻrgʻon tumani | 37 | 2026-03-12T05:12:19Z | name | own polygon | forward |
| 1722215 | Qiziriq tumani (110) | 11184007 | Qiziriq Tumani | 5 | 2025-03-26T15:01:29Z | name | in Jarqo‘rg‘on tumani | forward |
| 1722217 | Sariosiyo tumani (111) | 11114152 | Sariosiyo Tumani | 17 | 2021-08-10T08:46:28Z | name | own polygon | forward |
| 1722220 | Termiz tumani (112) | 11137520 | Termiz Tumani | 12 | 2026-04-22T15:42:59Z | name | own polygon | forward |
| 1722221 | Uzun tumani (113) | 11180857 | Uzun tumani | 16 | 2026-02-23T07:39:32Z | name | in Denov tumani | forward |
| 1722223 | Sherobod tumani (114) | 11184260 | Sherobod Tumani | 17 | 2026-03-13T17:43:27Z | name | own polygon | forward |
| 1722226 | Sho‘rchi tumani (115) | 11180731 | Shoʻrchi Tumani | 12 | 2026-03-06T08:21:19Z | name | own polygon | forward |
| 1722401 | Termiz shahri (116) | – | – | – | – | no OSM boundary: listed, not drawn | – | – |
| 1724206 | Oqoltin tumani (6208) | 11087238 | Oqoltin Tumani | 8 | 2026-07-12T16:43:05Z | name | in Sayxunobod tumani | forward |
| 1724212 | Boyovut tumani (118) | 11086477 | Boyovut Tumani | 11 | 2026-10-14T19:43:09Z | name | none | forward |
| 1724216 | Sayxunobod tumani (6210) | 11087853 | Sayxunobod Tumani | 7 | 2026-10-12T02:59:45Z | name | none | forward |
| 1724220 | Guliston tumani (119) | 11087519 | Guliston Tumani | 9 | 2026-10-12T02:59:45Z | name | in Guliston shahri | forward |
| 1724226 | Sardoba tumani (120) | 11087239 | Sardoba Tumani | 2 | 2021-08-10T08:31:47Z | Nominatim search | own polygon | forward |
| 1724228 | Mirzaobod tumani (6213) | 11087046 | Mirzaobod Tumani | 11 | 2026-07-12T16:43:05Z | name | own polygon | forward |
| 1724231 | Sirdaryo tumani (121) | 11087876 | Sirdaryo Tumani | 15 | 2026-06-26T14:54:09Z | Nominatim search | none | forward |
| 1724235 | Xovos tumani (6613) | 11086994 | Xovos Tumani | 7 | 2026-10-14T19:43:09Z | name | none | forward |
| 1724401 | Guliston shahri (122) | 8310445 | Guliston shahri | 9 | 2026-06-28T15:54:02Z | name | none | both differ |
| 1724410 | Shirin shahri (6216) | – | – | – | – | no OSM boundary: listed, not drawn | – | – |
| 1724413 | Yangiyer shahri (123) | 11086479 | Yangiyer shahri | 7 | 2026-10-14T19:43:09Z | Nominatim search | none | reverse |
| 1726262 | Uchtepa tumani (125) | 2434059 | Uchtepa Tumani | 55 | 2026-05-06T11:11:52Z | name | own polygon | both differ |
| 1726264 | Bektemir tumani (126) | 2447560 | Bektemir Tumani | 51 | 2026-05-29T14:49:18Z | name | own polygon | forward |
| 1726266 | Yunusobod tumani (127) | 2448072 | Yunusobod Tumani | 51 | 2026-09-17T19:12:12Z | name | own polygon | both differ |
| 1726269 | Mirzo Ulug‘bek tumani (128) | 5620904 | Mirzo Ulug‘bek Tumani | 59 | 2026-05-29T11:57:41Z | name | own polygon | both differ |
| 1726273 | Mirobod tumani (129) | 2447634 | Mirobod Tumani | 97 | 2026-07-06T17:31:00Z | name | own polygon | both differ |
| 1726277 | Shayxontoxur tumani (130) | 2439529 | Shayhontohur Tumani | 118 | 2026-05-03T13:12:08Z | name | own polygon | both differ |
| 1726280 | Olmazor tumani (131) | 2441651 | Olmazor Tumani | 82 | 2026-09-16T13:17:39Z | name | own polygon | both differ |
| 1726283 | Sirg‘ali tumani (132) | 2447546 | Sergeli tumani | 38 | 2026-05-06T17:41:43Z | name | own polygon | both differ |
| 1726287 | Yakkasaroy tumani (133) | 2443769 | Yakkasaroy Tumani | 61 | 2026-04-17T20:19:09Z | name | own polygon | both differ |
| 1726290 | Yashnobod tumani (134) | 1751444 | Yashnobod Tumani | 128 | 2026-09-17T19:12:12Z | name | own polygon | both differ |
| 1726292 | Yangihayot tumani (6228) | 12030887 | Yangi hayot Tumani | 16 | 2026-09-16T13:17:39Z | name | none | absent (after 2018) |
| 1726294 | Chilonzor tumani (135) | 2441810 | Chilonzor Tumani | 88 | 2026-05-06T11:11:52Z | name | own polygon | forward |
| 1727206 | Oqqo‘rg‘on tumani (137) | 5750388 | Oqqoʻrgʻon Tumani | 9 | 2021-08-10T08:41:55Z | name | own polygon | forward |
| 1727212 | Ohangaron tumani (6231) | 5745852 | Ohangaron Tumani | 18 | 2026-04-20T13:55:58Z | name | own polygon | forward |
| 1727220 | Bekobod tumani (6232) | 5750396 | Bekobod Tumani | 22 | 2026-08-18T21:47:49Z | name | own polygon | forward |
| 1727224 | Bo‘stonliq tumani (138) | 2120216 | Bo'stonliq Tumani | 68 | 2026-10-29T09:03:22Z | name | own polygon | forward |
| 1727228 | Bo‘ka tumani (139) | 5750395 | Bo'ka Tumani | 8 | 2023-11-09T18:12:13Z | name | own polygon | forward |
| 1727233 | Quyichirchiq tumani (140) | 5748465 | Quyichirchiq Tumani | 10 | 2023-02-27T18:10:03Z | name | own polygon | forward |
| 1727237 | Zangiota tumani (6236) | 4060435 | Zangiota Tumani | 58 | 2026-04-25T19:44:27Z | name | in Yangiyo‘l tumani | forward |
| 1727239 | Yuqorichirchiq tumani (141) | 5745839 | Yuqorichirchiq Tumani | 27 | 2025-11-16T00:32:20Z | name | own polygon | forward |
| 1727248 | Qibray tumani (6238) | 5745803 | Qibray Tumani | 26 | 2025-11-16T21:51:58Z | name | own polygon | forward |
| 1727249 | Parkent tumani (142) | 5745823 | Parkent Tumani | 8 | 2026-11-16T17:35:58Z | Nominatim search | own polygon | forward |
| 1727250 | Pskent tumani (143) | 5750391 | Piskent Tumani | 12 | 2025-12-20T21:58:49Z | name | own polygon | forward |
| 1727253 | O‘rtachirchiq tumani (6065) | 5748378 | O'rtachirchiq Tumani | 18 | 2025-12-09T17:12:12Z | name | in Nurafshon shahri | forward |
| 1727256 | Chinoz tumani (144) | 5748414 | Chinoz Tumani | 15 | 2025-10-06T14:23:27Z | name | own polygon | forward |
| 1727259 | Yangiyo‘l tumani (6243) | 5748407 | Yangiyo'l Tumani | 32 | 2026-07-10T05:02:48Z | name | in Yangiyo‘l shahri | forward |
| 1727265 | Toshkent tumani (145) | 11071441 | Toshkent Tumani | 26 | 2024-10-06T15:12:24Z | name | none | forward |
| 1727401 | Nurafshon shahri (146) | 18507227 | Nurafshon shahri | 4 | 2026-06-01T12:53:13Z | Nominatim search | none | reverse |
| 1727404 | Olmaliq shahri (147) | 7726941 | Olmaliq shahri | 15 | 2026-08-03T05:55:38Z | name | none | reverse |
| 1727407 | Angren shahri (148) | 7774377 | Angren shahri | 17 | 2026-04-20T13:55:58Z | name | own polygon | reverse |
| 1727413 | Bekobod shahri (149) | 7726940 | Bekobod shahri | 7 | 2026-08-18T21:43:46Z | name | none | reverse |
| 1727415 | Ohangaron shahri (150) | 18507147 | Ohangaron shahri | 4 | 2026-07-02T05:53:34Z | Nominatim search | none | both differ |
| 1727419 | Chirchiq shahri (151) | 7723809 | Chirchiq shahri | 15 | 2026-04-07T04:11:07Z | name | own polygon | both differ |
| 1727424 | Yangiyo‘l shahri (152) | 7163853 | Yangiyo'l shahri | 23 | 2026-07-10T05:02:48Z | name | own polygon | both differ |
| 1730203 | Oltiariq tumani (154) | 15541459 | Oltiariq tumani | 2 | 2023-03-12T23:25:58Z | name | own polygon | forward |
| 1730206 | Qo‘shtepa tumani (155) | 15541456 | Qoʻshtepa tumani | 8 | 2026-05-07T04:49:25Z | name | in Farg‘ona tumani | forward |
| 1730209 | Bog‘dod tumani (156) | 15541457 | Bagʻdod tumani | 2 | 2023-03-12T23:25:58Z | name | own polygon | forward |
| 1730212 | Buvayda tumani (157) | 15537688 | Buvayda tumani | 5 | 2026-03-05T07:57:50Z | name | in To‘raqo‘rg‘on tumani | forward |
| 1730215 | Beshariq tumani (158) | 15537297 | Beshariq tumani | 5 | 2025-06-20T12:53:43Z | name | own polygon | forward |
| 1730218 | Quva tumani (159) | 15540054 | Quva tumani | 4 | 2024-03-18T07:22:22Z | name | own polygon | forward |
| 1730221 | Uchko‘prik tumani (160) | 15537687 | Uchkoʻprik tumani | 4 | 2023-03-18T15:10:43Z | name | own polygon | forward |
| 1730224 | Rishton tumani (161) | 15541458 | Rishton tumani | 5 | 2025-12-22T00:29:23Z | name | own polygon | forward |
| 1730226 | So‘x tumani (162) | 3772474 | Soʻx tumani | 30 | 2026-11-09T03:33:43Z | name | own polygon | forward |
| 1730227 | Toshloq tumani (163) | 15540056 | Toshloq tumani | 6 | 2026-04-30T12:03:30Z | name | own polygon | forward |
| 1730230 | O‘zbekiston tumani (164) | 15537512 | Oʻzbekiston tumani | 4 | 2023-03-18T15:10:43Z | name | own polygon | forward |
| 1730233 | Farg‘ona tumani (165) | 15537981 | Fargʻona tumani | 15 | 2026-11-09T03:33:43Z | name | own polygon | forward |
| 1730236 | Dang‘ara tumani (166) | 15537513 | Dangʻara tumani | 4 | 2023-03-12T23:25:58Z | name | own polygon | forward |
| 1730238 | Furqat tumani (167) | 15537511 | Furqat tumani | 4 | 2025-06-20T12:53:43Z | name | own polygon | forward |
| 1730242 | Yozyovon tumani (168) | 15540057 | Yozyovon tumani | 3 | 2023-03-12T23:25:58Z | name | own polygon | forward |
| 1730401 | Farg‘ona shahri (169) | 15537982 | Fargʻona shahri | 16 | 2026-08-03T05:48:29Z | name | own polygon | reverse |
| 1730405 | Qo‘qon shahri (170) | 15537298 | Qoʻqon shahri | 7 | 2026-08-03T05:53:08Z | name | own polygon | forward |
| 1730408 | Quvasoy shahri (171) | 15537983 | Quvasoy shahri | 9 | 2026-04-24T06:36:28Z | name | own polygon | reverse |
| 1730412 | Marg‘ilon shahri (172) | 15540055 | Marg'ilon shahri | 10 | 2026-05-15T11:00:38Z | name | none | reverse |
| 1733204 | Bog‘ot tumani (174) | 2097711 | Bog‘ot Tumani | 7 | 2025-11-28T10:33:45Z | name | own polygon | forward |
| 1733208 | Gurlan tumani (175) | 2097623 | Gurlan Tumani | 17 | 2026-12-01T20:47:10Z | name | own polygon | forward |
| 1733212 | Qo‘shko‘pir tumani (176) | 2097689 | Qoshkopir Tumani | 6 | 2023-11-09T19:05:58Z | name | own polygon | forward |
| 1733217 | Urganch tumani (6075) | 2097690 | Urganch Tumani | 9 | 2026-07-15T14:10:02Z | name | own polygon | forward |
| 1733220 | Xazorasp tumani (177) | 2097814 | Hazorasp Tumani | 15 | 2026-03-05T01:57:42Z | name | own polygon | forward |
| 1733221 | Tuproqqal’a tumani (178) | 11992833 | Tuproqqalʼa Tumani | 5 | 2025-05-12T23:54:22Z | name | none | absent (after 2018) |
| 1733223 | Xonqa tumani (179) | 2097712 | Xonqa Tumani | 8 | 2026-07-15T14:10:02Z | name | own polygon | forward |
| 1733226 | Xiva tumani (6079) | 2097691 | Xiva Tumani | 11 | 2023-11-13T11:35:16Z | name | own polygon | forward |
| 1733230 | Shovot tumani (180) | 2097624 | Showot Tumani | 20 | 2026-02-28T20:11:56Z | name | own polygon | forward |
| 1733233 | Yangiariq tumani (181) | 2097692 | Yangiariq Tumani | 9 | 2023-11-09T19:46:25Z | name | own polygon | forward |
| 1733236 | Yangibozor tumani (182) | 2097625 | Yangibozor Tumani | 11 | 2026-11-26T14:35:35Z | name | own polygon | forward |
| 1733401 | Urganch shahri (183) | – | – | – | – | no OSM boundary: listed, not drawn | – | – |
| 1733406 | Xiva shahri (184) | – | – | – | – | no OSM boundary: listed, not drawn | – | – |
| 1735204 | Amudaryo tumani (186) | 2095807 | Ámiwdárya rayonı | 34 | 2026-12-01T20:47:10Z | name | in Qorovulbozor tumani | forward |
| 1735207 | Beruniy tumani (187) | 2095997 | Beruniy rayonı | 19 | 2026-11-26T14:35:35Z | name | own polygon | reverse |
| 1735209 | Bo‘zatov tumani (188) | 10041797 | Bozataw rayonı | 12 | 2023-11-09T21:02:54Z | subarea of the region | none | absent (after 2018) |
| 1735211 | Qorao‘zak tumani (189) | 2095797 | Qaraózek rayonı | 25 | 2024-12-26T07:50:00Z | name | own polygon | forward |
| 1735212 | Kegeyli tumani (190) | 2095788 | Kegeyli rayonı | 18 | 2023-11-09T21:16:53Z | name | own polygon | forward |
| 1735215 | Qo‘ng‘irot tumani (191) | 2094349 | Qońırat rayonı | 32 | 2026-09-16T14:18:21Z | name | own polygon | forward |
| 1735218 | Qanliko‘l tumani (192) | 2094502 | Qanlıkól rayonı | 11 | 2025-12-01T21:11:01Z | name | own polygon | forward |
| 1735222 | Mo‘ynoq tumani (193) | 2094483 | Moynaq rayonı | 25 | 2023-11-09T21:20:08Z | name | own polygon | forward |
| 1735225 | Nukus tumani (194) | 2094540 | Nókis rayonı | 41 | 2023-11-09T20:11:11Z | name | own polygon | forward |
| 1735228 | Taxiatosh tumani (195) | 7505068 | Taqıyatas rayonı | 12 | 2026-09-15T16:17:11Z | name | own polygon | absent (after 2018) |
| 1735230 | Taxtako‘pir tumani (196) | 2095849 | Taxtakópir rayonı | 20 | 2025-03-26T03:18:20Z | name | own polygon | forward |
| 1735233 | To‘rtko‘l tumani (197) | 2095998 | Tórtkúl rayonı | 19 | 2025-05-12T23:54:22Z | name | own polygon | forward |
| 1735236 | Xo‘jayli tumani (198) | 2094524 | Xojeli rayonı | 31 | 2023-11-09T20:47:12Z | name | own polygon | forward |
| 1735240 | Chimboy tumani (199) | 2095789 | Shımbay rayonı | 14 | 2023-11-09T21:10:17Z | name | own polygon | forward |
| 1735243 | Shumanay tumani (200) | 2094497 | Shomanay rayonı | 11 | 2023-11-09T20:33:21Z | name | own polygon | forward |
| 1735250 | Ellikkala tumani (201) | 2095999 | Ellikqala rayonı | 11 | 2025-12-02T19:02:32Z | name | own polygon | forward |
| 1735401 | Nukus shahri (202) | 7284021 | Nókis qalası hákimiyatı | 14 | 2022-06-27T11:21:01Z | Nominatim search | none | both differ |

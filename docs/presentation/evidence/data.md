# Evidence: data (§8 regulatory scope, §9 actual data, §20 quality work)

Owner: xray-data. Read-only against the live server and the code; no product change was made for this file.

## Where the numbers come from

- **Live server:** `https://xray.86-106-181-114.sslip.io`, read 2026-12-03 14:09–14:14 (Tashkent) as the analyst judge
  (`POST /api/v1/auth/judge-sign-in {"role":"analyst"}`, then the GETs named in each row; all under `/api/v1`).
- **Snapshot:** `snp_20261203T082107_8e42ed`, contract 2.6.0, built 2026-12-03 08:21 UTC (13:21 Tashkent).
- **Counts the API does not expose** (sellers, districts, distinct products) come from a check build of the same
  inputs (`snp_demo_check1`, 13:48). Its rows and coverage match the live snapshot for every real dataset (table 1);
  the query is given with each such number.
- **These numbers move.** The server's daily collector (06:45 Tashkent) ran for the first time from 13:47, and the
  round-2 deploy rebuilds the snapshot. CBU days and uzex.uz monitoring rows will grow, and the two labelled demo
  datasets appear (section 6). Re-read every number from the endpoints below on the deployed build before it goes
  on a slide.

## 1. Records by data class (never summed into one headline)

`GET /sources/data-freshness` → `classes[]`, and `GET /sources/datasets` → `rows` per dataset.

| Class (UI label) | Dataset | Records | Coverage | What a record is |
|---|---|---:|---|---|
| observed_public | `uzex_monitoring` | 1,804 | 2026-11-05 → 2026-12-02 | daily min and max lot price per seller and contract, uzex.uz monitoring |
| observed_public | `uzex_weekly_quotes` | 231 | 2026-10-05 → 2026-11-16 | weekly exchange quote per product, uzex.uz |
| observed_public | `cbu_rates` | 729 | 2023-12-29 → 2026-12-03 | one official USD/UZS rate per day, cbu.uz |
| observed_public | `cbu_base_rate` | 2,529 | 2020-01-01 → 2026-12-03 | the CBU base rate per day, expanded from **9** rate decisions (`GET /regulatory/reference-rates`) |
| aggregated_observations | `narxstat_weekly` | 62,094 | 2026-09-28 → 2026-11-23 | narx.stat.uz averages: 3,780 region averages and 58,314 district averages |
| aggregated_observations | `siat_3780` | 5,481 | 2013-01-01 → 2026-10-01 | SIAT monthly average market price, Tashkent city |
| aggregated_observations | `narxtahlil_districts` | 0 | — | the only file is quarantined (section 5) |
| synthetic_evaluation | `uzex_registry_sample` | 500,000 | 2022-01-03 → 2026-10-30 | the organizer's fictional exchange (wholesale) deals; never retail prices |
| estimated_parameters | simulation parameter set "Kalibrlash 2026-12-03" v3 | 30 parameters | — | 7 estimated from data, 23 scenario assumptions (`GET /simulation/parameters` → `counts`); 3 calibration runs succeeded (`GET /calibration/runs`) |
| observed_authorized | `soliq_fiscal` | 0 | — | awaiting authorization; the import format is ready |

Class totals (`classes[]`): observed_public 4 datasets, 5,293 records; aggregated_observations 3 datasets, 67,575;
synthetic_evaluation 1 dataset, 500,000. Simulated observations belong to the twin's evidence file.

**Honest headline:**
- 2,035 observed exchange prices (1,804 + 231);
- 729 daily official exchange rates;
- 67,575 aggregated statistical prices;
- the 500,000 synthetic records shown apart, labelled fictional.

The 5,293 observed_public total includes 2,529 days of a step series built from 9 base-rate decisions. Do not
present that total as "5,293 observations".

## 2. Sources

`GET /sources` returns 12 registered sources, by integration state:

| State | Sources |
|---|---|
| connected (collected by the server) | `cbu_rates`, `cbu_base_rate`, `siat_3780`, `uzex_contracts`, `uzex_monitoring`, `uzex_weekly_quotes` |
| manual upload (a person downloads the file) | `narxstat_weekly`, `narxtahlil_districts`, `price_observation_csv`, `soliq_receipt_check`, `uzex_registry_sample` |
| awaiting authorization | `soliq_fiscal` |

- **Six public sources have rows in the live snapshot:** UZEX monitoring, UZEX weekly quotes, CBU rates, the CBU base
  rate, narx.stat.uz and SIAT.
- **`uzex_contracts`** (the uzex.uz listing and deal register) gives contract identity and units to the monitoring
  rows; it has no price rows of its own. Its first server run was still `running` at 14:12 (95 files stored).
- **Every stored file** has a sha256 and the time it was received (`GET /sources/{id}/files` → `sha256`,
  `received_at`; `meta.source_files` in the snapshot).

## 3. Coverage

**History** (`GET /sources/datasets` → `coverage_start`, `coverage_end`):
- SIAT monthly since January 2013: 166 months.
- The CBU base rate since 2020; CBU daily rates since 29 December 2023.
- narx.stat.uz: 9 weeks.
- uzex.uz monitoring: 21 trading days. This is deliberate: the collector never fetches monitoring older than
  28 days (`docs/data/DAILY_COLLECTION.md`).

**Products** (`GET /observations/datasets` → `product_keys`; distinct canonical products from the check build):

| Dataset | Product keys | Canonical products |
|---|---:|---:|
| uzex_monitoring | 277 | 8 |
| uzex_weekly_quotes | 108 | 7 |
| narxstat_weekly | 37 | 32 |
| siat_3780 | 41 | 40 |
| all real data | — | 49 (`SELECT count(DISTINCT product_id) FROM obs.price_observations WHERE data_class IN ('observed_public','aggregated_observations')`) |

**Geography:**
- narx.stat.uz: 14 regions and 206 districts (`obs.entities`: 14 `region_aggregate`, 206 `district_aggregate`).
- SIAT: Tashkent city.
- UZEX: national.

**Enterprises** (`obs.entities WHERE dataset_id = 'uzex_monitoring'`):
- 239 seller series: 44 with a named seller and 195 known only by contract number ("Shartnoma N"; the contract's
  identity is kept).
- By product: wheat 212 series, cement 12, LPG 8, urea 3, ammonium nitrate 2, feed 1, copper cathode 1, diesel 1.
- The organizer's synthetic enterprises are not counted here.

**Sugar, the candidate example:**
- **Real exchange evidence:** 4 weekly UZEX quotes for TS-2 sugar, 19.10–16.11.2026, 11,895,000–11,920,000 so‘m.
  The source does not state the unit; the check build gives `uzex_weekly_quotes`, `product_id = 'sugar'`.
  `GET /regulatory/products` shows exchange check `observed` for «Shakar».
- **No seller-level trades:** the open monitoring window has none for sugar (0 rows).
- **Retail side:** narx.stat.uz and SIAT.

## 4. Cadence

**Expected cadence** (`GET /sources/freshness` → `expected_cadence`, `status`, `age_days` at 14:09):

| Source | Cadence | Status | Age |
|---|---|---|---|
| cbu_rates | daily | fresh | 0 days |
| uzex_monitoring | daily | fresh | 1 day |
| narxstat_weekly | weekly | fresh | 10 days |
| siat_3780 | monthly | stale | 63 days (SIAT's observed publication lag is 46 days: `GET /sources/data-freshness` → `publication_lag_days`) |
| uzex_weekly_quotes | weekly | stale | 17 days (newest page 16.11) |

**The collector:**
- `xray sources daily --wait`, then `xray snapshot build --wait`, then the surveillance run.
- Two schedules: on the server at 06:45 Tashkent (since 2026-12-03), and on the dev Mac at 06:30.
- Order: CBU → the uzex.uz listing (every 7 days) and register (every 3 days) → monitoring → weekly quotes.

**The rules held in code:**
- At most one request per second, with a generic User-Agent.
- robots.txt is checked on every request; `/Trade/Offer*` is refused.
- narx.stat.uz is never fetched by the server.

## 5. Data-quality processing (§20)

**Live findings** (`GET /sources/datasets/{id}/quality` → `rules`, `reliability_states`): 21 findings, 6 rows held back.

| Dataset | Rule | Class | Findings | Effect |
|---|---|---|---:|---|
| narxstat_weekly | `audit20.local_extreme`: one district moves ≥2× while the rest do not | B | 14 | flagged, kept (example: ×2.60 in one district while the median of the other 183 units is ×1.03) |
| uzex_weekly_quotes | `audit20.stated_currency`: the source names USD inside a so‘m row | A | 6 | excluded: 6 rows quarantined |
| uzex_weekly_quotes | `price_data_guard.scale_break` | B | 1 | flagged, kept |

Rows accepted (`reliability_states`):
- uzex_monitoring: 1,804 of 1,804;
- narxstat_weekly: 62,094 of 62,094;
- siat_3780: 5,481 of 5,481;
- uzex_weekly_quotes: 225 accepted, 6 quarantined.

Every row is listed with its reason and decision (`GET /sources/quarantine?dataset_id=…`).

**Gaps stay gaps.** SIAT has 1,325 published cells missing; they stay missing and are never imputed
(`missing_published_values`). Products outside our catalogue stay unmapped rather than guessed: 46 series in
uzex_monitoring and 1,629 in the weekly quotes (`unmapped_series`).

**Quarantined documents.** narxtahlil.uz's district file is held back whole: 81 records. It came from a
robots-disallowed `/api/` path, with no record that a person downloaded it (`GET /sources/datasets` notes for
`narxtahlil_districts`).

**Proofs in the test suite** (`server/tests/sources`):
- **Lineage:** every row points to a stored file, and demo rows point to their generator
  (`test_build.py::test_lineage_points_to_stored_files`).
- **Reparse:** every snapshot row is reparsed from its stored raw file and matches
  (`test_sources_api.py::test_reparse_proves_snapshot_rows_from_the_stored_raw_files`).
- **Determinism:** the same inputs give the same tables (`test_build.py::test_same_inputs_same_tables`).
- **Classes:** no dataset mixes data classes (`test_build.py::test_datasets_and_classes`).
- **Review queue:** the analyst review queue (decision 69) is fed by `data.audit20`, `surveillance.guard` and
  `intl.quality`; demo datasets are excluded.

## 6. Demo data after round 2 (labelled, never counted as observed)

Round 2 is commit 73d69ab, deployed server-only on the user's approval. After its snapshot rebuild:
- `demo_retail` is expected to have about 1,660 rows, for /chakana.
- `intl_demo` is expected to have about 1,260 rows.
- Both are class synthetic_evaluation, labelled «Namuna ma’lumot» and listed in `meta.dataset_demo` (generator id,
  version, seed). Verified in the check build; still to confirm on the deployed build: `GET /sources/datasets`.
- They appear in the market watch only in the `demo` group.

## 7. Regulatory registry (§8)

Source: `GET /regulatory/registries`, `/regulatory/products`, `/regulatory/documents`, `/regulatory/requirements`.
The counts are read from the stored legal text, never hard-coded.

| Registry | Document | Positions in force | Stored editions |
|---|---|---:|---|
| `essential_goods`, socially significant goods | VMQ-716 of 19.12.2022, Nizom, annex 1 (lex.uz/uz/docs/6321693) | 10 | 2 (edition 2025-12-16; in force from 2024-03-29) |
| `exchange_listed`, sold only through the exchange | PQ-3386 of 14.11.2017, annex (lex.uz/uz/docs/3409608) | 37 | 4 (newest edition 2024-12-28) |

**Essential goods with real price series: 8 of 10.**
- Linked: wheat and flour, beef, poultry, eggs, cottonseed oil, sunflower oil, rice, sugar (narx.stat.uz and SIAT).
- Not linked: «Qolipli non» (moulded bread) and «Sut (qadoqlangan)» (packaged milk). The statistics publish bread
  from first-grade flour and fresh milk, which are different products, so they are deliberately not linked.

**Exchange-listed positions:**
- 11 of 37 have real data.
- 9 of 37 have an `observed` exchange check: petrol, diesel, copper cathode, cement, sugar, wheat, flour, feed, LPG.

**The legal rule used** (`sharp_price_swing_30d`, status `verified_from_source`):
- Nizom point 3: a price rise within the last 30 days equal to or above the CBU base rate, as worded by VMQ-165 of
  28.03.2024. The base rate is 14 % since 24.03.2025.
- Applying the rule per seller and product is our analytic choice; the law speaks of the product price. The
  methodology says so.
- raqobat.gov.uz is not ingested; make no claim about it.

## 8. Screenshot states (judge analyst, 1920×1080)

| URL | What to show |
|---|---|
| `/manbalar` (tab `manbalar`) | the freshness board (fresh, stale and never-collected sources) and the source registry with classes and integration states |
| `/manbalar?tab=toplamlar` | datasets with records by class and per-dataset quality (pick `uzex_weekly_quotes` to show the 6 quarantined USD rows) |
| `/manbalar?tab=hujjatlar` | VMQ-716 and PQ-3386 with every stored edition, sha256 and retrieval time |
| `/manbalar?tab=metod` | the 30 parameters with provenance (7 estimated, 23 assumptions) and the calibration runs |
| `/manbalar?tab=snapshot` | snapshot builds with the contract version |
| `/tovarlar` | the two registries with data coverage per position and the "Manba: www.uzex.uz" link |
| `/chakana` (after round 2) | the «Namuna ma’lumot» label on the demo retail data |

## 9. Risks and limits a juror could raise

- **Short exchange history.** Seller-level exchange data covers only the open 28-day window (21 trading days).
  Longer history is not collected, by our own rule.
- **Overdue sources:**
  - the weekly quotes since 16.11;
  - SIAT is monthly with an observed publication lag of 46 days, Tashkent city only.
- **No shop-level retail data.** narx.stat.uz and SIAT give averages. /chakana shows labelled demo data until an
  authorized export exists. Fiscal receipts await authorization: 0 rows.
- **Seller identity.** 195 of the 239 seller series are identified by contract number only. One named seller label
  is mis-parsed: «2% азота) Ф/х "Турон"», where part of the product text spills into the name. Avoid it in
  screenshots; reported to the lead.
- **The 500,000 organizer records are fictional.** Never call them retail prices or add them to observed counts.
- **Bread and packaged milk** have no linked series (section 7).
- **The numbers change daily.** Recheck every one on the deployed build.

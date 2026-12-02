# Session `data`: regulatory registries, source ingestion, snapshot builder (directive 04, stages A/B)

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`. Branch `session/data`.

## Goal
Real data flows in reproducibly: the regulatory registries come from stored legal text; every source ingests
idempotently with provenance and its data class; one deterministic build produces an analytical snapshot whose
`obs.*` layer the surveillance, DNA and simulation engines read.

## Your files
`server/src/xray/modules/regulatory/**`, `server/src/xray/modules/sources/**`, `server/src/xray/warehouse/build/**`,
`server/tests/regulatory/**`, `server/tests/sources/**`, `docs/data/**` (except `SOURCES_STAGE_A.md`, which you may
extend). Each module exposes `router` (in `router.py`), job handlers (in `jobs.py`) and CLI commands (in `cli.py`,
`register(subparsers)`); the lead's registry discovers them.

## Contracts you implement
- `server/src/xray/contracts/regulatory.py` and `db/schema/reg.py`.
- `db/schema/src.py`: sources, files with `data_class` and `file_kind`, schema mappings, runs, errors, checkpoints,
  record decisions.
- `warehouse/contract.py` v2: every table, especially `obs.*`, and `aggregates.py` for `ana.*`. Do not reimplement it.
- `ana.snapshots` registration: promote to current, then call `xray.warehouse.access.invalidate_cache()`.

## Work, in priority order

1. **Regulatory registries** (`docs/data/SOURCES_STAGE_A.md` has the verified facts):
   - Fetch PQ-3386 (lex.uz/uz/docs/3409608) and Cabinet resolution No. 716 (lex.uz/uz/mact/-6321693). Fetching needs
     `XRAY_ALLOW_NETWORK_SOURCES=true`; use rate limiting and a generic User-Agent.
   - Store each raw page in the object store with URL, retrieval time, sha256 and edition date (`reg.document_versions`).
     Commit the fetched pages under `data/reference/regulatory/` with a SOURCES note, so builds also work offline.
   - Parse the annex lists into `reg.entries` with verbatim names, positions, footnotes, status and effective dates.
     Counts must come from the text (A: 38 positions, 13 expired; B: 10).
   - Add Uzbek Latin, Cyrillic and Russian names, and map entries to analytical products (`reg.entry_products`).
   - Record the requirement `sharp_price_swing_30d` in `reg.monitoring_requirements`, with clause
     "716-son qaror bilan tasdiqlangan Nizomning 3-bandi" (the Nizom's exact title taken from the stored page).
   - Check the resolution's edition list before freezing Registry B: a 16.12.2025 edition (resolution No. 791) is
     mentioned but unverified. Store the version you actually verified.
   - Store the CBU base-rate history in `reg.reference_rates`, from an official CBU page, with its URL and date.
     If you cannot verify a value from an official source, store none and say so. Never invent rates.
   - Expose the regulatory endpoints and project the registries into `obs.monitored_products`.

2. **Source ingestion** (04 `uzex_daily_surveillance_engine`, "Daily ingestion"):
   - Requirements: checksums, idempotent processing (the same sha256 never duplicates), duplicate detection,
     per-file-kind schema-drift detection, incremental checkpoints, record validation with per-record errors, import
     history (`src.ingestion_runs` with stats), retry policies, source availability monitoring, freshness.
   - Adapters:
     - **uzex.uz price-level monitoring:**
       - Only the open 4-week window is used. The 2024 file left the repository on 2026-12-03 (decision 13); its
         sha256 stays quarantined.
       - A live fetch runs for a CONFIGURED list of contract ids. Respect robots.txt (allowed: `/Home/Monitoring`) and
         keep at most 1 request per second. The UI attributes uzex.uz, as its terms require.
       - Min and max are stored as `range_min` and `range_max` rows; the seller comes from the contract name.
       - No ids are invented.
     - **SIAT 3780** (`aggregated_observations`): monthly Tashkent average, `average_market`. Zero is missing. No units
       are invented: take the unit from the SIAT metadata if it states one, otherwise record it as unknown and say so.
     - **narxtahlil.uz weekly districts** (`aggregated_observations`, `district_average`): the local snapshot always;
       a live fetch of the weekly Excel only if you verify its format.
     - **CBU USD/UZS** (`observed_public`): factor `usd_uzs`. Seed from the local file; the live fetch is
       `cbu.uz/uz/arkhiv-kursov-valyut/json/USD/YYYY-MM-DD/`, with checkpoints and backfill.
     - **The organizer registry** (`synthetic_evaluation`, dataset `uzex_registry_sample`, label
       `Sintetik baholash — tashkilotchi namunasi`):
       - Port the validated normalisation from `~/Desktop/UZEX(saralash)/uzex_engine` (products.py, names.py,
         regions.py, quality.py), credited in docstrings. Its `docs/DATA_FORENSICS.md` gives the reconciliation
         targets: 500,000 deals; 33,719 annulled; 6,590 USD; ≈ 220.477 trillion UZS all and ≈ 205.739 trillion
         realised.
       - Write `norm.deals` plus `obs.*`:
         - `executed` and `initial_offered` rows with quantities;
         - supply as offered and sold lots;
         - sellers as `obs.entities` with codes `S-` + sha256(inn)[:6] and `real_identity=false`.
       - It uses its own fictional USD rates, never CBU's.
     - **Price observation CSV v1** (the judge's upload): `date,entity,owner,product,spec,unit,price_type,price,
       quantity,region,source_row`.
       - Every column is validated, rejects list their line numbers, and the file carries its declared data class.
       - Document the format in `docs/data/PRICE_OBSERVATION_CSV.md`, with an example file under
         `data/reference/examples/`.
   - Trading calendar: `obs.trading_calendar` with basis `observed_activity`, derived per source. Do not claim an
     official schedule you did not find.

3. **Snapshot builder** (`warehouse/build`):
   - Deterministic, writing one file per snapshot. It produces raw, norm, ana (through `build_aggregates`), ref and
     obs, plus meta with files, sha256, quality rules and findings with record decisions applied, and column profiles.
   - Jobs `snapshot.build`, `source.ingest_file`, `source.refresh`. CLI `xray sources seed`, `xray snapshot build
     --wait` and `xray data report`.
   - Endpoints: sources, files upload (size cap, CSV/XLSX sniffing, zip-bomb guard), runs, freshness, datasets,
     quality, quarantine and decisions (audited), lineage, snapshots.

4. **Reports:** `xray data report` writes `docs/data/INVENTORY.md` and `docs/data/QUALITY.md`, computed from the
   built snapshot. Commit them.

## Additions (lead, after the Stage A review)
Do these right after the uzex.uz monitoring adapter, before the remaining adapters.

1. **Contract ids for more sellers:** robots.txt allows `uzex.uz/Trade/ContractsSumNew` and `uzex.uz/Trade/List`.
   Check them for contract ids, or contract names with sellers, for Registry A/B goods.
   - If found, fetch monitoring per contract as for sugar: at most 1 request per second, raw files with sha256, a
     www.uzex.uz link on every surface.
   - No ids are invented.
   - If none are listed, record the finding in `docs/data/SOURCES_STAGE_A.md`.
2. **WeeklyQuotes** (`uzex.uz/WeeklyQuotes`): public for the last 4 weeks; about 1,156 product rows per import,
   domestic and export.
   - Store each import raw with sha256, as freq `week` and entity_type `market_aggregate`, class `observed_public`.
   - Label it product-level, never seller-level. History builds from today.
   - The table states no price unit: take it from a verified source, or store and show it as unknown
     ("birlik ko‘rsatilmagan"). Never assume one.
3. **spot.uzex.uz:** read its robots.txt and terms before any fetch; the same rules apply. Write the finding down.
   Build an adapter only if both allow it and the format is verified.

## Notes from the earlier, stopped attempt (use them)
- Left-join the rates and add a class-A rule for USD deals without a rate. Round `amount_uzs` half-even.
- Make rules L07 and L09 relative to the snapshot's last date, not a fixed date.
- Schema mappings per file kind: SIAT adds a month column every month, so use a pattern for its month columns.
- The worktree guard may refuse compound shell commands that read outside the worktree. Use plain commands or a
  script in your scratchpad.

## Done when
- The full real snapshot builds from the CLI, with a reported time, size and per-table row counts (target ≤ 120 s),
  and the reconciliation tests (marked `dataset`) pass.
- Registries A and B load from stored text and their tests pass.
- Re-ingesting the same file is a no-op; a drifted file is reported.
- Commit, then message the lead with the results and any contract requests.

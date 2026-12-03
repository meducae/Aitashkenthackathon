# Integration readiness (draft, final round F2)

**What this is.** How the product takes in data today, and what an authorized government source would need (directive 14 §21).
- Session xray-intl wrote it for the supervisor. Session data reviews the source sections (1.1, 1.2 and 2.1–2.3).
- Checked against the code at platform/v1 `51e875e`, and against the live demo's `/readyz` at 00:38 on 2026-12-04.
- It describes no integration that does not exist, and nothing was built for it.

**Two kinds of statement, kept apart:**
- **Works today:** in the code at `51e875e`. Each statement names the file that does it.
- **External prerequisite:** needs an authorization, an agreement or a system outside the product. These are not built and not simulated.

Paths are relative to `server/src/xray/` unless they start with `docs/`, `infra/` or `web/`.

## 1. Works today

### 1.1 Data ingestion

Every file goes through one path (`modules/sources/ingest.py`):
- **Storage** (`register_file()`): files are stored content-addressed, one copy per source and sha256.
- **One ingestion run** (`ingest_file()`):
  - sniffs the file type;
  - checks the header against the source's active schema mapping (`src.schema_mappings`), so a changed layout is detected;
  - parses;
  - records errors per record and keeps run statistics.
- **Reading** (`parse_stored()`): the one reader, used by ingestion and by the snapshot build. Parsed records are not copied into PostgreSQL, so a snapshot can be rebuilt from `src.*` and the object store.
- **Quarantine:** a user with `quarantine.review` decides the records the quality rules quarantine (`POST /api/v1/sources/quarantine/decisions`).

**Entry points:**
- **API:**
  - `POST /api/v1/sources/{source_id}/files`: a multipart upload that declares its data class;
  - `POST /api/v1/sources/{source_id}/refresh`: a background job, answered with 202.
- **CLI:** `xray sources ingest <path> --source <id>`, `xray sources refresh --wait` and `xray sources daily`.
- **Network:** fetches run only with `XRAY_ALLOW_NETWORK_SOURCES=true` (default false, `settings.py:52`). The application schedules nothing itself.

**File contracts an outside party can deliver today:**

| Contract | Carries | Upload | State |
|---|---|---|---|
| `price_observation_csv` v1 and v1.1 (`docs/data/PRICE_OBSERVATION_CSV.md`) | Price observations, one declared data class per file | `POST /api/v1/sources/price_observation_csv/files` | Built. Every column is validated, and rejected rows are reported by line. Without `sources.manage`, an uploader may declare only `observed_authorized` or `synthetic_evaluation` (`modules/sources/router.py:58`). |
| `retail_export v1` (`GET /api/v1/retail/contract`, `docs/data/RETAIL.md`) | One retailer's listing for one day | `POST /api/v1/retail/uploads` | Built. No authorized retailer export exists. |
| `fiscal_export v1`, CSV or JSONL (`GET /api/v1/fiscal/contract`, `docs/data/FISCAL_RECEIPTS.md`) | Authorized fiscal receipts | `POST /api/v1/fiscal/imports` (`fiscal.import`) | Built on proposed field names, not confirmed Soliq fields: no export has been received (`modules/fiscal/mapping.py`). Only the canonical, pseudonymised form is stored, never the delivered bytes (`modules/fiscal/paths.py`). Judge personas get an in-memory dry run that stores no file. |
| Receipt QR link (`modules/fiscal/link.py`) | One public receipt an analyst submits | `POST /api/v1/fiscal/receipt-checks/link` checks the link; `POST /api/v1/fiscal/receipt-checks` submits the receipt (`fiscal.submit`) | Built. The server parses the link and never opens it; the submitted receipt is stored as evidence. |

### 1.2 Source registry

- **Where it lives:** `modules/sources/catalog.py`, written to `src.sources` by `xray sources seed`.
- **What each `SourceSpec` states:**
  - its kind: `file_bundle`, `http_public`, `upload_contract` or `authorized_api`;
  - its data class;
  - its adapter and the adapter's version;
  - its integration state: `connected`, `manual_upload`, `awaiting_authorization`, `disabled` or `error`;
  - its expected cadence and licence;
  - its file kinds, with their expected columns.

The 12 sources at `51e875e`:

| Source | Kind | Data class | State | Cadence |
|---|---|---|---|---|
| `uzex_registry_sample` (the organizer registry) | file_bundle | synthetic_evaluation | manual_upload | static |
| `uzex_monitoring` | http_public | observed_public | connected | daily |
| `uzex_contracts` | http_public | observed_public | connected | weekly |
| `uzex_weekly_quotes` | http_public | observed_public | connected | weekly |
| `siat_3780` | http_public | aggregated_observations | connected | monthly |
| `narxtahlil_districts` | http_public | aggregated_observations | manual_upload | weekly |
| `narxstat_weekly` | http_public | aggregated_observations | manual_upload | weekly |
| `cbu_rates` | http_public | observed_public | connected | daily |
| `cbu_base_rate` | http_public | observed_public | connected | monthly |
| `price_observation_csv` | upload_contract | observed_authorized | manual_upload | static |
| `soliq_fiscal` (FAIR PRICE, cashback) | authorized_api | observed_authorized | awaiting_authorization | daily |
| `soliq_receipt_check` | upload_contract | observed_public | manual_upload | static |

- **`connected` means the adapter can fetch the source itself.** In the live demo, uzex.uz (or its upstream) drops connections from the server's address. So uzex.uz is collected on a machine with an Uzbek address and sent to the server as a batch checked by sha256. The server's own timer refreshes `cbu_rates` and rebuilds the snapshot (`docs/data/DAILY_COLLECTION.md`, section "The live server").
- **Licences:**
  - uzex.uz data must link to www.uzex.uz;
  - the organizer registry may be used only within the competition;
  - no licence was found for narx.stat.uz, so it is credited as the source; no terms of use were found for the receipt check (both checked 02.12.2026);
  - `narxtahlil_districts` has no licence entry in the catalogue.
- **Reads:** `GET /api/v1/sources`, `/sources/freshness`, `/sources/runs`, `/sources/datasets/{id}/quality` and `/sources/lineage` (permission `sources.read`).
- **Gap found while writing: the international benchmark's `kz_stat_retail` source is not registered.**
  - Its spec is defined in `modules/intl/sources.py:113`, but it is not in `catalog.SOURCES`. The comment at line 112 says `catalog.py` appends it; nothing does.
  - So `xray sources ingest … --source kz_stat_retail` stops in `register_file()` with «Manba topilmadi» (`modules/sources/ingest.py:260–262`), and the snapshot build's intl hook receives no file.
  - The benchmark is hidden (decision 72), so nothing on screen is affected.

### 1.3 Analytics API

- **The API:** FastAPI under `/api/v1`, described at `/api/v1/openapi.json`. The interactive docs are off in production (`app.py:50`).
  - At `51e875e` the application declares 203 paths and 221 operations (counted from `create_app().openapi()`).
  - The web types are generated from the server's Pydantic models (`npm run gen:api`).
- **Conventions** (`docs/architecture/CONTRACTS.md`):
  - analytics are GET requests;
  - errors are RFC 9457 problems with a stable code and the request id;
  - long work runs as a job, answered with 202;
  - exact money is a decimal string.
- **Every analytics service returns one `AnalyticResult`** (`contracts/results.py`) with:
  - the data context: dataset, data class, snapshot, coverage and the demo flag;
  - eligibility: whether the method's prerequisites held, with the reasons. A service never returns a number it could not defensibly compute;
  - typed tables, facts with units, and a quality report;
  - the method: its id, version, parameters and prerequisites;
  - the source references (1.5) and the computation time.
- **33 services** are registered in `contracts/analytics.py` (`SERVICES`), each with its permission (`market.read` or `signals.read`).
- **Services read only the current snapshot**, through read-only DuckDB connections (`warehouse/access.py`).
  - A snapshot file is never modified.
  - A newly promoted snapshot is picked up within 5 seconds (`CACHE_SECONDS`).
  - Requests already running finish on the old file.

### 1.4 Authentication and authorization

- **Local accounts only** (`modules/iam`):
  - passwords are hashed with Argon2id;
  - login checks are constant-time, with a lockout per account and a failure budget per IP;
  - every attempt is audited.
- **Sessions are kept on the server:**
  - the cookie holds a random 256-bit token, and the database stores only its SHA-256;
  - cookies are HttpOnly, Secure in production and SameSite=Lax;
  - a session ends after 12 hours, or after 120 idle minutes (`settings.py:36–37`).
- **CSRF:** every unsafe request must send the session's CSRF token in `X-CSRF-Token`.
- **Permissions:** 29 permissions and six roles (admin, analyst, investigator, reviewer, data_operator, auditor), in `modules/iam/permissions.py`.
  - Every route and every analyst tool checks its permission on the server.
  - Rules about specific records, such as case membership, are enforced in the services.
  - The only anonymous data routes are `/api/v1/public/*`. They are rate-limited per IP and return observed-class aggregates of the current snapshot (`modules/public/router.py`).
- **Judge personas** (decision 51) are a demo feature: no password, and no writes to shared state. Only `XRAY_JUDGE_SIGNIN` turns them on. It is off by default (`settings.py:47`) and on in the live demo.
- **Not present:**
  - single sign-on: there is no OIDC, SAML, LDAP or OneID code;
  - service accounts or API tokens. A system that calls the API today must sign in as a user, with the same session limits.

### 1.5 Evidence references

- **Source references:** every result lists `source_refs` (`contracts/results.py`):
  - the dataset, its data class and the snapshot id;
  - the table;
  - the observation ids, capped, with the full count and a flag when the list is truncated;
  - the period and the filters;
  - the method's id and version;
  - the source files with their sha256.
- **Lineage in the snapshot** (`warehouse/contract.py`):
  - `raw.*` keeps source records verbatim, with file id and line number;
  - `meta.source_files` lists every file with its checksum;
  - result tables carry the lineage columns `source_file_id` and `source_line`.

  `GET /api/v1/sources/lineage` serves it.
- **Case evidence** (`modules/investigations/evidence.py`; table `inv.evidence_items`, append-only by trigger) is a frozen copy taken at one snapshot. Each item has exactly one data class and a content hash, checked when it is written.
- **The case report** is one self-contained HTML file, downloaded with `GET /api/v1/reports/{report_id}/download` (permission `cases.export`). It holds:
  - every evidence item, with its data class and hash;
  - the sources and the limitations;
  - the statement that a statistical signal is not a legal conclusion.
- **The landing page's public numbers** each have their evidence and a downloadable pack (`GET /api/v1/public/evidence/{number_id}` and `…/pack`). `xray verify --all` recomputes them from the stored raw files.
- **The audit trail** is append-only and hash-chained (`modules/audit/service.py`). `xray audit-verify` or `GET /api/v1/admin/audit/verify` checks the chain.

### 1.6 Deployment

- **One host, Docker Compose** (`infra/docker-compose.yml`, `docs/operations/DEPLOYMENT.md`), with no managed cloud service:
  - PostgreSQL 17;
  - a one-shot migration;
  - the API (`xray serve`) and the worker (`xray worker`);
  - Caddy, which serves the web build and proxies `/api`, `/healthz` and `/readyz` on the same origin.
- **Secrets** live in a gitignored env file. In production the API refuses to start without the pseudonym key, or with insecure cookies.
- **Operations:**
  - health checks at `/healthz` and `/readyz`;
  - Prometheus metrics at `/metrics`, on the internal network only;
  - JSON logs that carry the request id;
  - backups with `infra/backup.sh` (a database dump, a tar of `var/` and SHA256SUMS), plus a written restore check.
- **Live demo:** https://xray.86-106-181-114.sslip.io.
  - It runs the same compose file, with a host override from a deploy kit kept outside the repository.
  - At 00:38 on 2026-12-04, `/readyz` answered `ready` with snapshot `snp_20261203T180222_370599`.
- **Scale:** the API is stateless and jobs are claimed with `SKIP LOCKED`, so replicas can be added. Nothing has been measured beyond today's data.

### 1.7 Data governance boundaries

- **Six data classes** (`core/schemas.py`, `Provenance`): observed_public, observed_authorized, aggregated_observations, estimated_parameters, synthetic_evaluation and simulation_output.
  - Every record, dataset, result, chart and export carries one.
  - Groups, controls and baselines hold one class only.
  - Synthetic and simulated data never enter an observed analysis.
  - Every observation row in the snapshot carries `dataset_id` and `data_class` (`warehouse/contract.py`).
- **The organizer registry** is invented sample data, class `synthetic_evaluation`. It is read in place from a read-only mount, never committed, and labelled on every screen that shows it.
- **Generated demo datasets** (decision 53) are labelled from the dataset id itself (`DataContext.demo`). Only one generator remains: `fiscal.retail_demo`, the retail sample.
- **Fiscal privacy** (`modules/fiscal/mapping.py`, `paths.py` and `privacy.py`):
  - an authorized export is parsed in memory, and only its canonical, pseudonymised form is stored. The delivered bytes, which carry clear tax numbers, are never stored;
  - merchant tax numbers become keyed pseudonyms (`XRAY_PSEUDONYM_KEY`);
  - consumer data, and every column the mapping does not know, are dropped at import;
  - nothing from an authorized export may reach an external model provider.
- **The AI analyst** calls an external model provider only when `ANTHROPIC_API_KEY` is set. Without the key, the analyst says it is not configured and everything else works.
- **Signals** are screening leads, never findings. Scores are ranks, not probabilities.

## 2. External prerequisites

None of these exists, and none is simulated. Each entry says what the product already has, what must come from outside, and what code the connection would add.

### 2.1 Authorized exchange data

- **Today:** only the public uzex.uz pages (`uzex_monitoring`, `uzex_contracts`, `uzex_weekly_quotes`; class `observed_public`).
  - uzex.uz keeps the deal register open for about a week and monitoring for 28 days. Older monitoring is a paid subscription (`docs/data/DAILY_COLLECTION.md`).
  - The organizer registry is invented data.
- **From outside:**
  - an authorization from the exchange and a data-sharing agreement;
  - the delivery: export files or an API, with its field list, including participant identity.
- **The connection:**
  - a `SourceSpec` of kind `upload_contract` or `authorized_api`, class `observed_authorized`;
  - an adapter that maps the delivery onto `norm.deals`, the deal table the organizer sample fills today. The build derives the `ana.*` aggregates from it.

  The screening signals filter by `dataset_id` and take the dataset's data class from `meta.datasets` (`modules/screening/signals/exchange_sync.py` and `common.py`), so they would run on the new dataset unchanged. Which methods' prerequisites hold depends on the fields delivered, and each result's eligibility says so.

### 2.2 Official statistical feeds

- **Today:** public statistics, read as they are published (pages and files). None comes as a feed under an agreement.
  - SIAT 3780 (monthly), narx.stat.uz weekly prices and narxtahlil district prices, class `aggregated_observations`;
  - CBU exchange rates and the base rate, class `observed_public`.
- **From outside:**
  - an official machine-readable feed (an API or bulk files) with its licence, cadence and revision policy;
  - a crosswalk from the official product classification to the registry's products.
- **The connection** has the same shape as today's `http_public` sources: a `SourceSpec`, an adapter and file kinds. Averages stay `aggregated_observations` and are never mixed with prices per seller.

### 2.3 Authorized retail transaction or fiscal data

- **Today:**
  - the `retail_export v1` and `fiscal_export v1` contracts (1.1), with upload, validation, quarantine and integrity rules;
  - `soliq_fiscal` is `awaiting_authorization`, and `GET /api/v1/fiscal/status` reports it;
  - the retail screen is hidden from the navigation, because it has only the labelled synthetic sample.
- **From outside:**
  - authorization from the Tax Committee and from retailers;
  - a data-sharing agreement covering pseudonymisation, retention, and whether any aggregate may reach a model provider;
  - the real export layout.
- **The connection:**
  - the real fiscal layout becomes a new mapping version in `modules/fiscal/mapping.py`, which maps its column names onto the canonical fields. The canonical model, the MXIK mapping and the integrity rules stay as they are.
  - a retail export in another layout needs an adapter onto `retail_export v1`.

### 2.4 Competition authority internal systems

- **What an internal system can take today:**
  - the JSON API, with its OpenAPI description;
  - case reports, as self-contained HTML;
  - the surveillance matrix as an Excel file (`GET /api/v1/surveillance/uzex/matrix.xlsx`, permission `market.export`);
  - analyst run exports (`GET /api/v1/analyst/runs/{run_id}/export`);
  - the audit trail, which can be verified.
- **From outside, and not built:**
  - single sign-on with the authority's identity provider;
  - service accounts or tokens for system-to-system calls;
  - a link to its case management or document flow: the product pushes nothing to other systems (no webhooks and no outbound notifications);
  - hosting inside the authority's network, under its backup and retention rules;
  - the legal status of exported reports.
- **The authority defines these requirements.** Each one is new work once it is known. Today's architecture neither blocks any of them nor implements them.

## 3. How an authorized source enters without changing the methodology

1. **Agreement and sample file** (external). They give the field list and the licence.
2. **Registry entry:** a `SourceSpec` in `catalog.py`.
   - It states the kind, the data class (`observed_authorized`), the licence, and the file kinds with their expected columns.
   - Its state is `awaiting_authorization` until data arrives, then `manual_upload` or `connected`.
3. **Adapter:** it parses the delivery into the source's records and carries its own version. The schema mapping makes header drift visible on every run.
4. **Ingestion:** the existing upload, refresh or CLI path, with content-addressed storage, errors per record and quarantine.
5. **Snapshot:** the build writes the rows with `dataset_id`, `data_class` and file lineage. Promotion makes the snapshot current.
6. **Methods:** the versioned methods read the new dataset as they read today's.
   - Eligibility reports any prerequisite that is missing.
   - Class separation keeps the new dataset apart from synthetic data.

**New code per source:** steps 2 and 3, with tests on a sample file.

**Unchanged:** the ingestion path, the object store, the snapshot contract, `AnalyticResult`, the methods and their versions, permissions and audit.

The gap in 1.2 shows why step 2 matters: a spec that is defined but not listed in `catalog.py` cannot be ingested.

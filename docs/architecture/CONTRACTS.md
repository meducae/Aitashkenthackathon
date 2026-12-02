# Shared contracts (lead-owned), v2 (directive 04)

Every module builds against the files below. Module owners never change them; they propose changes to the lead.
Read `docs/directives/README.md` first: its decisions override the directive texts.

| Contract | File | What it fixes |
|---|---|---|
| Operational database | `server/src/xray/db/schema/*.py`, migrations `0001`, `0002` | 72 tables in schemas `iam audit ops src ref reg fiscal ana sim inv ai`. Append-only triggers on 8 history tables (audit, evidence, case events, reliability history, legal text versions, simulation truth, DNA parameters, explanation factors). |
| Analytical snapshot | `server/src/xray/warehouse/contract.py` (v2.0.0) | DuckDB tables `meta raw norm ana ref retail fiscal obs`. **`obs.*` is the unified observation layer every engine reads** (price, supply, factor observations with data class, price type, owner, lineage; trading calendar; monitored products). |
| Aggregate definitions | `server/src/xray/warehouse/aggregates.py` | How every `ana.*` table is derived from `norm.deals`. |
| Snapshot access | `server/src/xray/warehouse/access.py` | `analytics_context` dependency: read-only DuckDB cursor on the current snapshot. |
| Test fixture | `server/src/xray/warehouse/testing.py` | `build_fixture_snapshot(path)`: synthetic contract-conformant data with a documented ground truth. Tests only. |
| Analytic result | `server/src/xray/contracts/results.py` | `AnalyticResult` (typed tables, facts, quality, method, source refs): the output of every analytics service. |
| Analytics services | `server/src/xray/contracts/analytics.py` | `SERVICES`: names, owners, GET paths, request models, permissions. |
| Chart descriptor | `server/src/xray/contracts/charts.py` | `chart.v1`: references a result and its columns, never numbers. |
| Analyst blocks | `server/src/xray/contracts/blocks.py` | `blocks.v1`: 12 block types, server-side validation rules. |
| Analyst API + SSE | `server/src/xray/contracts/analyst.py` | Sessions, turns, runs, results, export, status, suggestions; 7 SSE event types. |
| Analyst tools | `server/src/xray/contracts/tools.py` | `ToolSpec`, `ToolContext`, deep-mode stage checklist. |
| Regulatory registries | `server/src/xray/contracts/regulatory.py`, `db/schema/reg.py` | Registry A (PQ-3386 annex) and B (VMQ-716 Annex 1) from stored legal text; monitoring requirements; reference rates. |
| Daily surveillance | `server/src/xray/contracts/surveillance.py` | Matrix, cells, episodes, monitoring signals, rules, upload verification; formulas fixed. |
| Market DNA, explanation, local markets | `server/src/xray/contracts/dna.py`, `db/schema/ana.py` | Parameter provenance and statuses, explanation factors with evidence states. |
| Simulation lab | `server/src/xray/contracts/simulation.py`, `db/schema/sim.py` | Scenario spec v1 (units explicit), runs, truth (evaluation-only), evaluations, consumer impact, calibration, parameter registry. |
| Investigations, fiscal, network | `server/src/xray/contracts/{investigations,fiscal,network}.py` | Wave-2 APIs (investigations kept; fiscal waits for authorized data). |
| Permissions | `server/src/xray/modules/iam/permissions.py` | Permission codes and the six roles. |
| Module registry | `server/src/xray/app_modules.py` | Where module routers and job handlers are discovered. |
| Web types | `web/src/api/generated/*` (`npm run gen:api`) | TypeScript generated from the Pydantic models. Never edit by hand. |
| Web primitives | `web/src/app/*`, `web/src/workspace/*`, `web/src/charts/*`, `web/src/design-system/{tokens.css,motion.ts}`, `web/src/lib/format.ts`, `web/src/api/client.ts` | Router, auth, workspace shell, `<Chart>`, `<ResultChart>`, `buildOption`, motion and density tokens, formatting, HTTP client. |

## API conventions

- Base path `/api/v1`. JSON field names are snake_case. Errors are RFC 9457 problem+json with a stable `code` and
  the `request_id` (`server/src/xray/core/errors.py`).
- Authentication: HttpOnly session cookie `xray_session`. Every POST, PUT, PATCH and DELETE must send the session's
  `X-CSRF-Token`, which the client gets from `/auth/login` or `/auth/session`. Permissions are checked on the server
  with `Depends(require("<permission>"))`. Resource-level rules (case membership, session ownership) are enforced in
  services.
- Analytics endpoints are GET: the request model's fields are the query parameters, and lists repeat the key.
  Responses are `AnalyticResult`. A failed prerequisite returns 200 with `eligibility.eligible=false` and empty tables
  when the request was valid but the data does not support the calculation. Invalid input returns 422.
- Exact money is a decimal string. Statistical values are numbers. Dates are ISO `YYYY-MM-DD`. Timestamps are ISO
  8601 UTC.
- Pagination: `limit` + `offset` and `Page[T]` (`items`, `total`, `limit`, `offset`).
- Long work runs as a job: an endpoint returns `JobRef` with status 202. Job status: `GET /ops/jobs/{id}`.

## Data classes (directive 04, binding)

`xray.core.schemas.Provenance` (alias `DataClass`) is the one enum, carried by records, datasets, analyses, API
responses (`DataContext.provenance`), charts and exports:

| Class | Badge (UI) | Today |
|---|---|---|
| `observed_public` | Kuzatilgan · ochiq manba | uzex.uz sugar min/max per seller and day; CBU USD/UZS |
| `observed_authorized` | Kuzatilgan · ruxsatli | none (fiscal, FAIR PRICE exports await authorization) |
| `aggregated_observations` | Agregat kuzatuv | SIAT 3780 monthly Tashkent averages; narxtahlil weekly district prices |
| `estimated_parameters` | Baholangan | Market DNA parameters, explanation runs, calibration outputs |
| `synthetic_evaluation` | Sintetik baholash | the organizer registry (500,000 invented deals), team test scenarios |
| `simulation_output` | Simulyatsiya | simulation runs |

Groups, controls and baselines are single-class. Observed-family inputs may feed one explanation with lineage (output:
`estimated_parameters`). `synthetic_evaluation` and `simulation_output` never enter an observed analysis; observed
data enters a simulation only as calibration targets or parameters, with lineage. Synthetic and simulated entities are
shown by code (`S-3fa9c1`, `V-0042`), never by a name that could be read as a real enterprise.

Lineage columns in result tables are named `source_file_id` and `source_line` (column names cannot start with `_`).

## Data honesty rules (binding)

- `uzex_registry_sample` is the organizer's sample registry (class `synthetic_evaluation`): its README says every
  record is invented. It is shown only in synthetic evaluation mode with the label
  `Sintetik baholash — tashkilotchi namunasi`; its sellers are pseudonymous codes; its prices are never called market
  or retail prices.
- Observed and aggregated public data shows its source; uzex.uz data links to www.uzex.uz (its terms).
- No analysis mixes provenance classes inside one group, control or baseline.
- No Soliq / FAIR PRICE data exists. Their integrations show `awaiting_authorization`. Fiscal analyst tools are not
  registered, and `analysis_limitations` names the missing prerequisite.
- Statistical signals are screening leads, never findings of collusion. Scores are ranks, not probabilities.

## Module ownership (directive 04 sessions)

Parallel work runs in separate Claude Code sessions, each in `.claude/worktrees/<name>` on its own branch from
`platform/v1`. Briefs: `docs/sessions/<name>.md`. The lead reviews and merges.

| Owner | Server | Web |
|---|---|---|
| Lead | `core/`, `db/`, `contracts/`, `warehouse/{contract,aggregates,access,testing}.py`, `modules/{iam,audit,ops}`, `app.py`, `app_modules.py`, `cli.py`, migrations, `docs/architecture/` | `app/`, `workspace/`, `charts/`, `api/client.ts`, `lib/format.ts`, `design-system/{tokens.css,motion.ts}` |
| Session `data` | `modules/{regulatory,sources,observations}/**`, `warehouse/build/**`, `tests/{regulatory,sources}/**`, `docs/data/**` | – |
| Session `surveillance` | `modules/surveillance/**`, `tests/surveillance/**` | – |
| Session `dna` | `modules/{market_dna,explanation}/**`, `modules/screening/stats/**`, `tests/{market_dna,explanation}/**` | – |
| Session `simulation` | `modules/simulation/**`, `modules/screening/signals/**`, `tests/{simulation,screening}/**` | – |
| Session `web` | – | `features/**`, `pages/HomePage.tsx`, `pages/home/**`, `content.ts` |

Schema changes: owners write no Alembic migrations. Propose table or column changes to the lead (SendMessage), who
updates the contract and the migration on `platform/v1`; owners then merge `platform/v1` into their branch.

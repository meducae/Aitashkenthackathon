# Shared contracts (lead-owned)

Every module builds against the files below. Module owners never change them; they propose changes to the lead.
Read `docs/directives/README.md` first: its decisions override the directive texts.

| Contract | File | What it fixes |
|---|---|---|
| Operational database | `server/src/xray/db/schema/*.py`, migration `server/src/xray/db/migrations/versions/0001_initial_schema.py` | 52 tables in schemas `iam audit ops src ref fiscal ana inv ai`. Append-only triggers on audit, evidence, case events and reliability history. |
| Analytical snapshot | `server/src/xray/warehouse/contract.py` | DuckDB tables `meta raw norm ana ref retail fiscal`, product_key rules, units, money types. |
| Aggregate definitions | `server/src/xray/warehouse/aggregates.py` | How every `ana.*` table is derived from `norm.deals`. |
| Snapshot access | `server/src/xray/warehouse/access.py` | `analytics_context` dependency: read-only DuckDB cursor on the current snapshot. |
| Test fixture | `server/src/xray/warehouse/testing.py` | `build_fixture_snapshot(path)`: synthetic contract-conformant data with a documented ground truth. Tests only. |
| Analytic result | `server/src/xray/contracts/results.py` | `AnalyticResult` (typed tables, facts, quality, method, source refs): the output of every analytics service. |
| Analytics services | `server/src/xray/contracts/analytics.py` | `SERVICES`: names, owners, GET paths, request models, permissions. |
| Chart descriptor | `server/src/xray/contracts/charts.py` | `chart.v1`: references a result and its columns, never numbers. |
| Analyst blocks | `server/src/xray/contracts/blocks.py` | `blocks.v1`: 12 block types, server-side validation rules. |
| Analyst API + SSE | `server/src/xray/contracts/analyst.py` | Sessions, turns, runs, results, export, status, suggestions; 7 SSE event types. |
| Analyst tools | `server/src/xray/contracts/tools.py` | `ToolSpec`, `ToolContext`, deep-mode stage checklist. |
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

## Data honesty rules (binding)

- `uzex_registry_sample` is the organizer's sample registry. Its README says every record is invented. Every
  surface shows the dataset label `Tashkilotchi namunasi — fiktiv ma’lumot` (DataContext.dataset_label). It holds
  exchange (wholesale) deals: never call its prices retail prices.
- Real public data (SIAT 3780, uzex.uz monitoring, narxtahlil.uz, CBU rates) is `real_public` and shows its source.
- Synthetic evaluation data is `synthetic_evaluation`, exists only in tests and evaluation runs, and is labelled
  `Sun’iy sinov ma’lumoti`.
- No analysis mixes provenance classes inside one group, control or baseline.
- No Soliq / FAIR PRICE data exists. Their integrations show `awaiting_authorization`. Fiscal analyst tools are not
  registered, and `analysis_limitations` names the missing prerequisite.
- Statistical signals are screening leads, never findings of collusion. Scores are ranks, not probabilities.

## Module ownership (wave 1)

| Owner | Server | Web |
|---|---|---|
| Lead | `core/`, `db/`, `contracts/`, `warehouse/{contract,aggregates,access,testing}.py`, `modules/{iam,audit,ops}`, `app.py`, `app_modules.py`, `cli.py`, migrations | `app/`, `workspace/`, `charts/`, `api/client.ts`, `lib/format.ts`, `design-system/{tokens.css,motion.ts}` |
| A data platform | `modules/sources/**`, `warehouse/build/**`, `tests/sources/**` | – |
| B1 market analytics | `modules/market/**`, `tests/market/**` | – |
| B2 screening | `modules/screening/**`, `tests/screening/**` | – |
| C analyst backend | `modules/analyst/**`, `tests/analyst/**` | – |
| D dashboard | – | `features/market/**` |
| E analyst workspace | – | `features/analyst/**` |
| F public landing | `modules/public/**`, `tests/public/**` | `pages/HomePage.tsx`, `pages/home/**`, `content.ts` |

Schema changes: owners do not write Alembic migrations. Add columns or tables only in your own module's schema
section, list them in your report, and the lead generates the migration when merging.

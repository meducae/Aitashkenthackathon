# Progress

Integration branch: `platform/v1` (local). Nothing is pushed, and `main` is unchanged until the user agrees.
Directives and the user's binding decisions: `docs/directives/README.md`. Contracts: `docs/architecture/CONTRACTS.md`.

## Wave 0: foundation and contracts (lead), 2026-12-02

Done and verified:
- **Backend skeleton** (`server/`, Python 3.12, FastAPI, SQLAlchemy Core, psycopg 3, Alembic, DuckDB): settings, JSON
  logs with request and job ids, problem+json errors, security headers, request-size limit.
- **Database contract**: 52 tables in 9 schemas, one migration, and append-only triggers on four history tables.
- **IAM**:
  - Argon2id passwords and server-side sessions (hashed tokens, idle and absolute expiry).
  - Per-session CSRF token and code-defined permissions for six roles.
  - Account lockout and a per-IP failure budget; denials are audited in a separate transaction.
  - Admin endpoints for users, roles, audit log and audit-chain verification.
- **Audit**: hash-chained, append-only.
- **Jobs**: PostgreSQL queue with SKIP LOCKED, idempotency keys, retries with backoff, heartbeat, stale recovery and cancellation, plus a worker process.
- **Snapshot contract** and derivation SQL, read access, and a fixture snapshot with ground truth for tests.
- **Shared contracts**:
  - AnalyticResult, the analytics service registry (32 services), chart.v1, blocks.v1, and the analyst API with its SSE events.
  - The tool registry interface.
- **Web**:
  - React Router, React Query, auth provider and guard, login page, and the workspace shell with compact density and permission-aware navigation.
  - Motion tokens with a TS mirror and parity test, compact radii, and chart tokens.
  - ECharts `<Chart>`, `<ResultChart>` and the tested `buildOption`, Uzbek formatting, and the typed API client generated from the Pydantic models.
- The intro is untouched and its tests still pass: 53, now among 62 web tests.

Checks run: `server`: `uv run pytest` (16 passed), `ruff check`, `mypy` clean. `web`: `vitest` 62 passed, `tsc -b`
clean in lead-owned files.

## Deployment (lead), 2026-12-02

Container images (API and worker; web with Caddy), a production compose file, a CSP for the SPA, CI (lint, types,
tests, build, dependency audit, generated-types drift), a backup script, Prometheus request metrics on the internal
`/metrics` endpoint, and the runbook `docs/operations/DEPLOYMENT.md`. Not yet exercised: the production compose build
and a restore drill (planned in the verification wave).

## Wave 1 and early wave 2 (helpers in isolated worktrees, started 2026-12-02)

| Helper | Area | Status |
|---|---|---|
| A | Ingestion adapters, snapshot builder, sources and datasets API, data inventory and quality reports | running |
| B1 | Market analytics services and REST | running |
| B2a | Statistical and economic analyses | running |
| B2b | Synchronized pricing, signals, AI-11 retail detector, evaluation corpus | running |
| C | Claude AI Market Analyst backend | running |
| G | Fiscal receipt integrity backend | running |
| H | Investigations backend | running |
| Design-system port | UZEX-final generic components, react-aria based | running |
| D, E, F | Dashboard screens, AI analyst workspace, public landing | start after the port lands |

Wave-2 contracts are fixed: `server/src/xray/contracts/{investigations,fiscal,network}.py`.

## Areas still routed to a pending page

`/bozor`, `/tahlil`, `/mahsulot/:key`, `/sotuvchi/:inn`, `/ai-analyst`, `/signallar`, `/tekshiruvlar`, `/cheklar`,
`/manbalar`, `/boshqaruv`. Each area replaces `web/src/features/<area>/routes.tsx` when it lands.

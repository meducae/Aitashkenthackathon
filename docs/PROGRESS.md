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

## Directive 04 pivot (2026-12-02)

The product becomes four engines: WHAT (essential-goods and UZEX daily surveillance), WHY (Market DNA and price
explanation), WHERE (local markets, district level) and WHAT IF (market simulation lab). Cartel screening remains as
the detector that the simulator feeds and that is scored against hidden truth. The AI analyst stays standalone and gets
its tool extensions in stage G. The user's decisions 1-4 still hold (`docs/directives/README.md`).

### Stage A: done (lead)

- **Sources verified** (`docs/data/SOURCES_STAGE_A.md`):
  - Registry A: PQ-3386 annex, 38 positions, item 13 expired.
  - Registry B: Cabinet of Ministers resolution No. 716, Annex 1, 10 goods. They match the team's list, so the
    registry is legally verified.
  - point 3 of the Nizom approved by resolution 716 gives the documented sharp price swing rule (30-day rise ≥ CBU base rate).
  - uzex.uz: monitoring min/max per contract; weekly quotes (4 weeks public); robots and attribution rules.
- **Contracts v2:**
  - data classes (one enum) and the snapshot `obs.*` observation layer;
  - `reg` and `sim` schemas; surveillance, DNA, explanation and simulation tables;
  - migration 0002, tested up, down and up;
  - API contracts: regulatory, surveillance, dna, simulation;
  - fixture obs layer with daily ground truth;
  - navigation refactored to the directive's areas, with readiness gating and old routes redirected.
- **First-plan subagents:** stopped at the user's request (multi-session instead of subagents). None had committed code.
  Their findings are recorded below and in the session briefs.

### Stages B-H: parallel Claude Code sessions

| Session | Stage | Scope | Brief |
|---|---|---|---|
| `data` | B | Regulatory registries from stored lex.uz text; source ingestion (uzex.uz monitoring, SIAT, narxtahlil, CBU, organizer registry in synthetic mode, price-observation CSV upload); snapshot builder writing `norm.*` and `obs.*`; inventory and quality reports | `docs/sessions/data.md` |
| `surveillance` | B | Series, daily changes, episodes, monitoring signals including the 716 sharp swing, matrix API, Excel export, upload verification | `docs/sessions/surveillance.md` |
| `simulation` | E | NumPy engine, scenario spec v1, matched baseline and scenario, hidden truth, detector evaluation with the existing screening detectors, consumer impact, calibration | `docs/sessions/simulation.md` |
| `dna` | C/D | Market DNA, price explanation, district-level local markets | `docs/sessions/dna.md` |
| `web` | F | Monitoring Center, UZEX matrix, then DNA, explanation and simulator screens as their APIs land | `docs/sessions/web.md` |

Later: investigations (H), Claude tool extensions (G), fiscal integrity (waits for authorized data).

### Merged so far (as of 2026-12-02)

- **Surveillance (stage B)**, `session/surveillance` → c4df678. Covers:
  - series with price types never mixed, missing ≠ unchanged, and trading calendars;
  - three episode modes with ratio-based R;
  - signals: sudden, persistent, structural, deviation, supply, premium, insufficient data, and the sharp swing
    (Nizom point 3 of resolution 716, applied per series as the team's analytical application);
  - the matrix with legend tones, xlsx export without formulas, and verify-upload with `line:<n>` lineage.
  - 69 tests. The real uzex.uz sugar file (508 rows, 4 series) is recomputed by hand in tests.
  - Matrix latency on the fixture: p95 11 ms.
- **Web**, `session/web`: the UZEX matrix (virtualised, sticky, keyboard grid, URL filters, xlsx export,
  verify-upload panel) and the episode page. Both stay `ready = false` until the slice is verified on real data.
- **Public page bundle** (lead and web): the workspace and login load lazily, and components are imported by path.
  The index chunk went from 1,077 kB to 383 kB (122 kB gzip).
- **Earlier helpers:** the exchange synchronization detector (B2b), the stats foundation with anomalies and
  structural changes (B2a), and the analyst's Anthropic client layer (C).
- **Checks:** server 214 passed and 5 skipped (live Anthropic and registry-dataset tests); web 137 passed.
- **Review:** a read-only review session (`docs/sessions/review.md`) reviews each merged area.
- **Still open for the vertical slice** (session data):
  - CBU base-rate rows loaded by the standard seed command;
  - the real uzex.uz daily sugar dataset in the snapshot with its calendar;
  - the snapshot builder.
  - Then: a browser check of real sugar data → matrix → episode → CSV recompute, and `ready = true`.

### Deferred notes from the stopped subagents

- **Fiscal (G):**
  - list responses need `DataContext` and a `dataset_id` selector;
  - `GET /fiscal/contract` needs `fiscal.read | sources.read`;
  - receipts need `market_type` and `channel` (or read them from `receipt_observations.raw`);
  - `integrity_signals.signal_key` should carry a partial unique index;
  - child records need lineage columns.
- **Investigations (H):**
  - declare `/cases/assignable-users` before `/cases/{id}`;
  - attachments: an async route that checks auth and size before parsing multipart, and sniffs the type before storing;
  - normalise floats before content hashes (JSONB round-trip), then re-hash after insert;
  - closed cases are read-only; at most one lead per case;
  - a signal cannot be linked to two open cases.
- **Data platform (A):**
  - left-join rates, with a class-A rule for USD deals without a rate;
  - half-even rounding for `amount_uzs`;
  - snapshot-relative dates in rules L07/L09;
  - per-file-kind schema mappings;
  - SIAT and narxtahlil have no unit column, so units must not be invented.
- **Market (B1):**
  - `reliability=all` excludes `rejected`;
  - `/products/resolve` goes before `/products/{key}`;
  - profile routes take Path parameters plus a small query model.

## Areas still routed to a pending page

All directive-04 areas (`/monitoring`, `/uzex`, `/tovarlar`, `/korxonalar`, `/narx-izohi`, `/hududlar`, `/simulyator`),
plus `/tekshiruvlar`, `/ai-analyst`, `/manbalar`, `/cheklar`, `/boshqaruv`. Production navigation lists an area only
when its routes module sets `ready = true`.

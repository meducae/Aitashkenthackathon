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

### State of `platform/v1` (2026-12-02, evening)

- **How work lands.** Each session works in its own Terminal window, worktree and branch and commits only after its
  own full checks. The lead merges batches on an integration branch in a separate worktree and fast-forwards
  `platform/v1` only when one gate passes on the combined result: ruff format and lint, mypy, pytest with the
  project's own options, generated web types current, tsc, oxlint with warnings denied, vitest, the build and the
  index chunk at or under 400 kB. Session gates queue on a shared lock (`docs/sessions/_common.md`).
- **Last gate before this update (d6707f8):** server 869 passed and 11 skipped (live model, registry-dataset and
  network tests); web 432 passed; index chunk 398 kB.
- **Shared development snapshot `snp_20261202T153817_b0302f`:**
  - `narxstat_weekly` (aggregated observations): the nine narx.stat.uz weekly files the user downloaded, 62,094 rows,
    2026-09-28 to 2026-11-23, regions and districts with SOATO codes;
  - `uzex_weekly_quotes` (observed, public): 2026-10-05 to 2026-11-16;
  - `cbu_rates` (USD/UZS) and `cbu_base_rate` (observed, public): to 2026-12-02;
  - `siat_3780` (aggregated observations): monthly, to 2026-10;
  - `uzex_monitoring`: no rows. Only uzex.uz's open four-week window is used (README decision 13), and the two
    configured sugar contracts published nothing in it; the 2024 history is quarantined and leaves the repository;
  - `uzex_registry_sample` (synthetic evaluation): shown only in evaluation mode.
- **Merged engines and APIs:** regulatory registries; sources with live refresh, the open-window rule and lineage;
  observations; surveillance (contract v3 with the review fixes); screening with exchange and retail synchronization,
  residual correlation and parallel movements; simulation with calibration, the calibrated sugar showcase and the
  one-month price scenario; Market DNA, price explanation, district observations and the decision history;
  investigations with a stable service API; the fiscal receipt connector; the public landing API with evidence, packs
  and `xray verify`; the AI analyst.
- **Merged screens** (an area is listed in production only when its `ready` flag is true, see the table below):
  the landing, `/monitoring`, `/uzex` with the episode jump, `/tovarlar`, `/korxonalar`, `/hududlar`, `/simulyator`,
  `/tekshiruvlar` with the hypotheses workspace, `/ai-analyst`, `/manbalar`, `/cheklar`, `/boshqaruv`.
- **Live model check (2026-12-02, key in `server/.env`, never committed):** the three live tests passed
  (`XRAY_LIVE_TESTS=1 uv run pytest -q tests/analyst/test_analyst_live.py`). One real standard-mode question through
  the API finished with 4 tool calls and 5 validated blocks in 34.8 s: 14 input, 3,592 output, 92,807 cache-read and
  23,792 cache-write tokens, an estimated 0.105 USD. The answer stated that the question could not be answered as
  asked; the suggestion that produced the question is being fixed.
- **Gate note (round 3, 2026-12-02 evening).** One web test (the fiscal entry flow) timed out at 5,054 ms while the
  machine's load average was 17.5; alone, its whole file ran in 2.39 s and 1.96 s. Web test and hook timeouts are 20 s
  since then, and the gate lists every test that took 5 s or more, so a test that is slow on its own stays visible.
- **Reviews:** a read-only review session has reviewed surveillance, data, simulation, the workspace screens, the
  analyst, the public API, DNA and the hypotheses contract, and re-checked the fixes (reports in its messages; status
  per requirement in `docs/directives/GAPS.md`).
- **Open, in order:** the supervisor's independent browser checks on the shared stack; `ready` flags after each
  owner's real-stack check; exchange coverage for the Registry A goods from the open window and the daily refresh
  job; snapshot contract 2.4.0 (observation evidence, publication lags, the as-of helper); the hypotheses engine
  (directive 07) on its audited contract; the user's decisions on committing the nine downloaded files and on the
  intro's sample panel.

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

## Workspace areas and their `ready` flags

Production navigation lists an area only when its routes module sets `ready = true`, which its owner does after a
check on the real stack. Generated from `web/src/features/*/routes.tsx` at this update.

| Feature folder | Routes | `ready` |
|---|---|---|
| `admin` | — | true |
| `analyst` | — | true |
| `cases` | — | false |
| `enterprises` | — | false |
| `explanation` | — | false |
| `fiscal` | — | false |
| `goods` | — | false |
| `hypotheses` | — | false |
| `local` | — | false |
| `monitoring` | — | false |
| `simulator` | — | true |
| `sources` | — | true |
| `uzex` | — | false |

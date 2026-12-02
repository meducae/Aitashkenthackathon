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
| Investigation hypotheses (directive 07, DRAFT) | `server/src/xray/contracts/hypotheses.py` | `MarketEvent`, the versioned hypothesis registry, `HypothesisEvaluation` (two status dimensions), evidence graph, `EvidenceRequest`; section below. |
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

## Investigation hypotheses (directive 07) — DRAFT for audit

Drafted by session `hypotheses` (README decision 26); the lead and xray-review audit it before anything builds on it.
Capability matrix: `docs/architecture/HYPOTHESIS_CAPABILITY.md`. Endpoints, problem codes and rules are in the module
docstring of `contracts/hypotheses.py`; module `server/src/xray/modules/hypotheses` (to register in `app_modules.py`).

- **MarketEvent** (directive field list, plus `price_class`, `mode`, `observation_coverage`, `geographic_market`
  with its definition): normalized from a surveillance signal or episode, a screening signal, an analyst interval or
  a simulation run. Keeps `source_observation_ids` and dataset versions; an event without them is refused.
- **Registry**: `HypothesisDefinitionOut` / `HypothesisVersionOut` are data (`modules/hypotheses/registry/*.json`,
  seeded with `content_sha256`; a changed definition needs a new version). Each version names `method_id`,
  `method_version`, `methodology_version`, its requirements and the evidence request templates the planner uses.
- **HypothesisEvaluation**: `evaluation_status` (`NOT_APPLICABLE`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `EVALUATED`,
  `FAILED`) and `evidence_assessment` (`SUPPORTING_EVIDENCE`, `CONSISTENT_WITH_AVAILABLE_DATA`, `MIXED_EVIDENCE`,
  `CONTRADICTING_EVIDENCE`, `INCONCLUSIVE`), set only when `EVALUATED` (validator and table check). No probability,
  confidence percentage or score. `gated_by` names H07 / H14 when product comparability or data integrity stopped it.
  `result_sha256` covers the canonical result without ids and timestamps (deterministic recompute, as-of cutoff).
- **Evidence graph**: `EvidenceItem` (kind, epistemic type, data class, structured values, lineage, `shared_key`) and
  `EvidenceRelationship` (`SUPPORTS`, `CONTRADICTS`, `CONSISTENT_WITH`, `REQUIRES`, `DEPENDS_ON`, `ALTERNATIVE_TO`,
  `DERIVED_FROM`, `UNRESOLVED`) between event, hypothesis, test, evidence, observation and action nodes. Evidence
  used by several hypotheses is listed in `shared_evidence` and never counted as independent confirmations.
- **EvidenceRequest**: the directive's nine fields, `review_status`, an ordinal `priority_rank` with its reason and
  components, and its review history. Requests come only from unmet prerequisites and unresolved tests.

Schema request (the module's own tables, linked to cases by id; `inv.*` stays the investigations module's alone, so
these go in a new schema `hyp`; all append-only except `evidence_requests`):

| Table | Key columns |
|---|---|
| `hyp.market_events` | id, case_id → cases, event_type, mode, data_class, product_key, dataset_ids (jsonb), observation_start, observation_end, snapshot_id, event (jsonb MarketEvent), content_sha256, created_by, created_at |
| `hyp.hypothesis_definitions` | hypothesis_id (pk, `^H[0-9]{2}$`), family, created_at |
| `hyp.hypothesis_versions` | (hypothesis_id, version) pk, methodology_version, status (active/retired), method_id, method_version, definition (jsonb), content_sha256, created_at |
| `hyp.hypothesis_runs` | id, case_id, event_id → market_events, parent_run_id, trigger, mode, data_class, snapshot_id, as_of, registry_versions (jsonb), methodology_version, analyst_evidence_ids (jsonb), status, error, job_id, created_by, created_at |
| `hyp.hypothesis_evaluations` | id, run_id → runs, case_id, event_id, hypothesis_id, hypothesis_version, evaluation_status, evidence_assessment (check: set ⇔ EVALUATED), method_id, method_version, data_class, result (jsonb), result_sha256, created_at |
| `hyp.hypothesis_evidence` | id, case_id, run_id (null for analyst records), kind, epistemic_type, data_class, title, body (jsonb), dataset_id, snapshot_id, period_start, period_end, method_id, method_version, shared_key, content_sha256, created_by, created_at |
| `hyp.evidence_relationships` | id, run_id, source_type, source_id, target_type, target_id, relationship (check), hypothesis_id, note, created_at |
| `hyp.evidence_requests` | id, case_id, event_id, request_key (unique per case), template_id, hypothesis_id, body (jsonb), current_availability, review_status (check), priority_rank, priority_reason, priority_components (jsonb), last_run_id, created_at, updated_at |
| `hyp.evidence_request_events` | id (bigserial), request_id, at, actor_id, from_status, to_status, note, evidence_id, run_id |
| `hyp.hypothesis_reviews` | id, evaluation_id, case_id, kind, note, created_by, created_at |
| `hyp.counterfactual_comparisons` | id, evaluation_id, case_id, body (jsonb), created_by, created_at (class `simulation_output`) |

Append-only triggers on every table above except `evidence_requests` (its history is `evidence_request_events`).
Model estimates reuse `ana.explanation_runs` (an evaluation's `model_reference.id`). Reviews and request status
changes also enter the case event log and the audit trail through the investigations service (`record_event`); case
access checks go through the same service. Synthetic evaluation needs a case class fixed at case creation.

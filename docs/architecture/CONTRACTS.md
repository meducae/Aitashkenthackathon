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
| Investigation hypotheses (directive 07, revised after audit) | `server/src/xray/contracts/hypotheses.py` | `MarketEvent`, the versioned hypothesis registry, `HypothesisEvaluation` (two status dimensions), evidence graph, `EvidenceRequest`; section below. |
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

## Terminal workspace state (directive 11)

README decisions 61-62. One state for every workspace view, kept in the URL query so any state can be shared and
restored. Implemented by session web in `web/src/workspace/terminal/` (`useTerminalState()` returns the parsed state
and an `update(patch)`; `terminalHref(path)` builds a link that carries the state into another view). Keys are
reserved for the terminal; page-local keys (`tab`, `sort`, `q`, `offset`, `page`) stay page-local. A value that does
not parse is dropped silently. A view that cannot honour a key says so (for example a district chosen while the dataset
has regions only) and never substitutes a value.

| Key | Meaning | Value |
|---|---|---|
| `product_id` | Registry product | regulatory registry product id |
| `product_key` | Comparable product specification | observations product key |
| `region` | Region | SOATO region code |
| `district` | District | SOATO district code; setting it sets its region; setting a region clears it |
| `entity` | Enterprise | observations entity id |
| `owner` | Independent economic owner | owner id, only where ownership is verified |
| `range` | Observation interval | `1W`, `1M`, `3M`, `6M`, `1Y`, `ALL` |
| `from`, `to` | Explicit period | ISO dates; they override `range` |
| `dataset_id` | Data source | dataset id |
| `price_type` | Price type | as in observations |
| `market` | Market type | `exchange`, `retail` |
| `origin` | Data origin, one per analysis | `observed`, `synthetic`, `simulated` |
| `chart` | Active chart | `line`, `area`, `baseline`, `step`, `range` |
| `layer` | Active map layer | an id from atlas's layer registry |
| `frame` | Market replay frame | ISO date of a recorded observation |
| `event` | Selected event | `episode:<id>`, `signal:<key>` or `event:<id>` |
| `case` | Investigation | case id |
| `run` | Simulation run | run id |

Selections that change often (the replay frame while scrubbing) replace the history entry; selections the analyst makes
push one. Hover (a date under the crosshair, a region under the pointer) is shared in memory, never in the URL. Older
keys (`viloyat`, `tuman`, `product`, `mahsulot`, `dataset`, `episode`, `signal_key`, `eval=1` for `origin=synthetic`)
are rewritten to these keys by views that call `useTerminalState()`; the shell and toolbar only read them through
`useTerminalHref()`, so pages that have not migrated keep working. A repeated `product` is the UZEX matrix's own
multi-select and is left alone. A new selection resets `offset` and `page`; scrubbing does not.

## Investigation hypotheses (directive 07)

Drafted by session `hypotheses` (README decision 26), audited by xray-review and revised with the lead's decisions on
that audit. Capability matrix: `docs/architecture/HYPOTHESIS_CAPABILITY.md`. Endpoints, problem codes and rules are in
the module docstring of `contracts/hypotheses.py`; module `server/src/xray/modules/hypotheses` (registered in
`app_modules.py`, job kind `hypotheses.evaluate`).

- **MarketEvent** (directive field list, plus `price_class`, `mode`, `observation_coverage`, `geographic_market`
  with its definition): normalized from a stored signal (`origin: signal`; the server resolves the producing engine
  and maps the signal kind through registry data), a surveillance episode or an analyst interval; a simulation run
  as a source is not built (422 `event_origin_not_available`). The window and the baseline's lead are each at most
  366 days. The full source observation set is stored (`hyp.market_event_observations`) with its sha256; responses
  list at most 500 ids plus the count. An event without source observations is refused. `demo` (additive, decision
  53) marks an event on a demo dataset (`meta.dataset_demo`); its runs, evaluations and matrix rows carry it, and it
  is accepted only on a demo case (422 `demo_event_on_real_case`). When the series has several price types and the
  request names none, or names one the series lacks, the answer is 422 `price_type_required` with `price_types`: the
  eligible types, sorted and joined by ", " (the explanation service's form). The workspace offers them as choices.
- **Registry**: `HypothesisDefinitionOut` / `HypothesisVersionOut` are data
  (`modules/hypotheses/registry/definitions/*.json`, seeded with `content_sha256`; versions are insert-only, a changed
  definition needs a new version, a retirement is a recorded event). Each version names `method_id`, `method_version`
  (equal to the evaluator's code `METHOD_VERSION`, checked at seed), `methodology_version`, its requirements and the
  evidence request templates the planner uses.
- **HypothesisEvaluation**: `evaluation_status` (`NOT_APPLICABLE`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `EVALUATED`,
  `FAILED`) and `evidence_assessment` (`SUPPORTING_EVIDENCE`, `CONSISTENT_WITH_AVAILABLE_DATA`, `MIXED_EVIDENCE`,
  `CONTRADICTING_EVIDENCE`, `INCONCLUSIVE`), set only when `EVALUATED`; `gated_by` (H07 / H14) only with
  `NOT_EVALUATED` (validators on the evaluation and the matrix row, table checks). No probability, confidence or score:
  validators reject such terms in property names, metric names and labels, test labels and statistics, evidence values
  and titles. They match word tokens: ball and score as whole words, the ehtimol*, aybdor*, kartel*, probabilit*,
  likelihood*, guilt* and cartel* prefixes, and "ishonch" or "confidence" alone or as "ishonch darajasi/bali",
  "confidence level/score"; in Cyrillic, балл and its forms, the эҳтимол*/эхтимол*, вероятност*, картел* and айбдор*
  prefixes, and "ишонч" alone or as "ишонч даражаси". "ishonch oralig‘i" (ишонч оралиғи), "confidence interval",
  ishonchli*, ballon* and z_score are allowed. The canonical form is for hashing
  only: stored documents keep full values, and money in evidence values is a Decimal string. `benchmark_reference` is a
  typed `BenchmarkDefinition`. `result_sha256` covers the canonical result without ids and timestamps.
- **As-of and retrospective results**: a run pins its snapshot and reads only observations available by `as_of`
  (`xray.warehouse.asof.available_from`: stated lag from `meta.dataset_publication`, otherwise the end of the
  observation's period). Every reused method runs on that as-of view. `retrospective` and its reasons mark results that
  relied on the period-end fallback or a lower-bound lag, on a file retrieved after `as_of`, or on an analyst record
  entered after `as_of` (a record enters a recalculation at the parent's as_of only with that reason); each used file's sha256
  and retrieval date are stored with the run. Runs also store `code_version` and every evaluator and reused-service
  version; `stale` considers registry and method versions and records added or withdrawn since. A recalculation
  keeps each hypothesis's version unless `registry: "current"` (additive) asks for the active ones (trigger
  `registry_update`). Case reads (matrix, graph, missing evidence, actions, report, observed-expected) share one
  default: the latest run of the event, by default the case's latest event; `event_id` and `run_id` must agree.
- **ObservedExpected** (workspace region 2): the observed series with markers, the stored explanation's
  `ExpectedMovement` and, additive, `expected_path` (`ExpectedPathPoint`: the engine's per-period path in price units
  with its 95 % band); empty with a reason when the run has no explanation. Additive for PriceChart's primitives
  (directive 11, drafted for the lead's approval at merge):
  - disclosure: `dataset_id`, `period` (the window shown), `as_of` (the run's as-of: without a frame, everything
    shown is what was available by then) and `frame`;
  - `residual_path` (`ResidualPoint`: observed against expected in percent of expected, with the band in the same
    terms; a period without an observation is a gap);
  - `regions` (`ChartRegion`: baseline, event with its `source`, then one per other evidence period, each with its
    evidence ids and the hypotheses that used them);
  - `quality_markers` and `quality_markers_total` (`QualityMarker`: an excluded, limited or flagged observation by date
    with its findings and the reviewer's decision, never a price; at most 500, excluded first).
  - `?frame=` is a replay frame: the observations dated on or before it, as in surveillance's replay, with the
    event's run of the latest as-of on or before it. A named run with a later as-of is refused (422
    `invalid_frame`, extra `run_as_of`).
  - Dates: observations carry their obs_date (the period's first day), path and residual dates are the explanation
    grid's period starts, and markers and regions are calendar dates as the event defines them.
- **Market DNA by id** (directive 11, additive, no schema change): every run stores one run-context evidence item per
  listed enterprise, `shared_key` `dna:<entity_id>` (kind `analytic_result`, method `market_dna.parameter_set`): DNA's
  parameter set known by the event start (as the price explanation reads it), with `values.parameter_set_id` and
  `known_by`, `observation_period` = its estimation window and `open_ref` `{kind: "dna_profile", id}`; or
  `parameter_set_id: null` with DNA's reason (404 `dna_parameters_not_found`, 422, or a set of another data class) in
  `limitations_uz`. A later estimate never changes a stored run.
- **Counterfactual** (scenario 12): `CounterfactualSpec` is a prefilled `ScenarioSpecV1` stored with its sha256, with
  each prefilled value's source in `assumptions`. `CounterfactualComparison` reads simulation runs by id only, under
  `cases.edit` and `market.read`. A run is accepted only when all of these hold:
  - it matches an issued spec except for shock values;
  - its scenario carries no hidden evaluation mechanisms;
  - every compared run shares one parameter set, engine version and seed.

  Anything else is `counterfactual_spec_mismatch`. The observed path (`observed`) and every simulated path share one
  day axis from `base_date`, the event's baseline observation. Paths and fits are `simulation_output`, compared with
  the observed path and never mixed into it.
- **Evidence graph**: `EvidenceItem` (kind, epistemic type and data class coupled by a validator: an observation is
  observed_public, observed_authorized or aggregated_observations, an estimate over real data estimated_parameters; structured values,
  lineage, `shared_key`, `derived_from` ancestors) and `EvidenceRelationship` (`SUPPORTS`, `CONTRADICTS`,
  `CONSISTENT_WITH`, `REQUIRES`, `DEPENDS_ON`, `ALTERNATIVE_TO`, `DERIVED_FROM`, `UNRESOLVED`). An `EvidenceLink` is
  `independent` only when it shares no item and no `DERIVED_FROM` ancestor (model run, signal, driver series; the
  event's own observation set excepted, so statistics read only from the event series count as independent of each
  other: weaker agreement than across sources, review N8) with any other link, of the same hypothesis or another one (`dependent_via`
  names them); `shared_evidence` lists the common items.
- **EvidenceRequest**: the directive's nine fields, an ordinal `priority_rank` with its reason and components, as an
  append-only snapshot per run; only `review_status` (with its history) changes. Requests come only from unmet
  prerequisites and unresolved tests.
- **Analyst records**: typed rows (promotion, cost, ownership, location) referencing case attachment evidence created
  by `POST /cases/{id}/attachments` (hash computed by investigations), checked against the event's entities, product
  and period; who verified and when is stored; supersede and withdraw are recorded, never edits.
- **Counterfactual**: issued specs are stored with their sha256; compare takes simulation run ids only and loads
  paths and stored specs from `simulation.results.run_paths`.

Schema `hyp` (migration `0009_hypotheses`, down_revision `0008`), linked to cases by id. Cases are never deleted:
every `case_id` references `inv.cases` with ON DELETE RESTRICT. `inv.*` stays the investigations module's alone.

| Table | Key columns |
|---|---|
| `hyp.market_events` | id, case_id → inv.cases, event_type, mode, data_class, dataset_id, product_key, observation_start, observation_end, snapshot_id, observation_count, observation_set_sha256, event (jsonb MarketEvent), content_sha256, created_by, created_at |
| `hyp.market_event_observations` | (event_id, observation_id) pk, dataset_id |
| `hyp.hypothesis_definitions` | hypothesis_id (pk, `^H[0-9]{2}$`), family, created_at |
| `hyp.hypothesis_versions` | (hypothesis_id, version) pk, methodology_version, method_id, method_version, definition (jsonb), content_sha256, created_at |
| `hyp.hypothesis_version_retirements` | (hypothesis_id, version) pk, reason, created_at |
| `hyp.hypothesis_runs` | id, case_id, event_id → market_events, parent_run_id, trigger, mode, data_class, snapshot_id, as_of, retrospective, retrospective_reasons_uz (jsonb), source_files (jsonb: file id, sha256, retrieval date), registry_versions (jsonb), methodology_version, code_version, method_versions (jsonb), analyst_record_ids (jsonb), inherited_from (jsonb), status (succeeded/partial), job_id, created_by, created_at — inserted on completion |
| `hyp.hypothesis_evaluations` | id, run_id → runs, case_id, event_id, hypothesis_id, hypothesis_version, evaluation_status, evidence_assessment (check: set ⇔ EVALUATED), gated (check: gated ⇒ NOT_EVALUATED), method_id, method_version, data_class, retrospective, result (jsonb), result_sha256, created_at |
| `hyp.hypothesis_evidence` | id, case_id, run_id, kind, epistemic_type, data_class, title, body (jsonb), dataset_id, snapshot_id, period_start, period_end, method_id, method_version, shared_key, derived_from (jsonb), content_sha256, created_at |
| `hyp.evidence_relationships` | id, run_id, source_type, source_id, target_type, target_id, relationship (check), hypothesis_id, note, created_at |
| `hyp.evidence_requests` | id, case_id, event_id, request_key (unique per case), template_id, review_status (check), created_at, updated_at — the only mutable table (status only) |
| `hyp.evidence_request_snapshots` | (request_id, run_id) pk, priority_rank, priority_reason, priority_components (jsonb), current_availability, body (jsonb), created_at |
| `hyp.evidence_request_events` | id (bigserial), request_id, at, actor_id, from_status, to_status, note, record_id, run_id |
| `hyp.analyst_records` | id, case_id, event_id, title, data_class, hypothesis_ids (jsonb), request_id, attachment_evidence_id, document_sha256, records (jsonb), verified, verified_by, verified_at, supersedes, note, content_sha256, created_by, created_at |
| `hyp.analyst_record_events` | id (bigserial), record_id, kind (superseded/withdrawn), reason, by_record_id, actor_id, at |
| `hyp.hypothesis_reviews` | id, evaluation_id, case_id, kind, note, created_by, created_at |
| `hyp.counterfactual_specs` | id, evaluation_id, case_id, event_id, mechanism, spec (jsonb), spec_sha256, created_by, created_at |
| `hyp.counterfactual_comparisons` | id, evaluation_id, case_id, spec_ids (jsonb), run_ids (jsonb), body (jsonb), created_by, created_at (class `simulation_output`) |

Append-only triggers (`public.xray_reject_mutation()`, named `hyp_<table>_append_only`) on every table except
`evidence_requests`, whose status history is `evidence_request_events`. Model estimates reuse `ana.explanation_runs`
(an evaluation's `model_reference.id`). Reviews, request status changes, records and runs also enter the case event
log and the audit trail through `investigations.api.record_event` (types `hypothesis.*`); case access checks and
attachments go through `investigations.api`. Synthetic evaluation runs only in a case whose class was fixed at
creation (`inv.cases.data_class`, migration 0007).

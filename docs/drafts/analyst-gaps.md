# Draft: the analyst's rows for CONTRACTS.md and GAPS.md (round F1, owner xray-analyst)

A draft for the supervisor's single merge of every session's drafts (item 8 of the analyst's F1 list). Nothing here
edits a lead-owned file. Line numbers refer to platform/v1 `877b019`. Facts checked on 2026-12-03 at 23:00 against
`final/analyst`, or against the public demo where a live run is named; the live run is described in
`docs/presentation/evidence/analyst.md`.

## CONTRACTS.md, the table of shared contracts (lines 16–17)

Replace the two analyst rows with:

| Contract | File | What |
|---|---|---|
| Analyst blocks | `server/src/xray/contracts/blocks.py` | `blocks.v1`: 12 block types, server-side validation rules. `KeyMetricBlock.quality_notes` is filled by the server from the cited result's data-quality notes; the model never sends it (directive 11 §20). |
| Analyst API + SSE | `server/src/xray/contracts/analyst.py` | Sessions, turns, runs, results, export, status, suggestions; 7 SSE event types. Context (directive 11 §17): `GET /analyst/context` resolves an `AnalystContext` (a view's selection) into a `ResolvedContext` (labelled items, data class, `tool_args`); `TurnCreate.context` carries it with a question and the server resolves it before any model call. Decision 53: `StoredResult.demo` and `Suggestion.demo` mark a generated demo dataset («Namuna ma’lumot»). |

## GAPS.md, the status summary (lines 36–81)

| Line | Row as proposed |
|---|---|
| 36 | `\| 01.F9 \| partial \| AnalystContext resolved server-side before any model call, the context chip, openAnalyst() and OpenAnalystLink, mounted on the uzex.uz enterprise series page (/uzex, price movement) and the Market DNA unit page (/korxonalar, DNA profile). Next stage: the link from the map, rankings, events and simulation views. \| analyst \|` |
| 44 | `\| 03.DoD \| done \| Real tools, charts from stored results, evidence, persisted sessions, standard and deep modes, limits, audit. A live price question on the uzex.uz data passed on the public demo on 2026-12-03 at 13:51 (2 tools, 4 validated blocks, 25.1 s, $0.076). Open: the supervisor's visual acceptance. \| analyst \|` |
| 67 | `\| 08.GEN \| partial \| 12 validated block types. Next stage: the regional_map, price_episode, simulation_comparison, dna_profile and investigation_action blocks; a price band and price levels on the chart block (it draws through ResultChart, not PriceChart). \| analyst \|` |
| 81 | In the shared row, the analyst's part of "Missing" reads: "view links to the analyst from the map, rankings, events and simulation (the uzex.uz series and Market DNA views have it)". |

Line 43 (02.4, done) stays as it is.

## GAPS.md, the item table (lines 115–347)

| Line | Item | Status as proposed | Evidence to add |
|---|---|---|---|
| 115 | 11.AI | partial: the analyst opened in context from the uzex.uz series and the Market DNA unit page, typed blocks, Mezon docked in the header. Next stage: context from the map, rankings, events and simulation. | 90d160f, 0acd01f, 34220c9 |
| 162 | 09.AI | done: 21 read-only tools in the final (22 registered), 12 typed blocks and the adaptive canvas (layout by analysis type); optimised tool use (−16 % time, −19 % cost against the lead's baseline). | 90d160f |
| 173 | 09.WF-F | done: live runs on the public demo (2026-12-02; 2026-12-03 13:51 with 2 tools and 4 blocks). The server checks every number in a text block against the cited results (a consistency check, not verification); an answer has at most one follow-up block. | 0acd01f; `docs/presentation/evidence/analyst.md` |
| 192 | 08.S9 | done: layout by analysis type, the inspector, the strip of real tool steps with durations, the command bar (standard or deep). | — |
| 194 | 08.GEN | partial: 12 validated block types. Next stage: regional_map, price_episode, simulation_comparison, dna_profile and investigation_action, as additive contract changes. | — |
| 195 | 08.MAS | done: Mezon (xray-landing's component) docked in the analyst header; its state follows the run; hidden below 760 px. | 34220c9, 9f34fdb |
| 227 | 07.CLD | done: Claude integration with 22 registered read-only tools, each offered only where the snapshot holds its data and the user's permissions allow it; it never changes a state. In the final 21 are offered: `simulate_price_scenario` waits for the next stage with the one-month scenario (`NOT_IN_FINAL`). | `server/src/xray/modules/analyst/tools.py` (`all_tools`) |
| 284 | 01.F9 | partial: 21 read-only tools in the final (22 registered), SSE, server-side validation, the evidence panel, /ai-analyst, and context from the uzex.uz series and Market DNA views; live runs verified on the public demo (2026-12-03 13:51). Next stage: context from the map, rankings, events and simulation views. | 90d160f, 0acd01f |
| 312 | 01.AI | done: 21 read-only tools in the final (22 registered), limits and budgets, server-side block validation (a consistency check, not verification), audited exports; the live key is configured and live runs are verified. The platform runs without the key (`GET /analyst/status` reports `configured: false`, and no other page depends on the analyst). | `docs/presentation/evidence/analyst.md` §3 |
| 321 | 02.4 | done: /ai-analyst with the typed 12-block registry, the evidence panel and exports; the live model run was verified on the public demo (2026-12-03 13:51). | `docs/presentation/evidence/analyst.md` |
| 322 | 02.5 | done: real tool rows with durations and streamed, validated blocks; nothing is simulated. | — |
| 331 | 03.DoD | done on the analyst side: navigable feature, real tools, charts from results, evidence, persisted sessions, standard and deep modes, limits and audit; the live model run passed (2026-12-03 13:51). Open: the supervisor's visual acceptance. | `tests/analyst` (count from the F1 gate) |
| 347 | 04.9 | partial: tools over observations, uzex.uz monitoring, surveillance (episodes and signals), the regulatory registry, screening, explanation and decision history, Market DNA, local markets and simulation. Next stage: hypothesis tools (hypotheses are reached through cases, not through the analyst). | `all_tools` in `tools.py` |

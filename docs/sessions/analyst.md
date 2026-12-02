# Session `analyst`: the AI market analyst, stage G (directive 05 P1.7; directive 03; directive 02 §4)

Read `docs/sessions/_common.md` first. Then read:
- `docs/directives/03-claude-ai-market-analyst.md`, all of it;
- `docs/directives/02-motion-and-generative-analytics.md` §4;
- the decisions in `docs/directives/README.md`;
- `server/src/xray/contracts/{analyst,blocks,charts,results,tools,analytics}.py`;
- `server/src/xray/modules/analyst/**` (config, tool schema and provider exist).

The lead session is `competition-xrayai-d2`.

## You own

- `server/src/xray/modules/analyst/**` and `server/tests/analyst/**`.
- `web/src/features/analyst/**`, with the standalone route `/ai-analyst`.
- **Lead-owned; send changes to the lead:**
  - contracts (`contracts/analyst.py`, `blocks.py`, `tools.py`);
  - the `ai.*` database schema.
- **Known follow-ups you may request now:**
  - `ai.analysis_results` columns: dataset_label, provenance, table name, title, eligibility;
  - `ai.analyst_usage_daily.cache_write_tokens`;
  - the error categories "refusal" and "context window".

## Backend

- **Run loop:** tool use over the ToolSpec registry. Tools call the real analytics services through
  `resolve_service`.
  - Numbers are never invented: every number in a block cites a `result_id`.
- **SSE endpoint:** streams validated blocks (blocks.v1) and tool execution rows.
- **Sessions router:** create, list, get and delete your own sessions.
- **Block validation, server-side:**
  - charts reference result columns only;
  - every result carries its class label;
  - one block never mixes data classes.
- **Provider:** Anthropic through `modules/analyst/provider.py`. The key comes only from settings: the user fills in
  `ANTHROPIC_API_KEY` in `server/.env` at the end.
  - Every test uses recorded fixtures (`server/tests/analyst/fixtures`).
  - Live tests stay behind `XRAY_LIVE_TESTS=1`.
- **Budgets:** per-user daily usage (`ai.analyst_usage_daily`), a maximum number of tool calls per turn, and timeouts.
  Errors are problem+json, and tool calls are audited.

## Web /ai-analyst

- A typed component registry for the 12 components of 02 §4. It renders only validated blocks.
- Streamed rendering with tool execution rows.
- An evidence and sources panel: result ids, datasets, class badges and source links.
- Reduced motion is respected.
- Reuse `web/src/charts/**` (ResultChart and chart.v1) and `web/src/features/shared/**` read-only.
- **Tests:** use recorded SSE streams. The real-stack check uses a recorded provider, so it needs no key.

## Done

The recorded-fixture tests and the full checks pass (see `_common.md`, Commits). Then message the lead. The live
check waits for the user's key at the end.

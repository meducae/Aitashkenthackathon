# Evidence: the AI analyst (directive 12 §17; owner xray-analyst)

Read-only, 2026-12-03 ~14:40. Live facts come from the public deployment (https://xray.86-106-181-114.sslip.io) through
the judge persona «Tahlilchi (hakam)», on snapshot `snp_20261203T082107_8e42ed`. Code references are on
`session/analyst` `abf09b0`. The query below was asked once on the live server at 13:51 (Tashkent) for the §17 check;
no run was created for this file. Times are Tashkent (UTC+5); the run record stores UTC.

## 1. In one line

Claude orchestrates the platform's own read-only analytical services and lays their stored results out as typed,
validated blocks. It computes nothing: every number on screen comes from a stored service result, and every number in
its text is checked by the server against the results it cites.

## 2. The verified short query (live)

- Question: «uzex.uz haftalik birja kotirovkasida shakar (TS-2) narxi 2026-10-05 – 2026-11-16 davrda qanday o‘zgardi?»
- Session `01a23b1a-720a-79f6-9282-16b6c0d3d7fe`, run `01a23b1a-73a9-76f5-b287-c1789c348264`, standard mode,
  `claude-sonnet-5-5`, status `succeeded` (`GET /api/v1/analyst/runs/01a23b1a-73a9-76f5-b287-c1789c348264`).
- Timing: started 13:51:59.0, first block 13:52:21.3 (22.2 s), finished 13:52:24.1 (25.1 s in all).
- Tokens: 10 input, 1,468 output, 55,023 read from the prompt cache, 22,319 written to it; estimated cost $0.076
  (`usage.estimated_cost_usd` of the run record).

Tool executions (`GET /api/v1/analyst/runs/<run>/export?format=json`, `tool_calls`):

| # | Tool | Arguments | Service it calls | Time | Returned |
|---|---|---|---|---|---|
| 1 | `list_available_datasets` | `query: "shakar"` | `observations.service.datasets` (`server/src/xray/modules/analyst/tools.py:350`) | 301 ms | the catalogue by class: observed_public 2 datasets (1 sugar key), aggregated_observations 2 (2 sugar keys), synthetic_evaluation 1 (4 keys) |
| 2 | `get_observed_price_series` | `dataset_id: uzex_weekly_quotes`, `product_key: sugar~ee79ebe7`, `price_type: exchange_quote`, `date_from: 2026-10-05`, `date_to: 2026-11-16` | `observations.service.series` (`tools.py:506`), the same function the observations API serves (`server/src/xray/modules/observations/router.py:47`) | 42 ms | result `01a23b1a-ae9c-71b9-9a3d-f4f2b8ebc2ba`: 7 weekly periods, 4 with an observation |

The returned series (stored result `01a23b1a-ae9c-71b9-9a3d-f4f2b8ebc2ba`, class observed_public, source
`uzex_weekly_quotes`, table `obs.price_observations`, four observation ids listed in its source reference):

| Week | Value | Observations |
|---|---|---|
| 2026-10-05 | — | 0 |
| 2026-10-12 | — | 0 |
| 2026-10-19 | 11,895,000 | 1 |
| 2026-10-26 | — | 0 |
| 2026-11-02 | 11,920,000 | 1 |
| 2026-11-09 | 11,920,000 | 1 |
| 2026-11-16 | 11,920,000 | 1 |

The answer, four validated blocks:
- summary: «uzex.uz haftalik kotirovkasida shakar (TS-2) narxi deyarli o‘zgarmadi: birinchi kuzatuv (2026-10-19)
  11 895 000, oxirgisi (2026-11-16) 11 920 000. Bu taxminan 0,2 % ga oshish. 7 haftadan faqat 4 tasida kuzatuv bor.»
- chart: a weekly line of the stored result (the descriptor holds column names only; the server fills units, sources
  and quality notes; recorded gaps stay gaps).
- evidence: the source `uzex_weekly_quotes` (Kuzatilgan · ochiq manba), its observation ids and period.
- limitation: three October weeks have no observation, one entity per period, the source gives no unit and does not
  say whether a quote is an offer or a deal, and this is an exchange (wholesale) quote, not a retail price.

How the numbers were checked (`server/src/xray/modules/analyst/validation.py:128`, `check_text`; the note is in every
export): 11 895 000 is `column.value.first` and 11 920 000 `column.value.last` of the cited result; 7 and 4 are
`facts.periods` and `facts.periods_with_data`; 0,2 % is the ratio of the two cited values (11,920,000 / 11,895,000 − 1
= 0.21 %), accepted only with a direction word that matches its sign («oshish»). A number that is not in the cited
results is rejected and the block is never shown.

The result's own data-quality limitations, shown beside it: the source does not state the price unit (none is
assumed); product-level value is the median of each entity's period median; a published quote may be an offer or a
deal.

## 3. How the engines stay independent of Claude (verified how)

Verified on the code with these commands (run from `server/`):

```sh
grep -rln "import anthropic\|from anthropic" src/xray
grep -rln "xray.modules.analyst" src/xray --include="*.py" | grep -v src/xray/modules/analyst/
```

- Only one file imports the Anthropic SDK: `server/src/xray/modules/analyst/provider.py`.
- No analytical engine imports the analyst. Outside the analyst, `xray.modules.analyst` is imported in two places
  only, neither of which calls a model: `server/src/xray/app.py:33` (the production configuration check at startup)
  and `server/src/xray/modules/investigations/evidence.py:37` (`load_results`: a case may cite a stored analyst result,
  read from its stored row). The engines are observations, screening, surveillance, market_dna, explanation,
  simulation, hypotheses, intl, retail, fiscal and regulatory.
- The analyst reaches the engines only through its tool registry (`tools.py`), read-only, calling the same service
  functions the pages call (the series above: `tools.py:506` and `observations/router.py:47`).
- The model never puts a number into the product: key-metric values are resolved by the server from a reference path
  (`validation.py:294`, `_key_metric`), charts draw stored results, text numbers pass the number check, and units and
  data-quality notes beside a headline number are filled by the server (directive 11 §20).
- Without a key the product still runs: `GET /api/v1/analyst/status` reports `configured: false` and the analyst page
  says so; no other page depends on it. Live status now: `configured: true`, standard `claude-sonnet-5-5`, deep
  `claude-opus-5-5`.
- Tests: every non-live analyst test replaces the provider with `_NoNetwork`
  (`server/tests/analyst/conftest.py:57`), so any model call fails the test. The engines' own suites never use the
  model client; the one engine test that touches the analyst (`server/tests/investigations/test_case_contract_v5.py:14`)
  only stores a result for a case to cite.

## 4. The labelled fallback for the demo

1. The stored live run (primary). As «Tahlilchi (hakam)», open
   https://xray.86-106-181-114.sslip.io/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe. It is read from stored
   results: no model call and no cost. It shows the question, the four blocks, and the evidence panel with sources and
   JSON/CSV/HTML exports; the session list dates it 03.12.2026 13:51. Label it in the demo guide as «oldingi tahlil,
   13:51, saqlangan natija».
2. The server's own export of that run, offline: `docs/presentation/evidence/analyst-run-01a23b1a.html` (9 KB) and
   `analyst-run-01a23b1a.json` (39 KB), from `GET /api/v1/analyst/runs/01a23b1a-73a9-76f5-b287-c1789c348264/export`.
   They carry the question, model, blocks, results with classes and sources, the tool calls and the number-check note.
   No user data is in them.
3. Recorded-model mode, local only: `XRAY_ANALYST_REPLAY_DIR=tests/analyst/fixtures/real_stack` replays recorded model
   replies while the tools, results and checks run for real. The page labels it «Yozib olingan javoblar rejimi». The
   server refuses this mode at production startup (`server/tests/analyst/test_analyst_validation.py:518`), so it never
   runs on the public server.

## 5. Done, and not done

Deployed (FINAL `0295bae`):
- the analysis canvas: layout by analysis type, the strip of real tool steps with durations, the inspector, the
  evidence panel, exports, persisted sessions, standard and deep modes;
- 12 typed block types, every one validated by the server (one data class per block; demo results never beside real
  ones);
- contextual asking: a view's selection resolved by the server before any model call (`AnalystContext`);
- §20: a headline number carries its result's unit and data-quality notes; demo data labelled «Namuna maʼlumot»;
- Mezon in the header; market colours on key metrics.

In the server round of ~14:45 (post-freeze, approved by the user):
- `0acd01f`: the dataset catalogue no longer ends as a tool error for a class the snapshot lacks; a repeated block is
  shown once and an answer has one follow-up block; «AI tahlilchidan so‘rash» on the uzex enterprise series page and
  the Market DNA unit page;
- `abf09b0`: the prompt names the organizer's sample «namuna ma’lumot» and forbids «to‘qima», «to‘qilgan», «soxta»,
  «uydirma».

Not done:
- the new block types (regional map, price episode, simulation comparison, DNA profile, investigation action);
- a price band and price levels on the chart block; the chart block still draws through ECharts (`ResultChart`), not
  the new PriceChart;
- the «ask the analyst» link in the map, rankings, events and simulation views.

## 6. Screenshot states worth capturing (phase B)

1. Start: /kirish → «Tahlilchi (hakam)» → «AI tahlilchi» in the menu (/ai-analyst): the suggested questions built
   from the snapshot (a uzex.uz sugar question among them) and Mezon in the header.
2. The verified answer: /ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe: the summary, the weekly chart with its gaps,
   the limitation, and on the right the evidence panel with «Kuzatilgan · ochiq manba» and the exports.
3. The inspector: the inspect icon on the chart block opens the stored result (rows, source, method, quality).
4. Optional live run (about $0.08 and 25–35 s): ask the same question; the tool steps appear live with their
   durations before the blocks.
5. After the ~14:45 round: an uzex enterprise series page → «AI tahlilchidan so‘rash» → the analyst opens with the
   selection chip and its suggested questions.

## 7. Risks and limitations a juror could raise

- Wording varies between live runs; the tool path and the checked numbers do not.
- A live question takes 25–35 s and costs about $0.07–0.08 in standard mode (two measured runs today: $0.0735 at
  13:11 and $0.0760 at 13:51).
- The number check is a consistency check, not proof: it shows a number exists in the cited results, not which seller
  or period it describes (the export says so).
- The data behind the example is thin: 4 of 7 weeks, one entity per week, no stated unit, offer or deal unknown, and
  a wholesale exchange quote, not a retail price.
- An earlier live run (13:11, before uzex reached the snapshot) refused correctly but called the organizer's sample
  «to‘qilgan». Its owner persona deleted it (soft delete) and the prompt was fixed in `abf09b0`.
- «Is it just a chatbot?» No: it cannot compute, cannot reach data outside its read-only tools, and cannot write a
  number the results do not hold; blocks are typed and validated, and the engines run without it.

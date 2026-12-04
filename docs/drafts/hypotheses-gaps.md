# Hypotheses: GAPS.md rows and CONTRACTS.md text (draft for the supervisor's docs merge)

This is a draft by xray-hypotheses for the final round (PRODUCT.md, P4). It is based on platform/v1 `877b019` plus the
commits on `final/hypotheses`. The supervisor merges it into `docs/directives/GAPS.md` and
`docs/architecture/CONTRACTS.md`; this session does not edit those files.

Evidence paths are relative to `server/src/xray/`, except those starting with `server/tests/` or `docs/`. «Live» means
the live demo at https://xray.86-106-181-114.sslip.io, read on 2026-12-03. The live numbers and run ids are in
`docs/presentation/evidence/hypotheses.md`.

## 1. GAPS.md, section «07: Investigation Hypothesis Engine»: replacement rows

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 07.H01 | H01 Common wholesale cost shock | done; retail markets only | xray-hypotheses | `modules/hypotheses/evaluators/explained.py` (`evaluate_factor`, method `explanation.wholesale_pass_through`, wholesale coverage guard); `server/tests/hypotheses/test_hypothesis_scenarios.py` |
| 07.H02 | H02 Exchange rate transmission | done | xray-hypotheses | `evaluators/explained.py` (`explanation.exchange_rate_pass_through`); live: TK-2026-0003 |
| 07.H03 | H03 General inflationary pressure | done: INSUFFICIENT_DATA until the official CPI is loaded (decision 19) | xray-hypotheses | `evaluators/explained.py` (`explanation.inflation`) |
| 07.H04 | H04 Supply reduction or disruption | done on exchange quantities (INCONCLUSIVE when only the sold quantity is known); retail availability is a next stage, 07.H04R | xray-hypotheses | `evaluators/market.py` (`supply`) |
| 07.H05 | H05 Seasonal demand change | done (needs two full years) | xray-hypotheses | `evaluators/explained.py` (`explanation.seasonal_profile`) |
| 07.H06 | H06 Promotion expiration or commercial adjustment | done on analyst-entered receipts (decision 20); retail promotions are a next stage, 07.H06R | xray-hypotheses | `evaluators/records.py` (`promotion`) |
| 07.H07 | H07 Product composition or package change | done; a gate for H01, H02, H05, H10 and H11 | xray-hypotheses | `evaluators/quality.py` (`comparability`); `server/tests/hypotheses/test_hypotheses_contract.py` (`test_gated_hypothesis_is_not_evaluated`) |
| 07.H08 | H08 Centralized chain pricing | done | xray-hypotheses | `evaluators/structure.py` (`chain_pricing`) |
| 07.H09 | H09 Local competitive structure | done: needs authorized locations; a district is not a market (decision 22) | xray-hypotheses | `evaluators/records.py` (`local_competition`) |
| 07.H10 | H10 Price leadership and competitive response | done; gated by H07 and H14 | xray-hypotheses | `evaluators/structure.py` (`leadership`) |
| 07.H11 | H11 Unusual residual synchronization | done; needs verified independent owners; gated by H07 and H14 | xray-hypotheses | `evaluators/structure.py` (`residual_sync`) |
| 07.H12 | H12 Enterprise-specific cost or pricing policy change | done: INSUFFICIENT_DATA with exact evidence requests until documented costs are entered | xray-hypotheses | `evaluators/records.py` (`documented_cost`) |
| 07.H13 | H13 Auction mechanism and demand pressure | done (premium against median + 3 MAD) | xray-hypotheses | `evaluators/market.py` (`auction_premium`); live: TK-2026-0003, supported on 26.06.2026 and contradicted on 28.05 – 01.06.2026 |
| 07.H14 | H14 Data integrity or observation error | done; a gate for H10 and H11; refinements are a next stage, 07.H14b | xray-hypotheses | `evaluators/quality.py` (`integrity`) |
| 07.EVT | Market event normalization (`MarketEvent` contract) | done | xray-hypotheses (contracts: lead) | `modules/hypotheses/events.py`, `sources.py`; `POST /market-events/normalize`, `POST`/`GET /cases/{id}/market-events` |
| 07.REG | Versioned hypothesis registry | done: versions insert-only, seeded with content sha256 | xray-hypotheses | `modules/hypotheses/registry/definitions/H01.json` … `H14.json`; `GET /hypotheses/registry`; `server/tests/hypotheses/test_hypothesis_registry.py` |
| 07.MTH | Analytical methodology | done: reuses the price explanation with its out-of-sample comparison, the attribution rule and the 95 % interval | xray-hypotheses (contracts: lead) | `modules/explanation/engine.py:383` (attribution rule); `docs/architecture/HYPOTHESIS_CAPABILITY.md` |
| 07.PRT | Evaluation protocol and result contract | done: two status dimensions, no probability, confidence or score; as-of on a pinned snapshot | xray-hypotheses (contracts: lead) | `contracts/hypotheses.py:482-489`, `:133-142`; `server/tests/hypotheses/test_hypotheses_contract.py` |
| 07.GRF | Evidence graph (relational, PostgreSQL) | done | xray-hypotheses (contracts: lead) | schema `hyp` (migrations `0009_hypotheses`, `0010_hypotheses_runs`); `GET /cases/{id}/evidence-graph` |
| 07.ACT | Investigation action engine (evidence requests) | done | xray-hypotheses (contracts: lead) | `modules/hypotheses/planner.py`; `GET /cases/{id}/missing-evidence`, `/recommended-actions`; request and evaluation reviews |
| 07.API | Backend architecture, data model and API contract | done | xray-hypotheses (contracts: lead) | `modules/hypotheses/router.py` (24 routes); `server/tests/hypotheses/` (161 tests on `final/hypotheses`) |

New rows: next stages, not built.

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 07.H14b | H14 1.1.0: several deals by one seller on one day are normal on exchange data and should not count as conflicting prices; registry quality findings name the deal and should be matched by deal id | next stage | xray-hypotheses | `evaluators/quality.py:217-219`; it gates H10 and H11 in the live sugar case |
| 07.REGC | Registry copy: six registry texts cite README decisions (H03 ×2, H04, H06, H09, H13). The fix needs registry version 1.0.1, which marks existing runs stale | next stage | xray-hypotheses | `modules/hypotheses/registry/definitions/*.json` |
| 07.H04R | H04 and H06 on retail availability and promotions (fiscal's retail contract: `retail.listings`; UNKNOWN and COLLECTION_FAILED are gaps, never stockouts) | next stage | xray-hypotheses, xray-fiscal | `GET /retail/availability`, `/retail/promotions` |
| 07.H06R | H06's statsmodels SingularMatrixWarning (rank-deficient design) on the test world; a rank check would change H06's output | next stage | xray-hypotheses | `server/tests/hypotheses`: 3 of the 4 warnings |
| 07.MREF | `ModelReference.fit_window.start` is the event's baseline start, not the training start; the workspace shows `training_rows` instead. Exact once the explanation stores its training start | next stage | xray-hypotheses, xray-dna | `evaluators/explained.py:185` |
| 07.SEED | A CLI for the hypothesis demo seed (today an operator script calls `hypotheses.demo.seed_demo`) | next stage | xray-hypotheses | `modules/hypotheses/demo.py` |

## 2. GAPS.md, other sections: replacement rows

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 09.HYP | Hypothesis engine as the operational core | done: live on the demo (TK-2026-0001 … 0003) | xray-hypotheses, xray-hypweb | `docs/presentation/evidence/hypotheses.md` |
| 11.INV | Investigation from market observations with a linked chart and evidence inspector | hypotheses part done: observed against expected with chart primitives, quality markers and replay frames (`?frame=`). The per-event inspector endpoint is a next stage | xray-surveillance (case canvas, episode context), xray-hypotheses, xray-hypweb | `GET /cases/{id}/market-events/{event_id}/observed-expected`; `server/tests/hypotheses/test_hypotheses_api.py` |
| 11.LKP | Event lookup by signal or episode (`GET /market-events?signal_id=\|episode_id=`) | next stage | xray-hypotheses | |
| 17.HYP | A read-only hypotheses API for the AI analyst, with case access enforced | next stage | xray-hypotheses, xray-analyst | |
| 09.WF-B | Workflow B: UZEX investigation on real data | not started for hypotheses: no case on observed data; the open uzex.uz window has no sugar trades, and the demo cases use the labelled organizer sample | xray-data, xray-surveillance, xray-hypotheses, xray-hypweb | README decision 47 |

## 3. CONTRACTS.md, section «Investigation hypotheses (directive 07)»: proposed text

Change the schema sentence (now at `docs/architecture/CONTRACTS.md:227`) to:

> Schema `hyp` (migrations `0009_hypotheses` and `0010_hypotheses_runs`), linked to cases by id. Cases are never
> deleted: …

Add after the **Market DNA by id** bullet:

> - **Model reference**: `ModelReference.fit_window` runs from the event's baseline start to the model's training end
>   (the base period). It is not the training window: the training length is the explanation's
>   `diagnostics.training_rows`, which the workspace shows. A stored training start would make the start exact (next
>   stage).
> - **Copy rule** (final round): every reason, limitation and request text an analyst reads is plain Uzbek. It names
>   labels, not codes (for example «Birja bozori uchun qo‘llanmaydi (faqat chakana).»), and no README decision or API
>   path. The registry definition texts are versioned and keep their wording until the next registry version.

# Implementation state (directive 09 §4, README decision 45)

Each row is graded by execution, never by documentation: the evidence column names the command or request that proved
it. This first matrix was executed by the review session on its own stack at `platform/v1` 21b9806 (2026-12-03).
Changes since then, each to be re-executed before its row changes: `/hududlar` fixed (round 4, 20ef92e: the
district request carries no price type); the hypotheses engine merged (round 4, d4caa2c) and migration 0009; the
product-key spacing fix (D1, 4e706b7); fiscal F1-F4 (82385b3).

---

# Directive 09 §4 implementation matrix: platform/v1 21b9806, by execution

Where: my throwaway stack (database xray_review_d09, API on :8750, worker), the 65 shared raw files re-ingested and the organizer registry read in place; snapshot built there. Raw data: matrix/sweep.json, sweep.log and exec2.py next to this file; sec18/ for security. Statuses:
- **VW**: VERIFIED_WORKING;
- **PI**: PARTIALLY_IMPLEMENTED;
- **BR**: BROKEN;
- **MI**: MISSING;
- **EP**: EXTERNAL_PREREQUISITE.

"Not executed" means graded from code only, and says so.

## §5 Data foundation
| capability | st | evidence |
|---|---|---|
| Six provenance classes kept apart | VW | analysis/benchmarks refuses: "matched references are in another data class" (66 matched, 0 compared). Attachments must declare data_class. The registry is labelled synthetic_evaluation on every response context. |
| Source registry | VW | `xray sources list`: 12 sources, each with class, mode, status and last run. |
| Immutable raw storage, sha256 | VW | Object store keyed by sha. `xray verify` 4/4 on the shared store. Re-ingest of the 65 copied files by sha: 65/65. |
| Snapshots / dataset versioning | VW | `snapshot build --wait`: 39 s, 615 MB RSS, 990 685 prices and 500 000 deals. List and promote work. Every response carries snapshot_id. |
| Schema validation, quarantine | VW | /sources/quarantine on the registry: 100 rows with rule ids. /sources/datasets/{id}/quality: 200. |
| Lineage / reproducibility | VW | Raw-file recompute through `xray verify`. /sources/lineage exists. |
| Freshness | VW | /sources/freshness: 12 rows. |
| Product normalization | PI | product_key = id + spec + unit hash. Conservative NAME_RULES. The xray-data D1 spacing fold is still pending. |
| Enterprise resolution / dedup | PI | entity_key folds legal forms and script; the newest file wins per key. No cross-source resolution was exercised. |
| Incremental ingestion | PI | Not executed. The snapshot build is a full rebuild (39 s). |

## §6 Retail market data intelligence
| capability | st | evidence |
|---|---|---|
| Retail shelf price source | EP | analysis/retail-synchronization returns eligible=false: no daily retail_shelf prices in any dataset. price_observation_csv (observed_authorized) has 0 files. |
| Scheduled collection, retry/backoff, schema-change detection | PI | `sources refresh` exists. allow_network is False in dev, so not executed. Backoff and schema-change code is present (3 files each). |
| Field set: GTIN, promo price, availability status | PI / MI | gtin: 10 server files. promotional_price: 1. availability_status: 0. |
| Match relationship types (EXACT_PRODUCT_MATCH…UNRESOLVED_MATCH) | MI | 0 occurrences in server and web. |
| Availability states, promotion and substitute analysis | MI | 0 occurrences; no data. |
| Comparability: currency, wholesale vs retail, VAT | PI | USD factor (usd_uzs: 3 rows) and wholesale labelling are enforced. VAT treatment not found. |

## §7 UZEX surveillance
| capability | st | evidence |
|---|---|---|
| Daily history, consecutive increases, cumulative growth | VW | surveillance.run succeeded. price-episodes: 50/page, 30 ms warm. signals: 50/page. |
| Enterprise × product matrix | VW | /surveillance/uzex/matrix: 710 ms cold, 20 ms warm, **590 KB** per page (optimization target). |
| Structural changes | VW | analysis/structural-changes (PELT): 132 rows. |
| Starting vs executed prices | VW | Two price types (executed and initial_offered). decision-history: 200, 74 ms, 224 KB for one unit. |
| Repeated parallel movements / synchronization | VW | Honest eligibility reasons when nothing qualifies. All products together: **3.7–5.0 s per call, recomputed every call** (target). |
| Market benchmarks | PI | Works, but the registry has no same-class reference, so it compares 0 there (correct refusal). |
| Offered supply / volume monitoring | PI | 500 000 supply observations loaded. No supply rule was exercised. |
| Evidence-backed alerts | VW | Signals freeze as case evidence (signal_snapshot). |

## §8 Market DNA
| capability | st | evidence |
|---|---|---|
| Decision history | VW | 74 ms per unit. Parity with the reference movements() checked earlier (probe_dna_history_parity). |
| Profile estimation | VW (slow) | Async job (202) through the API. In-process: **6.6–9.3 s** for one narxstat product and 3.1 s for one registry product (target). |
| FX sensitivity, pass-through, lag, asymmetry | PI | Code present. Not executed in this round. |
| Promotion behaviour, availability patterns, local competitor response | MI | No data or code. |

## §9 Hypothesis engine
| capability | st | evidence |
|---|---|---|
| Contract, H01–H14 registry, epistemic states | PI | Merged in e14a568. The engine (d4caa2c) and the N10/N11 fixes (c32f0fc) are in the round-4 gate, not on platform/v1. Re-grade after the merge. |

## §10 Explanation / counterfactual
| capability | st | evidence |
|---|---|---|
| Observed / expected / residual decomposition | VW | POST /price-explanations, narxstat sugar, 2 weeks: 200 in 72 ms. Returns observed_change_pct, expected, residual, prediction_interval, decomposition_valid and factors. |
| Distributed lag / panel models | PI | Not executed. |
| Price scenario | PI | Accepts only range_min, range_max and retail_shelf, so narxstat average_market gets 422 by design. |

## §11 Local market
| capability | st | evidence |
|---|---|---|
| Republic, region, district | VW | /geographic-markets: 206 markets. District observations: 200 (47 KB). MapLibre DistrictMap. |
| /hududlar on 21b9806 | BR | The UI sends price_type=average_market; geographic observations returns 422 unknown_price_type (reproduced). Fixed in round 4. |
| Mahalla level, store catchments | MI / EP | No data. |

## §12 Digital twin
| capability | st | evidence |
|---|---|---|
| Baseline and scenario runs | VW | Scenario created, run succeeded (0.49 s, 1 replicate), results readable. Cancel is owner-only. |
| Shocks | PI | Supported: usd_uzs, inflation, wholesale, offered_supply, import_cost, fuel, tax_tariff, seasonal/local demand, competitor entry/exit, pricing_behavior. **Missing:** promotion, availability-change and substitution shocks. |
| Controlled synthetic events for detector validation | PI | /detector-evaluations and /calibration/runs work. 0 rows on a fresh stack; not executed. |

## §13 Unified investigation canvas
| capability | st | evidence |
|---|---|---|
| One canvas with event, product, entity, market, DNA, hypotheses, evidence and simulation | PI | /tekshiruvlar/:caseId (evidence, notes, reports) and /gipotezalar exist. No single canvas holds all §13 elements. Directive 08 work. |

## §14 Claude AI analyst
| capability | st | evidence |
|---|---|---|
| Live analyst | EP | /analyst/status: configured=false, missing ANTHROPIC_API_KEY. |
| Session ownership | VW | Sessions are owner-scoped: 404 to other users. |
| Prompt-injection protection, tool restrictions | not verified | Needs a live key. |

## §15–16 UI/UX, motion
| capability | st | evidence |
|---|---|---|
| Directive 08 redesign | PI | In progress. |
| Mascot | MI | 0 occurrences. |
| Real map | VW | MapLibre. |
| three.js | VW | Present (intro only). |
| Responsiveness | PI | /manbalar overflows at 390 (lead's capture). The public pages are clean at 1440/768/390 (mine). |

## §17 Performance
| capability | st | evidence |
|---|---|---|
| Before-baseline | VW | BASELINE.md. |
| Targets | — | LCP 5.5 s on slow 4G; DNA estimate 6.6–9.3 s; synchronization and parallel movements 3.7–5 s uncached; uzex matrix 590 KB per page; /public/highlights 168 KB; map chunk 1.09 MB plus a 557 KB worker. |
| Version-aware caching | MI | Identical analysis calls cost the same every time. |

## §18 Security
| capability | st | evidence |
|---|---|---|
| Server-side authorization | VW | 154 routes × 7 principals match the declared permissions. |
| Resource-level permissions | PI | R1: an observer member can edit (medium). R2: a non-member reviewer can edit (low). |
| Cross-user isolation | VW | Case outsiders get 404 everywhere, including evidence id-swaps. AI sessions are owner-scoped. R3: job metadata is visible (low). |
| Audit log | PI | /admin/audit and its verify return 200. In-handler denials are not recorded (lead: next round). |
| Fiscal privacy | PI | F1–F4 are fixed on session/fiscal (82385b3), not on platform/v1. |
| Report export CSP | VW | default-src 'none'. |
| /metrics | VW | Internal only (Caddy does not forward it). |

## §19 Duplication
| capability | st | evidence |
|---|---|---|
| Synchronization logic, three implementations | PI | screening/signals grouping, analysis/synchronization with parallel-movements, and analysis/retail-synchronization. Check for one shared core before optimising. |
| Legacy routes | VW | /bozor, /tahlil, /signallar, /mahsulot and /sotuvchi all redirect. |
| Hard-coded public numbers | VW | Recomputed from raw: 4/4. |

## Minor
- `seed-rules` prints "-10 new" (routed to surveillance).

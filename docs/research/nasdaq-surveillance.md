# Nasdaq Market Surveillance: what it offers and what we take (directive 09 §3)

Session xray-surveillance, 2026-12-03. Scope: official Nasdaq pages and public material only; no demo access, no
documentation behind a login.

**How this was read.**
- Direct fetches of nasdaq.com timed out from this environment on every page (six URLs, two attempts each).
- The statements below therefore come from the search index's extracts of those official pages. They are quoted or
  closely paraphrased, with the URL beside each one.
- Every Nasdaq statement here is a **vendor marketing claim**: we have not seen the product, and nothing here says
  how it works inside.
- Re-read the pages directly before quoting them to judges.

## 1. What Nasdaq says the products do

| Feature | Nasdaq's description (vendor claim) | Source |
|---|---|---|
| Investigation Canvas | "an intuitive, visual workspace populated with Evidence Cards" | [Market Surveillance](https://www.nasdaq.com/products/fintech/surveillance/market-surveillance) |
| Evidence Cards | summarise key insights "using AI, pulling together internal data, historical behavior, external references", while "contextualizing the anomalies visually" | [Market Surveillance](https://www.nasdaq.com/products/fintech/market-surveillance) |
| Replay | "the ability to rebuild the entire order book over any given timeframe", down to individual orders and trades | [Nasdaq Market Surveillance](https://www.nasdaq.com/solutions/fintech/nasdaq-market-surveillance) |
| Spread View and Depth View | Spread View: "participant activity trade-by-trade across venues with complete market context". Depth View: "order flow patterns within the broader market structure" | [Crypto Surveillance](https://www.nasdaq.com/solutions/fintech/nasdaq-crypto-surveillance) |
| Entity View (Trade Surveillance) | "track a participant's complete trading footprint across all markets and products" | [Trade Surveillance features](https://www.nasdaq.com/solutions/fintech/nasdaq-trade-surveillance/features) |
| Alerts | 70+ pre-configured alerts; users can tailor alerting algorithms for ad hoc alerts | [Market Surveillance FAQ](https://www.nasdaq.com/solutions/fintech/nasdaq-market-surveillance/faqs) |
| Alert calibration | "alert calibration tools to fine-tune parameters", listed under visualisation and alerting | [Nasdaq Market Surveillance](https://www.nasdaq.com/solutions/fintech/nasdaq-market-surveillance) |
| Calibration CoPilot (Trade Surveillance) | learns from alert dispositions and recommends optimised parameter settings, "with full explainability and validation before anything goes live" | [Nasdaq Surveillance](https://www.nasdaq.com/products/fintech/surveillance) |
| Workbench (Trade Surveillance) | "consolidates all alert data, context, and evidence into a single, intuitive workspace", with alert queueing, case management, escalation, audit trails and regulatory reporting | [Trade Surveillance](https://www.nasdaq.com/solutions/fintech/nasdaq-trade-surveillance) |
| Investigation CoPilot | surfaces market-moving news when risk is detected and rates its relevance | [Nasdaq Surveillance](https://www.nasdaq.com/products/fintech/surveillance) |
| Alert scoring (Nordic case study) | SMARTS scores incoming alerts by how likely an analyst is to act on them, trained on past analyst handling | [Nordics case study (PDF)](https://www.nasdaq.com/docs/1836-17%20Nordics%20Surveillance%20Case%20Study[1][1].pdf) |

Background that matters for us:
- **Parameters a regulator called too narrow.** A Nasdaq Stock Market disciplinary action found a firm's surveillance
  parameters "too narrow to identify potentially manipulative wash trading". It also found the firm took no reasonable
  steps to check that the parameters were reasonable.
  Source: [AWC, 2024-08-28 (PDF)](https://www.nasdaq.com/docs/2024/08/30/DisciplinaryActions_NQ_Merrill-Lynch_Pierce_Fenner_Smith_BofA-Securities_08.28.24.pdf).
- **Nasdaq Market Replay is a different product.** It is a data product that replays the public order book. It is not
  the surveillance Replay feature.
  Source: [Nasdaq Market Replay](https://www.nasdaq.com/products/data/equities/market-replay).

## 2. What is different about our data

- **Nasdaq replays orders; we have observed prices.** Nasdaq reconstructs order books from full market data. We hold
  prices observed per seller, product and day:
  - real data only from public open-window sources the collector fills (decision 47);
  - the organizer registry, which is labelled `synthetic_evaluation` sample data of exchange deals.
- **There is no order book, depth or venue in our data.** So we must not build or name anything as an order-book
  replay.
- **Our cases are leads, not findings.** A case leads to an analyst's review, not to a disciplinary process. Every
  signal is a lead, and scores are ranks, not probabilities.

## 3. Decisions

| # | Nasdaq idea | Our decision | Status |
|---|---|---|---|
| N1 | Investigation Canvas with Evidence Cards | The case file is a canvas. Its cards are frozen evidence items, each with:<ul><li>a content hash, its data class, and the source file and line;</li><li>the rule version and threshold that produced it.</li></ul>No AI summary on a card. Any generated text is marked as explanation and sits apart from the computed values. A class the analyst declared is labelled as declared (review I1). | Evidence model and labels done; canvas UI next (directive 08/09 order) |
| N2 | Cards pulling in "historical behavior" | The subject chart shows the seller's own history and the comparison group's median over the same dates, using the benchmark the engine used (`GET /surveillance/episode-context`). Gaps stay empty and are never filled. | Done (server), chart in the canvas step |
| N3 | Cards pulling in "external references" and the Investigation CoPilot news rating | Explanations come from documented events only:<ul><li>CSV v1.1 `omil_*` columns, where a note without a source is dropped and the upload says so;</li><li>`alternative_explanation` notes with a factor status.</li></ul>No automatic news rating: we have no licensed news feed, and a relevance score would read as a finding. | Done |
| N4 | Replay of the order book | **Market Replay of observed prices.**<ul><li>Frames come from stored observations only. A missing day stays missing.</li><li>Each frame carries only what was known on that day: no later revision and no later signal.</li><li>Limits: 120 trading days and 200 series per request (decision 46).</li><li>It is never called order-book replay.</li><li>A counterfactual ("what if") lives in a separate simulation-labelled zone, never on the observed chart.</li></ul> | Planned (after canvas) |
| N5 | Entity View, a participant's whole footprint | An entity's footprint is its series across products and price types in one dataset. The benchmark excludes the entity and its verified owner group, and the view says when ownership is unverified. Classes are never mixed in one view. | Partly done (enterprise series); canvas step |
| N6 | 70+ pre-configured alerts | We have nine versioned rules and say so. We don't claim breadth we don't have. Each rule states its basis in the rule text (see `server/src/xray/modules/surveillance/rules.py`). | Done |
| N7 | Alert calibration and the Calibration CoPilot | Calibration is versioned and checked before use:<ul><li>a threshold changes only by inserting a new rule version (`ana.monitoring_rules`), and runs record the versions they used;</li><li>a candidate version is checked on the current snapshot without storing (the recompute path verify-upload uses) before anyone activates it.</li></ul>We **do not** auto-tune from dispositions: there are too few, and the dispositions would learn our own blind spots. A rule version's page may show its disposition counts (escalated, dismissed), labelled as counts, not accuracy. | Versioning done; candidate check and counts planned |
| N8 | The regulator finding on parameters "too narrow" | Each default threshold carries its basis in the rule text, and every behaviour change gets an acceptance test. Review B-1 (an episode bridging a 208-day gap) is the kind of defect this catches: a fixed rule version plus a test. | B-1 in progress |
| N9 | ML alert scoring by "likelihood an analyst will act" | **Not adopted.** A learned likelihood would read as a probability of wrongdoing. The queue is ordered by a stated, inspectable basis:<ul><li>tier, then magnitude;</li><li>next, Epant decision 5: consumer impact ÷ investigative cost.</li></ul>The basis is shown next to the rank. | Rank done; impact ÷ cost after B-1 |
| N10 | Workbench: queue, case management, escalation, audit trail | Done:<ul><li>signal queue; cases with member roles (lead, analyst, reviewer, observer: R1);</li><li>decisions that need the right to decide and carry a rationale;</li><li>the supervisor's review comment as the one write from outside the case (R2);</li><li>`inv.case_events` plus audit events in the same transaction;</li><li>job results shown only to those who may read the case (R3).</li></ul> | Done; R3 wiring in ops (lead-owned) |

## 4. What this audit does not establish

- How Nasdaq's Canvas, Replay or calibration work inside, or how they perform. Only the vendor's descriptions were
  available.
- Whether the features quoted are in one product or several. Trade Surveillance and Market Surveillance are sold
  separately, and the configuration varies by customer.
- Anything about pricing, deployment or regulator acceptance beyond the pages cited.

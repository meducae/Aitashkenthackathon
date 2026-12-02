# 07: Investigation Hypothesis Engine

The user's instruction, verbatim, pasted on 2026-12-02 at about 16:41 (English, as written). It extends 04 and the
existing product. The user decisions in `README.md` still override it where the two conflict.

---

ADDITIONAL PRODUCTION DIRECTIVE — INVESTIGATION HYPOTHESIS ENGINE
<directive_precedence>
This directive extends the existing production architecture and Strategic Product Pivot specification.
Preserve all existing working functionality, product identity, real datasets, Market DNA, UZEX surveillance, Essential Goods monitoring, Local Market Intelligence, Market Digital Twin, Claude AI Analyst, and established frontend design requirements.
Introduce the Investigation Hypothesis Engine as a fundamental analytical capability and a primary competitive differentiator of the product.
Do not rebuild the application from scratch.
Do not implement this feature as a generic AI chatbot, an LLM-generated explanation panel, or a collection of hardcoded investigation recommendations.
</directive_precedence>
<role>
Act as a Principal Industrial Organization Economist, Competition Investigation Researcher, Causal Inference Engineer, Senior Data Scientist, Principal Software Architect, and Staff Product Designer.
Your responsibility is to build an operational investigation intelligence system that transforms observed market events into structured, testable, evidence-backed economic hypotheses.
Apply the methodological discipline expected from professional competition authorities and economic research institutions.
</role>
<product_context>
We are building a competition intelligence platform for the Competition Committee of Uzbekistan.
The product focuses on:

* Socially significant essential consumer goods.
* Regulated and highly liquid exchange-listed commodities.
* Enterprise-level UZEX price movements.
* Retail price behavior.
* Market DNA profiles.
* Local economic markets.
* Economic scenario simulation.
* Potentially coordinated pricing behavior.

Existing platforms such as NarxStat already provide market price statistics, historical price trends, regional comparisons, and visualization.
Our primary differentiation must not be another price monitoring dashboard.
Our differentiation is the ability to systematically investigate why a price movement might have occurred, test competing explanations, quantify what can be explained by available data, identify missing evidence, and recommend the next analytical step.
The Investigation Hypothesis Engine must transform surveillance into investigation intelligence.
A statistical anomaly is not proof of collusion, fraud, excessive pricing, abuse of dominance, or any other legal violation.
</product_context>
<primary_objective>
For every eligible significant market event, the engine must answer:

1. What exactly changed?
2. When did the change begin?
3. Which products, enterprises, and geographic markets were affected?
4. Which economic explanations are plausible?
5. Which explanations are supported by available evidence?
6. Which explanations are contradicted by available evidence?
7. Which explanations cannot currently be evaluated?
8. How much of the observed movement is consistent with the selected economic model?
9. What uncertainty remains?
10. What additional evidence should the analyst examine?

The final deliverable is a reproducible hypothesis-testing workflow, not an automatically generated narrative.
</primary_objective>
<repository_discovery>
Before implementation, inspect:

* CLAUDE.md and project documentation.
* Existing surveillance algorithms.
* Market DNA implementation.
* Price Explanation Engine.
* Simulation engine.
* Investigation management.
* Product and enterprise data models.
* Dataset classification.
* Existing analytical APIs.
* Frontend navigation and design tokens.
* Anthropic Claude integration.
* Existing tests.

Inspect the actual `uzexfinal` directory.
Determine which available datasets support each hypothesis.
Known project data sources include:

* Real SIAT aggregate monthly price observations.
* Real UZEX historical sugar monitoring.
* Real Central Bank exchange rates.
* Real retail category-level observations.
* Real district-level price observations.
* Sparse barcode-level observations.
* Synthetic organizer-provided exchange transaction records.

The approximately 500,000 organizer-provided transaction records are synthetic.
Never use synthetic observations to support factual claims about real enterprises.
Do not assume access to Soliq fiscal receipts, FAIR PRICE microdata, enterprise procurement costs, margins, market shares, or internal commercial records.
Establish a capability matrix before implementation.
The matrix must identify which hypotheses can be evaluated using observed data, which can only be evaluated in simulations, and which require additional information.
</repository_discovery>
<event_normalization>
The engine must operate on a canonical MarketEvent.
A MarketEvent may originate from:

* Sudden price increase.
* Persistent price increase.
* Structural change point.
* Repeated parallel price movements.
* Abnormal benchmark deviation.
* Offered supply reduction.
* Unusual auction premium.
* Regional price divergence.
* Wholesale-to-retail divergence.
* Unusual price decrease.
* Data integrity anomaly.
* Analyst-selected historical interval.
* Simulated economic scenario.

Define a typed event contract containing:

* event_id
* event_type
* product_id
* product_specification
* regulatory_product_entry_id
* market_type
* enterprise_ids
* independent_owner_ids
* geographic_market_id
* observation_start
* observation_end
* baseline_period
* observation_frequency
* price_type
* price_before
* price_after
* absolute_change
* percentage_change
* source_dataset_ids
* source_observation_ids
* data_origin
* data_quality_status
* detector_version
* detection_configuration

Preserve source observation identifiers.
Do not create hypothesis evaluations from untraceable dashboard values.
Differentiate wholesale, retail, transaction, quotation, initial auction, and aggregate prices.
</event_normalization>
<hypothesis_registry>
Create a versioned Hypothesis Registry.
Do not allow Claude to invent arbitrary investigation hypotheses and present them as validated analytical methods.
Each registered hypothesis must define:

* Stable hypothesis identifier.
* Economic mechanism.
* Applicable event types.
* Required observations.
* Minimum data requirements.
* Relevant time granularity.
* Expected observable implications.
* Statistical testing methodology.
* Supporting evidence conditions.
* Contradicting evidence conditions.
* Known confounders.
* Alternative explanations.
* Falsification conditions.
* Methodology version.
* Applicability restrictions.

Use a modular evaluator architecture so new economic hypotheses can be introduced without rewriting the entire engine.
Implement the following initial hypothesis families.
</hypothesis_registry>
<hypothesis_families>
H01 — Common Wholesale Cost Shock
Hypothesis:
The observed retail or enterprise-level price movement is associated with a broader change in comparable wholesale procurement prices.
Required evidence:

* Comparable wholesale price observations.
* Relevant product specifications.
* Consistent measurement units.
* Historical price observations.
* Appropriate lag window.

Tests:

* Wholesale-to-retail pass-through.
* Distributed lag regression.
* Historical response comparison.
* Observed versus expected movement.
* Cross-enterprise comparison.

Limitations:
Wholesale market prices are not necessarily the actual procurement costs of a particular enterprise.
Do not assume a direct supplier relationship without transaction evidence.
H02 — Exchange Rate Transmission
Hypothesis:
The observed price movement is consistent with exchange-rate changes affecting imported products or imported production inputs.
Required evidence:

* Historical USD/UZS exchange rates.
* Product-specific exposure information where available.
* Historical price observations.
* Appropriate time alignment.

Tests:

* Positive and negative currency shock response.
* Distributed lag estimation.
* Historical sensitivity comparison.
* Asymmetric pass-through.

Do not assume every product has the same import exposure.
Do not interpret an exchange-rate correlation as proof of actual imported input costs.
H03 — General Inflationary Pressure
Hypothesis:
The observed movement is consistent with broader inflationary conditions.
Required evidence:

* Relevant inflation indicators.
* Comparable market or product group trends.
* Historical observations.

Tests:

* Relative price movement.
* Inflation-adjusted price changes.
* Benchmark comparison.
* Historical residual analysis.

Avoid circular reasoning when the investigated product contributes to the inflation index.
Where possible, use a relevant benchmark excluding the investigated component or explicitly disclose this dependency.
H04 — Supply Reduction or Supply Disruption
Hypothesis:
Reduced available supply is associated with the observed price increase.
Required evidence:

* Offered supply quantities.
* Sold quantities.
* Product-specific historical observations.
* Relevant auction or market information.

Tests:

* Supply and price co-movement.
* Quantity change episodes.
* Supply-to-demand indicators where supported.
* Structural change detection.

Do not infer deliberate supply restriction solely from a reduction in observed sales volume.
Distinguish offered supply, executed sales, and unmet demand.
H05 — Seasonal Demand Change
Hypothesis:
The observed movement is consistent with historical seasonal demand patterns.
Consider:

* Ramadan.
* Navruz.
* Harvest cycles.
* Holiday periods.
* Seasonal consumption.
* Weather-related demand where relevant.

Use calendar-aware seasonality models.
Account for moving holiday dates.
Do not hardcode unsupported seasonal percentage effects.
Use historical observations and uncertainty estimates.
H06 — Promotion Expiration or Commercial Adjustment
Hypothesis:
The apparent price increase results from the expiration of a promotion or a change in ordinary commercial pricing.
Required evidence:

* Promotion status.
* Regular price.
* Promotional price.
* Product identity.
* Relevant observation dates.

Distinguish a return to regular price from a new structural increase.
If promotion data is unavailable, classify the hypothesis as insufficient evidence rather than disproven.
H07 — Product Composition or Package Change
Hypothesis:
The apparent price movement is caused by comparing economically different products, quantities, package sizes, quality grades, or product mixes.
Tests:

* Product identifier consistency.
* Package normalization.
* Measurement unit consistency.
* Matched-product comparison.
* Category composition checks.

This hypothesis must be evaluated before interpreting a price difference as economic misconduct.
H08 — Centralized Chain Pricing
Hypothesis:
Similar movements across multiple stores reflect common ownership or centralized chain-level pricing rather than coordination among independent competitors.
Required evidence:

* Verified enterprise identities.
* Ownership relationships.
* Branch mappings.
* Historical branch pricing.

Tests:

* Same-owner aggregation.
* Within-chain price similarity.
* Between-owner comparison.

Do not classify common ownership based solely on similar names or price patterns.
H09 — Local Competitive Structure
Hypothesis:
The observed price movement is associated with characteristics of a local competitive market.
Consider:

* Nearby independent competitors.
* Product availability.
* Geographic accessibility.
* Local price dispersion.
* Competitor entry or exit.
* Consumer travel constraints.

Use actual geographic information where available.
Administrative district boundaries are not automatically economic market boundaries.
Do not claim local market dominance without sufficient market definition and market-share evidence.
H10 — Price Leadership and Competitive Response
Hypothesis:
Other sellers respond to observable price changes made by a leading seller.
Tests:

* Lead-lag analysis.
* Event-time comparison.
* Repeated response patterns.
* Benchmark-adjusted price changes.
* Historical response distribution.

Ensure temporal granularity supports the claimed sequence.
Daily observations cannot establish the order of multiple price changes within the same day.
Price leadership alone does not demonstrate communication or unlawful coordination.
H11 — Unusual Residual Synchronization
Hypothesis:
Multiple independent sellers exhibit repeated, comparable price movements that remain unusual after accounting for available common economic factors.
Required conditions:

* Comparable products.
* Verified independent ownership.
* Sufficient observations.
* Appropriate common-factor adjustment.
* Defensible benchmark.
* Adequate temporal coverage.

Tests:

* Residual correlation.
* Same-direction price movements.
* Group-specific benchmark deviations.
* Repeated synchronized events.
* Sensitivity to alternative control groups.

Reuse the validated existing cartel screening engine.
This hypothesis must produce a coordination-related investigation signal, not a finding of cartel activity.
H12 — Enterprise-Specific Cost or Pricing Policy Change
Hypothesis:
The event may reflect enterprise-specific procurement costs, inventory conditions, logistics, operating expenses, or commercial pricing decisions.
Use actual authorized enterprise information when available.
Without internal enterprise data, identify the exact missing evidence.
Do not fabricate cost structures, profit margins, or internal commercial motivations.
H13 — Auction Mechanism and Demand Pressure
Hypothesis:
An exchange transaction price increase is associated with auction competition, increased demand, contract characteristics, or other auction-specific mechanisms.
Distinguish:

* Initial price.
* Final executed price.
* Auction type.
* Contract type.
* Lot size.
* Offered volume.
* Number of participating bidders where available.
* Delivery and payment conditions.

Do not attribute an executed auction price increase exclusively to the seller.
Do not infer losing bids from completed transaction records.
H14 — Data Integrity or Observation Error
Hypothesis:
The observed anomaly is caused by unreliable, duplicated, corrected, incorrectly normalized, incomplete, or contaminated source records.
Integrate the existing Data Integrity Engine.
Evaluate:

* Duplicate records.
* Conflicting records.
* Incorrect units.
* Incorrect product matching.
* Missing observation periods.
* Fiscal receipt anomalies where authorized data exists.
* Refunds and corrections.
* Synthetic data contamination.

An event that fails critical data-quality requirements must not proceed as a high-priority economic coordination finding.
</hypothesis_families>
<analytical_methodology>
1. Establish the event baseline
Calculate event magnitude from comparable observations.
For a simple price movement:
R_observed = 100 × (P_end / P_start − 1)
Preserve the observation interval and baseline definition.
Do not compare incompatible frequencies.
Do not interpolate missing observations merely to improve model coverage.
2. Construct economic benchmark models
Where sufficient observations exist, evaluate appropriate models:

* Historical seasonal baseline.
* Comparable market median.
* Independent seller control benchmark.
* Distributed lag model.
* Robust regression.
* Panel regression.
* Regularized regression.
* Structural time-series models.
* Error correction models where justified.

A possible explanatory specification:
Δlog(P_i,t) = α_i + Σ β_l Δlog(W_t-l) + Σ γ_l Δlog(FX_t-l) + θX_i,t + ε_i,t
Use this as a candidate model, not an assumed correct description of every market.
Estimate coefficients from eligible historical data.
Never invent coefficients to generate a visually convincing explanation.
3. Evaluate out-of-sample behavior
Train explanatory models using observations available before the investigated event.
Use rolling-origin validation where appropriate.
Compare complex models against simple baselines.
Evaluate:

* MAE.
* RMSE.
* Prediction interval coverage.
* Residual distribution.
* Parameter stability.
* Sensitivity to different model specifications.
* Autocorrelation.
* Multicollinearity.
* Structural instability.

Do not use future observations to generate a historical expected-price estimate unless explicitly performing a retrospective analysis and clearly labeling it.
Do not confuse good predictive performance with causal identification.
4. Calculate unexplained movement
For an eligible model:
Residual_t = ObservedPrice_t − ExpectedPrice_t
For a comparable event-level percentage representation:
UnexplainedMovement_pp = ObservedChange_pct − ExpectedChange_pct
Use a consistent baseline and mathematically compatible units.
When working with log-price models, perform calculations in log space or use a documented conversion.
An unexplained residual is not necessarily an unlawful overcharge.
It may reflect missing variables, measurement errors, model misspecification, unobserved costs, or other economic mechanisms.
5. Factor contribution
Where the selected model provides a valid decomposition, calculate estimated contributions of economic variables.
Avoid double counting correlated factors.
For example, exchange-rate movements may already be reflected in wholesale procurement prices.
If the model cannot distinguish their independent effects, display a combined contribution or unresolved attribution.
Do not force all explanatory factors into a waterfall chart.
Use statistical association terminology unless the identification strategy supports causal interpretation.
6. Uncertainty
Report appropriate uncertainty measures:

* Prediction intervals.
* Parameter confidence intervals.
* Sensitivity ranges.
* Model disagreement.
* Data coverage limitations.
* Unidentified factors.

Distinguish statistical prediction intervals from simulation parameter ranges.
Do not invent confidence percentages.
</analytical_methodology>
<hypothesis_evaluation_protocol>
Implement a deterministic and auditable evaluation lifecycle:

1. Normalize the market event.
2. Validate source observations.
3. Discover applicable hypotheses.
4. Check hypothesis prerequisites.
5. Retrieve required evidence.
6. Execute the registered analytical method.
7. Evaluate supporting observations.
8. Evaluate contradictory observations.
9. Identify unresolved alternatives.
10. Record uncertainty and limitations.
11. Produce a structured hypothesis result.
12. Generate recommended evidence requests.

Each hypothesis evaluation must return two separate dimensions.
Evaluation status

* NOT_APPLICABLE.
* NOT_EVALUATED.
* INSUFFICIENT_DATA.
* EVALUATED.
* FAILED.

Evidence assessment

* SUPPORTING_EVIDENCE.
* CONSISTENT_WITH_AVAILABLE_DATA.
* MIXED_EVIDENCE.
* CONTRADICTING_EVIDENCE.
* INCONCLUSIVE.

Do not use missing data as evidence against a hypothesis.
Do not automatically treat several correlated signals as independent supporting evidence.
Do not present uncalibrated hypothesis scores as probabilities.
Multiple hypotheses may be simultaneously supported.
The system must not force a single explanation when available evidence cannot distinguish between alternatives.
</hypothesis_evaluation_protocol>
<hypothesis_result_contract>
Implement a typed and versioned HypothesisEvaluation result.
Suggested fields:

* evaluation_id
* investigation_id
* event_id
* hypothesis_id
* hypothesis_version
* evaluation_status
* evidence_assessment
* method_id
* method_version
* applicability_reason
* required_data
* available_data
* missing_data
* supporting_evidence
* contradicting_evidence
* computed_metrics
* benchmark_reference
* model_reference
* uncertainty
* observation_coverage
* confounding_factors
* competing_hypothesis_ids
* limitations
* recommended_evidence_requests
* recommended_analytical_actions
* source_observation_ids
* source_dataset_versions
* data_origin
* execution_timestamp

Represent evidence as structured records rather than unrestricted AI-generated text.
Every important numerical value must reference a reproducible analytical result.
Persist failed and unavailable evaluations with their actual reasons.
</hypothesis_result_contract>
<evidence_graph>
Build an Evidence Graph that connects:
Market Event → Hypothesis → Analytical Test → Evidence → Source Observation → Investigation Action.
The graph must represent analytical relationships, not fabricated links between enterprises.
Support relationship types such as:

* SUPPORTS.
* CONTRADICTS.
* CONSISTENT_WITH.
* REQUIRES.
* DEPENDS_ON.
* ALTERNATIVE_TO.
* DERIVED_FROM.
* UNRESOLVED.

Detect shared evidence across hypotheses to prevent double counting.
Example:
A wholesale price increase may support both procurement-cost and exchange-rate-related explanations.
These must not automatically be treated as two independent confirmations.
Provide an analyst-facing evidence inspection interface.
Every evidence item must open its original chart, calculation, source record, or dataset reference.
Reuse a relational evidence model unless a dedicated graph database is justified by measured requirements.
Do not introduce Neo4j solely for visualizing a graph.
</evidence_graph>
<investigation_action_engine>
Translate hypothesis results into practical analyst actions.
This is a mandatory product capability.
For every unresolved material hypothesis, generate a structured request for additional evidence.
Possible examples:

* Request procurement invoices for the relevant product and period.
* Compare actual acquisition costs against wholesale benchmarks.
* Verify whether a price increase followed the expiration of a promotion.
* Confirm enterprise ownership and branch relationships.
* Obtain inventory and offered supply information.
* Inspect missing auction participation records.
* Verify product classification and package quantity.
* Inspect comparable sellers in the relevant geographic market.
* Review available distribution and transportation costs.

Evidence requests must be derived from hypothesis prerequisites and unresolved tests.
Do not generate arbitrary recommendations simply because they sound professionally convincing.
For each request, store:

* Requested evidence.
* Reason for requesting it.
* Related hypothesis.
* Expected analytical value.
* Required period.
* Required product specification.
* Relevant enterprise.
* Current availability.
* Analyst review status.

Prioritize evidence requests according to their ability to distinguish competing explanations, operational relevance, and practical availability.
The engine must not automatically contact enterprises, issue enforcement decisions, or request confidential records externally.
Authorized employees remain responsible for investigation actions.
</investigation_action_engine>
<market_dna_integration>
Connect the Investigation Hypothesis Engine to existing Market DNA profiles.
Use available pricing behavior parameters such as:

* Historical price adjustment frequency.
* Typical positive and negative price movements.
* Wholesale sensitivity.
* Exchange-rate sensitivity.
* Response lag.
* Historical price rigidity.
* Seasonal response.
* Relative benchmark position.
* Same-owner pricing behavior.
* Local competitive response.

Compare the current event against the enterprise's historical behavior where sufficient data exists.
Example:
An enterprise historically responds to wholesale changes with a delayed price adjustment, but the investigated event deviates from that observed pattern.
Evaluate this deviation quantitatively.
Do not infer a change in internal pricing policy unless independently supported.
Never substitute fictional enterprise DNA parameters when observed data is unavailable.
Clearly distinguish:

* Individual enterprise DNA.
* Chain-level aggregate DNA.
* Product-market DNA.
* Simulated agent DNA.

</market_dna_integration>
<digital_twin_integration>
Connect each eligible hypothesis to the Market Digital Twin.
The purpose is to evaluate whether a proposed economic mechanism could reproduce the observed pattern under explicitly defined assumptions.
For example:

* Apply an exchange-rate shock.
* Apply a wholesale procurement shock.
* Apply a supply reduction.
* Apply a seasonal demand scenario.
* Apply an independent enterprise price adjustment.
* Apply a local competitor entry or exit.
* Evaluate a controlled synthetic coordination scenario for detector validation.

Compare baseline and modified scenario results.
Where meaningful, calculate:

* Difference in price trajectories.
* Difference in event timing.
* Difference in price movement magnitude.
* Difference in geographic effects.
* Difference in simulated consumer expenditure.

Use appropriate similarity metrics and uncertainty ranges.
A simulated mechanism that reproduces an observed pattern demonstrates plausibility under the selected assumptions.
It does not prove that the mechanism actually caused the real event.
Do not rank a hypothesis as fact simply because a calibrated simulator can reproduce the observed outcome.
Multiple mechanisms may generate observationally similar outcomes.
Expose this identification limitation to the analyst.
</digital_twin_integration>
<narxstat_integration>
Investigate NarxStat as an external public data source:
https://narx.stat.uz/
Verify its actual available datasets, export functionality, API documentation, observation frequency, geographic coverage, and product definitions.
Use legally accessible data to improve:

* Regional benchmarks.
* District-level comparisons.
* Historical price context.
* Seasonality analysis.
* Aggregate simulation calibration.
* Common market movement assessment.

Do not claim NarxStat provides individual enterprise observations unless independently verified.
Do not fabricate live API integration.
If direct programmatic access is unavailable, support documented file import and explicit integration status.
Our product must complement statistical monitoring platforms rather than duplicate their existing capabilities.
</narxstat_integration>
<claude_integration>
Integrate Claude as an explanation and analytical orchestration layer.
Claude must not be the hypothesis evaluation engine itself.
The actual hypothesis evaluations must be performed by validated deterministic and statistical services.
Extend the existing standalone AI Analyst with authorized tools:

* get_market_event
* list_applicable_hypotheses
* get_hypothesis_evaluation
* run_hypothesis_evaluation
* compare_hypothesis_evidence
* inspect_evidence_graph
* inspect_market_dna
* retrieve_economic_context
* get_missing_evidence
* compare_counterfactual_scenarios
* recommend_next_analytical_action
* prepare_investigation_report

Claude may:

* Summarize computed findings.
* Explain why an analytical result is inconclusive.
* Explain differences between competing hypotheses.
* Identify relevant missing evidence from registered prerequisites.
* Prepare a structured simulation specification.
* Explain validated simulation outcomes.
* Draft an investigation report.

Claude must not:

* Invent evidence.
* Invent economic coefficients.
* Generate unsupported factual claims.
* Assign cartel probabilities.
* Assert enterprise misconduct.
* Invent internal business motivations.
* Replace numerical calculations with textual guesses.
* Change hypothesis assessment states without a validated evaluation.
* Execute unauthorized regulatory or administrative actions.

Use evidence-grounded structured outputs.
The entire Investigation Hypothesis Engine must remain operational without the Anthropic API.
</claude_integration>
<frontend_investigation_workspace>
Create an integrated Investigation Hypotheses workspace.
The feature must be accessible directly from:

* UZEX monitoring alerts.
* Price increase episodes.
* Essential Goods analytics.
* Market DNA profiles.
* Local market signals.
* Existing investigations.

Provide an independently inspectable investigation route.
Suggested route:
/investigations/:id/hypotheses
Adapt to the existing routing architecture.
The workspace must support the following analytical regions.
Region 1 — Event summary
Show:

* Product.
* Enterprise or independent seller group.
* Geographic market.
* Event start date.
* Duration.
* Observed movement.
* Applicable regulatory registry.
* Data source.
* Observation coverage.
* Investigation status.

Use actual analytical results.
Region 2 — Observed versus expected price
Render real ECharts visualizations.
Include where supported:

* Observed price series.
* Expected price series.
* Prediction interval.
* Event markers.
* Economic factor timeline.
* Residual movement.

Allow analysts to inspect individual observations.
Do not display an expected-price series if no defensible model has been fitted.
Region 3 — Hypothesis matrix
Create a high-density comparison table containing:

* Hypothesis.
* Economic mechanism.
* Evaluation status.
* Evidence assessment.
* Supporting evidence.
* Contradicting evidence.
* Missing information.
* Methodology.
* Next action.

Support filtering by assessment and evidence availability.
Allow opening detailed hypothesis evaluations.
Do not render every hypothesis as an oversized rounded card.
Region 4 — Evidence inspector
Display:

* Original source observations.
* Dataset reference.
* Calculation methodology.
* Relevant chart.
* Observation period.
* Model version.
* Data limitations.

Support direct navigation between evidence and its related hypotheses.
Region 5 — Factor explanation
Where mathematically justified, display:

* Wholesale contribution.
* Currency contribution.
* Seasonal contribution.
* Other measurable factors.
* Unexplained movement.

Use a waterfall chart only where valid decomposition exists.
Otherwise use a structured economic factor comparison with explicit limitations.
Region 6 — Counterfactual laboratory
Provide a direct action:
Test this hypothesis in Market Simulator.
Prepopulate a validated scenario specification from the selected event and available parameters.
Allow the analyst to inspect and modify assumptions before running the simulation.
Compare observed historical patterns and simulated paths while clearly distinguishing their data origins.
Region 7 — Investigation action queue
Show practical next steps based on unresolved hypotheses.
Allow authorized employees to:

* Mark evidence as requested.
* Attach authorized supporting records.
* Add analyst notes.
* Review new evidence.
* Re-run affected hypothesis evaluations.
* Record decisions.
* Export an investigation report.

Preserve an auditable review history.
</frontend_investigation_workspace>
<visual_direction>
Preserve the established institutional-grade professional UI.
Use:

* High-density analytical tables.
* Flat structured surfaces.
* Precise typography.
* Tabular numerals.
* Disciplined spacing.
* Meaningful chart annotations.
* Subtle borders.
* Consistent alignment.
* Professional evidence inspection.
* Compact 4–8px corner radii where appropriate.

Use colors semantically.
Green may indicate supporting evidence, not innocence or legality.
Amber may indicate unresolved evidence or investigation attention.
Red may indicate a material analytical deviation or validation failure, not guilt.
Neutral styling should represent unavailable or untested hypotheses.
Do not use color as the sole status indicator.
Avoid:

* Generic AI-generated UI.
* Decorative geometry.
* Animated neural networks.
* Glowing orbs.
* Excessive gradients.
* Glassmorphism.
* Oversized rounded containers.
* Repetitive card grids.
* Decorative risk gauges.
* Arbitrary confidence percentages.
* Fake analytical progress.

Use Motion and ECharts for functional transitions only.
When a hypothesis evaluation completes, reveal its real analytical result without unnecessary animation delays.
</visual_direction>
<backend_architecture>
Integrate modules into the existing backend.
Suggested structure:
investigation_hypotheses/
registry/
evaluators/
evidence/
benchmarks/
economic_models/
action_planner/
counterfactual/
orchestration/
schemas/
repositories/
tests/
Define a shared HypothesisEvaluator interface.
Each evaluator should implement equivalent responsibilities:

* Check applicability.
* Validate prerequisites.
* Retrieve authorized evidence.
* Execute analytical method.
* Evaluate results.
* Return structured findings.
* Declare limitations.
* Recommend missing evidence.

Use the existing Python 3.12, FastAPI, PostgreSQL, DuckDB, pandas, SciPy, statsmodels, scikit-learn, and ruptures infrastructure where appropriate.
Use asynchronous jobs for computationally expensive evaluations.
Persist evaluation runs.
Support deterministic recomputation.
Implement dependency-aware invalidation when source datasets or model versions change.
Preserve historical investigation results.
Do not overwrite evidence snapshots.
</backend_architecture>
<data_model>
Implement or extend:

* MarketEvent.
* HypothesisDefinition.
* HypothesisVersion.
* HypothesisEvaluationRun.
* HypothesisEvaluation.
* AnalyticalTestResult.
* EvidenceItem.
* EvidenceRelationship.
* BenchmarkDefinition.
* ExplanationModel.
* EconomicFactorContribution.
* EvidenceRequest.
* InvestigationAction.
* AnalystReview.
* CounterfactualComparison.

All entities must preserve relevant:

* Dataset versions.
* Source lineage.
* Product comparability.
* Market definition.
* Model versions.
* Observation periods.
* Data origins.
* Execution parameters.
* User authorization.
* Audit timestamps.

Separate observed evidence, model estimates, assumptions, synthetic evaluation data, and simulation results.
</data_model>
<api_contract>
Adapt endpoints to existing application conventions.
Suggested endpoints:
GET /hypotheses/registry
GET /hypotheses/registry/{id}
POST /investigations/{id}/hypotheses/evaluate
GET /investigations/{id}/hypotheses
GET /investigations/{id}/hypotheses/{hypothesis_id}
GET /hypothesis-evaluations/{id}
GET /hypothesis-evaluations/{id}/evidence
GET /investigations/{id}/evidence-graph
GET /investigations/{id}/missing-evidence
GET /investigations/{id}/recommended-actions
POST /investigations/{id}/evidence
POST /investigations/{id}/hypotheses/recalculate
POST /hypothesis-evaluations/{id}/counterfactual
GET /investigations/{id}/report
Implement typed requests and responses.
Apply server-side authorization, resource limits, validation, pagination, predictable errors, and audit logging.
No endpoint may return fabricated production findings.
</api_contract>
<mandatory_validation_scenarios>
Implement independent evaluation fixtures.
Scenario 1 — Common wholesale shock
Several independent sellers increase prices after a comparable wholesale price increase.
Expected:
Wholesale explanation receives relevant supporting evidence.
Parallel movement alone must not establish coordination.
Scenario 2 — Exchange-rate movement
Exchange rates change and product prices adjust after an empirically supported or explicitly assumed lag.
Expected:
Currency transmission is evaluated according to data eligibility.
Scenario 3 — Repeated group-specific movement
A group of independent virtual sellers exhibits repeated benchmark-adjusted parallel movements.
Expected:
Residual synchronization receives supporting evidence.
The system recommends human investigation without declaring cartel activity.
Scenario 4 — Same-owner branches
Multiple branches of one chain change prices together.
Expected:
Centralized chain pricing is evaluated.
Branches are not treated as independent competitors.
Scenario 5 — Promotion expiration
Several products return to their regular prices.
Expected:
Promotion-related evidence is identified.
The event is not automatically classified as unlawful pricing.
Scenario 6 — Missing internal cost data
The available economic model cannot fully explain a price event.
Expected:
Enterprise-specific cost explanations remain unresolved.
The system requests relevant missing evidence.
Scenario 7 — Product mismatch
Package sizes or product specifications change.
Expected:
Product comparability issues are detected before economic interpretation.
Scenario 8 — Geographic boundary
A store competes with another store across a district boundary.
Expected:
The engine does not automatically exclude an economically relevant competitor because of administrative geography.
Scenario 9 — Synthetic source contamination
Synthetic organizer data enters an observed-data investigation query.
Expected:
The operation is rejected or explicitly isolated into synthetic evaluation mode.
Scenario 10 — Multiple plausible explanations
Wholesale and exchange-rate movements occur simultaneously.
Expected:
The engine identifies overlapping evidence and avoids double counting.
Scenario 11 — Unavailable fiscal data
A hypothesis requires receipt-level information that is not available.
Expected:
INSUFFICIENT_DATA is returned.
No receipt observations are invented.
Scenario 12 — Counterfactual observational equivalence
Two different simulated economic mechanisms produce similar price paths.
Expected:
The engine identifies that simulation similarity does not uniquely establish causation.
Scenario 13 — Future data leakage
Future observations are appended after the event cutoff.
Expected:
As-of historical evaluation results remain unchanged.
Scenario 14 — Model uncertainty
The observed price falls within a broad prediction interval despite a positive point-estimate residual.
Expected:
The engine does not overstate the strength of the anomaly.
Scenario 15 — Evidence update
An authorized analyst adds a verified new supporting document or structured observation.
Expected:
Affected hypotheses can be recalculated while previous results remain preserved.
</mandatory_validation_scenarios>
<evaluation_metrics>
Measure actual performance.
For synthetic scenarios with independent truth labels, evaluate:

* Applicable hypothesis selection.
* Correct recognition of insufficient evidence.
* Supporting and contradicting evidence classification.
* False coordination signals during common shocks.
* False signals caused by shared ownership.
* Sensitivity to missing observations.
* Model prediction error.
* Prediction interval coverage.
* Evidence traceability.
* Recommended action relevance.

Where expert review is available, evaluate:

* Analytical usefulness.
* Incorrect causal claims.
* Missing important alternative explanations.
* Unnecessary evidence requests.
* Time required to review an event.
* Reproducibility of conclusions.

Do not report synthetic hypothesis evaluation accuracy as real-world economic investigation accuracy.
Do not invent benchmark results.
</evaluation_metrics>
<definition_of_done>
The Investigation Hypothesis Engine is complete only when:

1. Actual eligible market events can initiate an investigation.
2. Applicable hypotheses are selected systematically.
3. Each hypothesis has explicit analytical prerequisites.
4. Eligible evaluations execute real statistical or deterministic methods.
5. Supporting and contradicting evidence is preserved.
6. Unavailable evidence is explicitly identified.
7. Multiple plausible explanations can coexist.
8. Numerical results are reproducible.
9. Market DNA is integrated where identifiable.
10. Counterfactual simulations can be executed from investigation context.
11. Synthetic and observed evidence remain separated.
12. Practical investigation actions are generated from unresolved analytical requirements.
13. Every material conclusion is traceable to evidence.
14. Claude explains actual results rather than fabricating them.
15. The workflow operates without Claude.
16. The interface meets the established professional visual standards.
17. Relevant automated and browser-based tests have been executed successfully.
18. No unsupported legal conclusions are generated.

A generic AI explanation component is not an acceptable implementation.
A hardcoded list of economic factors is not an acceptable implementation.
A dashboard with fabricated hypothesis probabilities is not an acceptable implementation.
</definition_of_done>
<execution>
Inspect the existing repository.
Identify reusable surveillance, economic modeling, Market DNA, simulation, investigation, and visualization services.
Implement the canonical market event contract and hypothesis registry first.
Then implement the analytical evaluators, evidence persistence, competing hypothesis comparison, and investigation action generation.
Connect the engine to real eligible datasets.
Integrate the existing Market Digital Twin and Claude AI Analyst.
Implement the complete hypothesis investigation workspace.
Execute real analytical evaluations against the available observed data.
Use isolated synthetic fixtures to verify mechanisms that cannot currently be evaluated from actual observations.
Open the implemented interface in a real browser.
Verify the complete investigation workflow, numerical correctness, data lineage, uncertainty representation, security, and visual quality.
Fix discovered defects.
Do not stop after producing an architecture proposal or implementation plan.
Deliver a working Investigation Hypothesis Engine inside the existing product.
</execution>

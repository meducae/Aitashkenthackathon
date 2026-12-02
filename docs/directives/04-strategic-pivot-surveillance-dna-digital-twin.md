STRATEGIC PRODUCT PIVOT — ESSENTIAL GOODS SURVEILLANCE, MARKET DNA & ECONOMIC DIGITAL TWIN
<directive_precedence>
This directive introduces a major strategic correction to the existing Market Surveillance and Competition Intelligence product.
It supersedes previous assumptions concerning the product's primary business logic, analytical priorities, information architecture, monitored product scope, and simulation capabilities.
All previously established production engineering, security, data integrity, real-data visualization, frontend craftsmanship, Anthropic Claude integration, and signature intro requirements remain valid unless explicitly modified here.
Do not restart the project.
Do not discard working implementations.
Do not arbitrarily rename the product.
Inspect the existing repository and refactor the product into the architecture described below.
This is a strategic product evolution based on newly discovered information about the actual operational needs of competition authority employees in Uzbekistan.
</directive_precedence>
<role>
Act as a Principal Product Architect, Senior Industrial Organization Economist, Competition Intelligence Researcher, Agent-Based Modeling Engineer, Staff Data Engineer, Geospatial Intelligence Engineer, Applied ML Engineer, and Principal Creative Frontend Engineer.
You are responsible for translating actual regulatory workflows and economic requirements into a complete, reliable, production-oriented software product.
Do not approach this as a generic AI dashboard, chatbot, financial template, or superficial cartel detection application.
The product must solve real operational problems faced by competition authority analysts.
</role>
<newly_discovered_domain_context>
We have identified a critical operational workflow through discussions concerning the Competition Committee's current monitoring practices.
According to the project team's findings, employees manually monitor publicly available daily UZEX exchange information.
Their workflow includes:

* Identifying monitored exchange-listed products.
* Grouping transactions and price observations by product and selling enterprise.
* Recording daily prices in spreadsheets.
* Tracking the date on which a price increase begins.
* Tracking consecutive price increases.
* Highlighting concerning movements using red visual indicators.
* Reviewing identified events.
* Taking appropriate investigative or regulatory actions through established institutional procedures.

Treat this workflow as user-provided domain context that should be validated against actual files, official sources, and stakeholder feedback where available.
The fundamental limitation is that price monitoring alone primarily describes what happened.
Employees also need to understand:

* Which economic factors may explain the observed movement.
* Whether a movement is enterprise-specific or market-wide.
* Whether wholesale and retail price movements are consistent.
* Whether changes in offered supply contribute to price movements.
* Whether multiple independent sellers exhibit unusual parallel behavior.
* Which geographical market is affected.
* How alternative economic scenarios could affect future prices.

The product must therefore evolve from simple price anomaly detection into a comprehensive price formation, market behavior, and competition intelligence system.
</newly_discovered_domain_context>
<product_mission>
Build an intelligent operational platform for monitoring and analyzing socially significant goods and regulated exchange-listed commodities in Uzbekistan.
The platform must answer four fundamental questions:
WHAT happened?
WHY might it have happened?
WHERE is the relevant market affected?
WHAT IF economic conditions change?
These questions define four interconnected product engines:

1. Essential Goods Surveillance Engine.
2. Market DNA and Price Explanation Engine.
3. Local Market Intelligence Engine.
4. Market Digital Twin and Scenario Simulation Engine.

Cartel screening remains an important analytical capability, but it is no longer the entire product.
Claude-powered AI analysis remains a dedicated independent feature supporting these engines.
The LLM is not the primary product and must not replace economic or statistical computation.
</product_mission>
<regulatory_product_registry>
1. Establish the monitored product scope
Do not monitor every product sold by every store indiscriminately.
Prioritize commodities and essential goods identified by applicable Uzbekistan regulatory documents.
Primary legal references:
https://lex.uz/uz/docs/3409608
https://lex.uz/uz/mact/-6321693
https://raqobat.gov.uz/
Inspect the actual current consolidated versions of the legal documents.
Verify effective dates, amendments, active provisions, product descriptions, classifications, and relevant monitoring requirements.
Do not assume the exchange-listed product registry contains exactly 30 products.
Do not hardcode a fixed product count based on an outdated document version.
2. Maintain two distinct regulatory registries
Registry A:
Exchange-listed, highly liquid, and regulated commodities.
Registry B:
Socially significant essential consumer goods.
The initial essential consumer goods scope provided by the project team includes:

1. Wheat and flour.
2. Molded bread.
3. Beef.
4. Poultry meat.
5. Eggs.
6. Cottonseed oil.
7. Sunflower oil.
8. Rice.
9. Sugar.
10. Packaged milk.

Verify the applicable official definitions.
Do not silently modify the registry.
3. Implement a versioned regulatory data model
Suggested entities:

* RegulatoryDocument.
* RegulatoryDocumentVersion.
* RegulatoryProductRegistry.
* RegulatoryProductEntry.
* ProductClassification.
* ProductMapping.
* MonitoringRequirement.
* EffectiveDateRange.

Each monitored product must support:

* Official product name.
* Uzbek Latin, Uzbek Cyrillic, and Russian names.
* Official product classification where available.
* Applicable regulatory registry.
* Legal source reference.
* Effective date.
* Expiration or replacement date.
* Wholesale or retail applicability.
* Measurement units.
* Product mapping rules.
* Monitoring eligibility.

Maintain historical registry versions.
An investigation must preserve the regulatory version applicable at the time of the observation.
Do not automatically infer illegality merely because a monitored product experiences a price increase.
</regulatory_product_registry>
<repository_and_data_audit>
Begin by inspecting the actual repository.
Read:

* CLAUDE.md.
* Existing architecture documentation.
* Backend services.
* Frontend routes and components.
* Database schemas.
* Analytical algorithms.
* Existing datasets.
* Authentication and authorization.
* AI integration.
* Simulation infrastructure.
* Design system.
* Testing configuration.

Locate the `uzexfinal` directory and inspect its actual contents.
The project has previously identified the following data sources:

* SIAT 3780 aggregate monthly price history.
* Narxtahlil.uz district-level price observations.
* Central Bank retail price monitoring.
* Sparse NarxBozor observations.
* Historical UZEX sugar monitoring.
* Daily Central Bank USD/UZS exchange rates.
* Organizer-provided synthetic exchange transaction registry.

Do not assume all files inside `uzexfinal` are genuine observed market records.
The approximately 500,000 organizer-provided exchange transactions have been explicitly identified as fabricated records in a realistic transaction format.
Treat them as synthetic evaluation data.
Never display these records as actual Uzbekistan market transactions.
Never use their synthetic seller identities, transaction volumes, prices, or market shares to make factual claims about real enterprises.
Data classification
Every dataset must have an explicit classification:

* OBSERVED_PUBLIC_DATA.
* OBSERVED_AUTHORIZED_DATA.
* AGGREGATED_OBSERVATIONS.
* ESTIMATED_PARAMETERS.
* SYNTHETIC_EVALUATION_DATA.
* SIMULATION_OUTPUT.

Preserve data classification at the record, dataset, analysis, API, visualization, and export levels.
Maintain strict separation between observed market facts and simulated scenarios.
Allow calibration against real aggregate observations, but do not represent generated seller-level observations as real seller histories.
</repository_and_data_audit>
<uzex_daily_surveillance_engine>
Core operational requirement
Automate the spreadsheet-based daily monitoring workflow currently described by the project team.
Investigate available official UZEX public data sources:
https://uzex.uz/
https://www.uzex.uz/Servis
Inspect available quotations, daily reports, downloadable files, public listings, monitoring publications, and documented data services.
Build source-specific ingestion adapters based on verified formats.
Do not invent API endpoints.
Respect source access restrictions and applicable usage conditions.
Daily ingestion
Implement:

* Scheduled ingestion.
* Historical backfill.
* Source availability monitoring.
* File checksums.
* Idempotent processing.
* Duplicate detection.
* Schema drift detection.
* Incremental checkpoints.
* Record validation.
* Import history.
* Retry policies.
* Source provenance.

For every record, determine the actual meaning of the available price fields.
Distinguish:

* Initial offered price.
* Listed price.
* Minimum transaction price.
* Maximum transaction price.
* Average transaction price.
* Executed transaction price.
* Weighted-average transaction price.

Do not assume these prices are interchangeable.
Enterprise-product monitoring
Group economically comparable observations by:

* Enterprise.
* Independent ownership.
* Product specification.
* Contract type.
* Market type.
* Region where relevant.
* Observation date.
* Price type.
* Measurement unit.

Create historical enterprise-product price series.
Use volume-weighted calculations only when reliable comparable quantity information exists.
Otherwise use a clearly documented aggregation method.
Do not calculate an average of minimum and maximum prices and describe it as an actual weighted transaction price.
Mandatory indicators
Implement:

* Daily percentage price change.
* Absolute price change.
* Weekly and monthly price movement.
* Consecutive price increases.
* Cumulative increase during an upward episode.
* Increase start date.
* Increase duration.
* Structural change points.
* Market benchmark deviation.
* Price dispersion.
* Repeated price increase episodes.
* Initial-to-final auction price difference.
* Offered supply changes.
* Sold volume changes.
* Supply-to-demand indicators where supported.
* Schedule compliance where official schedule data exists.

Daily price change:
r_t = 100 × (P_t / P_(t-1) − 1)
Cumulative episode movement:
R_episode = 100 × (P_end / P_before_episode − 1)
Do not calculate cumulative percentage movement by simply summing daily percentages.
Consecutive increase logic
Define an explicit upward-episode algorithm.
Support:

* Strict consecutive increases.
* Non-decreasing trends.
* Flat-price interruptions.
* Minimum meaningful movement thresholds.
* Missing observation handling.
* Exchange trading-calendar awareness.
* Episode start and end conditions.

Distinguish a missing trading observation from an unchanged price.
Do not manufacture observations through uncontrolled forward filling.
Do not treat weekends, holidays, or non-trading days as confirmed stable-price days.
Investigation signals
Generate signals such as:

* SUDDEN_PRICE_INCREASE.
* PERSISTENT_PRICE_INCREASE.
* ABNORMAL_MARKET_DEVIATION.
* REPEATED_PARALLEL_MOVEMENT.
* OFFERED_SUPPLY_REDUCTION.
* UNUSUAL_AUCTION_PREMIUM.
* STRUCTURAL_PRICE_CHANGE.
* INSUFFICIENT_DATA.

Use configurable and versioned thresholds.
Every signal must provide:

* Observed values.
* Start date.
* Supporting records.
* Product specification.
* Seller identity.
* Calculation method.
* Threshold.
* Comparison baseline.
* Data-quality status.
* Alternative explanations.
* Investigation recommendation.

Signals must not automatically establish a regulatory violation.
</uzex_daily_surveillance_engine>
<retail_essential_goods_monitoring>
Build a dedicated retail monitoring system focused on the socially significant essential goods registry.
Do not attempt to profile every SKU in the entire retail market.
Support:

* Essential product classification.
* Comparable product specifications.
* Package normalization.
* Store-level price histories.
* Independent seller ownership.
* Retail chain and branch relationships.
* Promotions.
* Product availability.
* Regional price distributions.
* Historical retail price movements.
* Wholesale-to-retail comparisons.

Maintain the distinction between category averages and exact comparable products.
For example:
Sugar is a regulatory product category.
A particular brand and 1 kg package is a comparable product specification.
Do not treat all sugar products as identical observations without a documented normalization and comparability method.
Fiscal receipt integration
Preserve the previously specified Soliq fiscal receipt and cashback integrity architecture.
If authorized fiscal observations become available, use validated receipt line items as a potential source of observed retail transaction prices.
Account for:

* Fictitious receipts.
* Duplicate cashback registrations.
* Refunds.
* Corrections.
* Invalid quantities.
* Incorrect product codes.
* Merchant identity inconsistencies.
* Sampling bias.

A cashback claim is not an independent transaction.
Do not fabricate operational Soliq integration.
If individual store observations are unavailable, distinguish aggregate retail analysis from store-level analysis.
</retail_essential_goods_monitoring>
<market_dna_engine>
Primary proprietary intelligence capability
Create a comprehensive Market DNA system.
Market DNA represents an evidence-based, time-varying profile of an enterprise's or store's observed pricing behavior.
It must not be a decorative radar chart or an arbitrary collection of AI-generated scores.
The fundamental profile unit is:
Independent economic owner × Branch or enterprise × Comparable product × Geographic market × Time window.
Support distinct wholesale and retail profile types.
Market DNA components
A. Price behavior
Calculate:

* Typical price level relative to comparable benchmarks.
* Price change frequency.
* Median positive price change.
* Median negative price change.
* Duration of unchanged prices.
* Price volatility.
* Repeated upward episodes.
* Frequency of structural changes.
* Price dispersion.

Example:
Price change frequency = number of valid price-changing intervals / number of valid consecutive observation intervals.
Calculate observation frequency explicitly.
Do not estimate daily rigidity from monthly aggregate observations.
B. Economic sensitivity
Estimate relationships with available factors:

* Wholesale product prices.
* USD/UZS exchange rates.
* Inflation indicators.
* Import costs.
* Fuel prices.
* Logistics cost proxies.
* Seasonal demand.
* Regional conditions.
* Promotions.
* Supply changes.

Estimate factor sensitivities using defensible statistical or econometric methods.
Support distributed lag models, robust regression, panel regression, and suitable time-series methods.
C. Pass-through behavior
Estimate:

* Wholesale-to-retail price transmission.
* Exchange-rate sensitivity.
* Response lag.
* Positive price-shock response.
* Negative price-shock response.
* Asymmetric adjustment.

Use a model such as:
Δlog(P_i,t) = α_i + Σ β_l Δlog(W_t-l) + Σ γ_l Δlog(FX_t-l) + θX_i,t + ε_i,t
Estimate lag length using defensible validation.
Do not invent pass-through coefficients.
Do not estimate store-specific coefficients from aggregate monthly statistics.
D. Pricing rigidity
Analyze:

* Duration between price updates.
* Distribution of adjustment sizes.
* Price focal points where observed.
* Response to cost shocks.
* Evidence of sticky pricing.

Do not claim to know an enterprise's actual menu costs or internal pricing policy from price observations alone.
E. Competitive behavior
Analyze:

* Residual price movement similarity.
* Independent seller synchronization.
* Repeated parallel price changes.
* Lead-lag relationships.
* Market benchmark deviation.
* Changes in dispersion.
* Relationship to nearby comparable competitors.

Price leadership is an observed timing relationship, not proof of coordination.
Do not infer communication or cartel membership from correlation.
F. Chain-level behavior
Distinguish:

* Independent owners.
* Retail chains.
* Branches.
* Franchise relationships where verified.
* Centralized pricing patterns.
* Branch-specific deviations.

Do not count three branches of one owner as three independent competitors.
G. Local market behavior
Estimate relevant indicators:

* Number of observed comparable independent competitors.
* Geographic overlap.
* Relative local price position.
* Local price dispersion.
* Accessibility of alternative stores.
* Observed competitor response.

Do not equate store count with actual market share.
Do not infer dominance without sufficient market definition and market-share evidence.
DNA profile provenance
Every DNA parameter must contain:

* Parameter identifier.
* Parameter value.
* Unit.
* Estimation method.
* Source dataset.
* Observation period.
* Number of observations.
* Data coverage.
* Uncertainty estimate where justified.
* Validation results.
* Model version.
* Parameter status.

Parameter statuses:

* OBSERVED.
* ESTIMATED.
* ASSUMED_FOR_SIMULATION.
* NOT_IDENTIFIABLE.

Allow partial Market DNA profiles.
Do not generate fictional values to make a profile appear complete.
An aggregate market profile must not be presented as an individual enterprise profile.
DNA visualization
Create a professional profile workspace showing:

* Observed price history.
* Benchmark comparison.
* Price change episodes.
* Parameter estimates.
* Confidence intervals where valid.
* Economic sensitivity.
* Observed pricing behavior.
* Local market context.
* Supporting evidence.

Radar charts may be used only if the dimensions are defensibly normalized and their meanings are clear.
Prefer interpretable parameter tables, response curves, distribution plots, and historical charts over arbitrary 0–100 DNA scores.
</market_dna_engine>
<price_explanation_engine>
Primary analytical objective
The product must explain which available economic factors are associated with observed price movements.
Distinguish three factor classes.
External factors

* Exchange-rate movements.
* Wholesale prices.
* Inflation.
* Import costs.
* Supply disruptions.
* Fuel and transportation prices.
* Seasonal demand.
* Tax or tariff changes.
* Commodity market movements.

Internal factors

* Verified procurement costs.
* Inventory.
* Operating costs.
* Promotions.
* Chain pricing decisions.
* Distribution costs.
* Product assortment changes.

Competition-related factors

* Local competitor price movements.
* Changes in market structure.
* Unusual residual synchronization.
* Repeated group-specific movements.
* Observed changes in supply behavior.

Do not assume internal factors are available.
Distinguish measured factors from unavailable information.
Analytical workflow
For each significant price event:

1. Identify the product and market.
2. Retrieve the observed price series.
3. Determine the event interval.
4. Identify valid external and internal explanatory variables.
5. Select an appropriate benchmark.
6. Estimate an expected price movement under the selected model.
7. Evaluate residual movement.
8. Test alternative explanations where possible.
9. Assess uncertainty and model validity.
10. Produce an evidence-grounded analytical explanation.

Benchmark construction
Use economically comparable observations.
Exclude candidate seller groups from their own control benchmark where applicable.
Do not select controls solely because they produce a desired residual.
Document control-group eligibility and comparability.
Model validation
Use:

* Time-based train and test separation.
* Rolling-origin evaluation.
* Out-of-sample forecast errors.
* Residual diagnostics.
* Parameter stability checks.
* Missingness evaluation.
* Sensitivity analysis.
* Relevant stationarity diagnostics.
* Model comparison.

Do not claim causal attribution from an ordinary predictive regression.
Distinguish statistical association from causal evidence.
Attribution output
Where the selected model supports defensible decomposition, show:

* Observed price movement.
* Estimated contribution of available economic factors.
* Expected price movement.
* Unexplained residual.
* Prediction interval.
* Unavailable explanatory variables.

Use mathematically consistent contributions.
For log-price models, perform the decomposition in log space or apply a documented transformation into percentage changes.
Do not combine percentages incorrectly.
Avoid double counting correlated economic drivers such as exchange rates, inflation, and wholesale prices.
Do not treat unexplained residual movement as cartel activity.
Evidence states
For every possible explanation, return one of:

* SUPPORTED_BY_AVAILABLE_DATA.
* CONSISTENT_WITH_AVAILABLE_DATA.
* INSUFFICIENT_EVIDENCE.
* CONTRADICTED_BY_AVAILABLE_DATA.
* NOT_EVALUATED.

The UI must clearly communicate the difference between these states.
</price_explanation_engine>
<local_market_intelligence>
Geographic strategy
Do not treat the entire city or country as a single uniform competitive market.
Support multiple geographic levels:

* Republic.
* Region.
* City.
* District.
* Neighborhood or mahalla.
* Store-level catchment area.

Administrative boundaries are useful for reporting, but they are not automatically economic market boundaries.
A store in Yashnobod may compete with stores located across an administrative district boundary.
Geographic data architecture
Evaluate and integrate appropriate technologies:

* PostgreSQL with PostGIS.
* H3 spatial indexing.
* GeoPandas.
* MapLibre GL JS.
* OpenStreetMap.
* OSRM or Valhalla routing when supported.

Reuse existing project infrastructure where appropriate.
Do not add geospatial infrastructure without inspecting actual location coverage.
Local market definition
Support configurable geographic analysis methods:

1. Administrative district.
2. Distance-based catchment.
3. Walking-time catchment.
4. Driving-time catchment.
5. Observed consumer-origin catchment where authorized data exists.
6. Product-specific economic market definition.

Allow the analyst to inspect multiple geographic definitions.
Use illustrative radius and travel-time assumptions only when clearly labeled.
Do not claim that an assumed radius is a verified economic market.
Local competition indicators
Calculate eligible indicators such as:

* Number of observed independent stores.
* Comparable product availability.
* Local price dispersion.
* Median local price.
* Store deviation from local benchmark.
* Changes in the observed local price index.
* Geographic overlap between competing stores.
* Distance to alternative observed sellers.

When sufficient representative transaction volumes or verified market shares exist, calculate concentration measures such as HHI.
Without such data, report only observed coverage or explicitly defined sample-based indicators.
Do not estimate true market shares from the number of mapped stores.
Geographic influence modeling
Where data permits, implement an estimated consumer choice model using:

* Travel distance or travel time.
* Product availability.
* Relative prices.
* Store characteristics.
* Consumer preferences.
* Alternative shopping locations.

Evaluate Huff gravity models or discrete-choice models.
All unobserved preference and attractiveness parameters must be labeled as assumptions.
Do not claim precise store influence without validation.
Geographic UI
Build an interactive operational map containing:

* Region and district selection.
* Observed store locations.
* Product-specific price layers.
* Price dispersion.
* Data coverage.
* Local comparison.
* Catchment inspection.
* Alternative store accessibility.
* Relevant market signals.

Do not create fictional store locations.
If precise store coordinates are unavailable, use legitimate district-level aggregate mapping.
Clearly distinguish actual store points from virtual simulation agents.
</local_market_intelligence>
<market_digital_twin>
Core product capability
Create a dedicated Market Simulation Laboratory.
It must be a real computational simulation system, not an animated visualization, a collection of sliders connected to hardcoded formulas, or an LLM pretending to simulate the economy.
The simulator must use eligible Market DNA parameter estimates and explicitly documented assumptions.
The model represents a data-calibrated virtual market, not a verified complete digital replica of Uzbekistan's economy.
Economic structure
Model the following connected layers where appropriate:

1. Macroeconomic environment.
2. Producers and importers.
3. UZEX and wholesale markets.
4. Distributors.
5. Retail chains and independent stores.
6. Local consumer demand.
7. Geographic competition.
8. Regulatory monitoring.

Select the required modeling complexity according to actual data and validation results.
Do not add unnecessary agent complexity merely to claim agent-based modeling.
Agent state
A retail agent may contain:

* Virtual agent identifier.
* Economic ownership identifier.
* Branch identifier.
* Geographic location.
* Product inventory.
* Procurement cost.
* Current price.
* Expected demand.
* Pricing strategy.
* Markup assumption.
* Price adjustment threshold.
* Cost pass-through coefficient.
* Response lag.
* Promotion state.
* Local competitor observations.
* Market DNA parameter references.

Keep simulated identities separate from real merchant identities.
Use actual merchant identities only when their use is authorized and the simulation purpose and assumptions are clearly represented.
Daily simulation lifecycle
Implement a deterministic event schedule.
Suggested sequence:

1. Update external economic factors.
2. Update producer and wholesale conditions.
3. Update procurement and distribution costs.
4. Update available inventory.
5. Estimate local consumer demand.
6. Evaluate each agent's pricing policy.
7. Apply price adjustment rules.
8. Execute simulated demand allocation.
9. Update inventories and financial state.
10. Persist simulated observations.
11. Run the actual surveillance and screening engine.
12. Record scenario truth and detected events.

Document event ordering and its effect on the simulation.
Prevent accidental dependence on arbitrary iteration order between agents.
Cost transmission
Define a defensible cost formation model.
For example:
C_i,k,t = procurement_cost_i,k,t + distribution_cost_i,k,t + operating_cost_allocation_i,k,t
External economic variables may influence these components.
Avoid independently applying exchange-rate shocks to every component when their effects have already been included in wholesale or procurement costs.
Use an explicit causal or structural dependency graph for scenario propagation.
Pricing rule
A possible target-price representation:
log(P_target_i,k,t) = log(C_i,k,t) + log(1 + markup_i,k,t)
The markup may depend on inventory, expected demand, competitive conditions, and agent strategy.
Actual prices should adjust through a configurable response process rather than automatically becoming equal to target prices every day.
A possible adjustment mechanism:
log(P_candidate_t) = log(P_previous) + λ_i × [log(P_target_t) − log(P_previous)]
Apply an adjustment threshold or menu-cost mechanism when appropriate.
Account for response delays, price rigidity, and asymmetric price changes.
Validate parameter ranges.
Do not assume this illustrative pricing rule is empirically established for Uzbekistan.
Consumer behavior
Implement a suitable demand model.
Possible approaches:

* Constant elasticity demand.
* Logit discrete choice.
* Geographic gravity demand allocation.
* Product substitution models.

An illustrative demand equation:
Q(P) = Q_0 × (P / P_0)^ε
Where ε is the assumed or estimated own-price elasticity.
Do not assume essential goods have zero elasticity.
Account for substitution between comparable products and stores where supported.
Treat demand, substitution, and consumer preference parameters as assumptions unless credible empirical estimates exist.
Scenario controls
Provide an interactive scenario editor supporting:

* USD/UZS increase or decrease.
* Inflation acceleration or deceleration.
* Wholesale price shocks.
* Offered supply changes.
* Import cost changes.
* Fuel and transportation changes.
* Tax or tariff changes.
* Seasonal demand.
* Ramadan and Navruz-related demand assumptions.
* Supply interruption.
* New competitor entry.
* Competitor closure.
* Local demand changes.
* Different price adjustment behaviors.
* Independent or coordinated pricing test conditions.

Define every input as an absolute value, percentage change, percentage-point change, or time-dependent trajectory.
Never use ambiguous shock units.
For inflation scenarios, define precisely how the inflation assumption enters the model through costs, demand, or other documented mechanisms.
Do not apply the same macroeconomic shock multiple times.
Comparative simulation
Every meaningful scenario should support:

* Baseline run.
* Modified scenario run.
* Same initial conditions.
* Matched random streams where practical.
* Identical observation horizons.
* Difference calculation.
* Parameter sensitivity analysis.

Store the complete scenario configuration.
Support repeated runs using deterministic seeds.
Where uncertainty is significant, run parameter ensembles or Monte Carlo simulations.
Show scenario intervals rather than unjustified precise forecasts.
Counterfactual analysis
Allow analysts to examine alternative price paths under specified assumptions.
For example:
What might happen if the exchange rate increases by 10% while other explicitly defined factors follow the baseline scenario?
What might happen if a major wholesale supply source reduces its available quantity?
How might virtual stores with different pricing profiles respond?
What happens if an additional independent competitor enters the local market?
Do not represent counterfactual simulations as predictions of actual future prices unless the predictive model has been independently validated for that purpose.
</market_digital_twin>
<simulation_calibration_and_validation>
The simulator's credibility depends on how it is calibrated, validated, and presented.
Do not assume calibration against aggregate prices validates individual seller behavior.
Available empirical anchors
Use actual verified observations where available:

* SIAT for long-term aggregate price trends and seasonality.
* UZEX for observed wholesale price distributions and historical movements.
* Central Bank exchange rates for actual currency trajectories.
* Retail price monitoring for observed category-level and chain-level movements.
* District observations for available geographic price dispersion.
* NarxBozor for limited directly comparable product observations.

Do not use fabricated organizer transaction values as empirical market calibration evidence.
Parameter registry
Maintain a versioned registry for every simulation parameter.
Include:

* Parameter name.
* Agent or model scope.
* Value or probability distribution.
* Source.
* Estimation method.
* Valid range.
* Calibration date.
* Identifiability status.
* Sensitivity.
* Uncertainty.

Classify parameters as:

* Directly observed.
* Estimated from empirical data.
* Borrowed from external research.
* Explicit scenario assumption.
* Unidentified.

Calibration methods
Evaluate:

* Method of simulated moments.
* Approximate Bayesian computation.
* Maximum likelihood where appropriate.
* Robust regression.
* Parameter optimization.
* Sensitivity analysis.

Select methods according to available observations and parameter identifiability.
Do not optimize dozens of unidentifiable parameters against a single aggregate time series.
Retain multiple plausible parameter configurations when the available data cannot uniquely identify the underlying behavior.
Validation targets
Validate relevant observable properties:

* Monthly aggregate price distributions.
* Price growth distributions.
* Seasonal patterns.
* Wholesale price movements.
* Regional price dispersion.
* Chain-level observation differences.
* Available pass-through behavior.

Daily seller price-change frequency may only be empirically validated using appropriate daily seller-level data.
If such data is unavailable, report this property as a scenario assumption rather than a validated stylized fact.
Separation of calibration and evaluation
Use independent time windows.
Separate parameter tuning from held-out validation.
Use independent synthetic scenario seeds for detector development and testing.
Avoid tuning the simulator solely to produce events detectable by the existing screening algorithm.
Measure uncertainty caused by insufficient data and alternative model assumptions.
Do not report simulated detection performance as real-world cartel detection accuracy.
</simulation_calibration_and_validation>
<cartel_screening_and_detector_validation>
Preserve and improve the existing cartel screening engine.
Do not remove validated existing detection algorithms.
The simulator must feed the same production detection pipeline used for eligible observed data.
Implement controlled evaluation scenarios representing:

* Competitive common cost shocks.
* Independent price increases.
* Market-wide seasonal demand increases.
* Chain-wide centralized pricing.
* Simultaneous promotion endings.
* Missing observations.
* Product mismatch.
* Price leadership.
* Repeated unusual parallel movements.
* Supply disruptions.
* Contaminated or invalid records.
* Synthetic coordination events.

Maintain a hidden scenario truth table accessible to the evaluation system but not to detector features.
The truth table must distinguish:

* Scenario mechanism.
* Affected virtual agents.
* Independent economic owners.
* Product.
* Geographic scope.
* Event start and end.
* Expected analytical classification.

Measure:

* Precision@5.
* Recall@20.
* Event-level precision.
* Event-level recall.
* Detection delay.
* False signals during common market shocks.
* False signals from same-owner branches.
* Robustness to missing observations.
* Sensitivity to parameter changes.

Compare the existing detector against simpler statistical baselines and optional ML enhancements.
Do not assume machine learning is superior without measured evidence.
Retain the most defensible analytical methods.
Do not optimize the product to facilitate real-world anticompetitive coordination.
Synthetic coordination scenarios exist solely for regulatory detector validation and economic research.
</cartel_screening_and_detector_validation>
<consumer_impact_engine>
Implement a Consumer Impact Analysis module connected to the simulation engine.
Distinguish simulated excess expenditure from real-world legally established damages.
For paired baseline and scenario runs, calculate a fixed-quantity expenditure difference where meaningful:
Impact_fixed_quantity = Σ[(P_scenario − P_baseline) × Q_reference]
When demand changes endogenously, separately calculate:

* Actual simulated expenditure.
* Simulated quantity changes.
* Fixed-basket cost difference.
* Consumer surplus changes where the demand model supports them.
* Uncertainty intervals.

Use the same explicitly defined counterfactual scenario for comparisons.
Do not confuse reduced consumption with reduced consumer harm.
Do not label aggregate price movements as cartel overcharges without an independently established counterfactual and supporting evidence.
Do not invent real market sales volumes or household consumption quantities.
Where actual volumes are unavailable, provide:

* Per-unit impact.
* Illustrative basket impact.
* Clearly labeled simulated expenditure.
* Sensitivity to assumed demand and elasticity.

Show results by product, time period, geographic scope, and scenario.
Every displayed consumer impact value must be reproducible from stored simulation outputs.
</consumer_impact_engine>
<exchange_auction_intelligence>
Create a separate analytical module for UZEX exchange behavior.
Inspect the actual available transaction schema.
Distinguish executed transactions from complete auction bid histories.
If data includes only completed transactions, support eligible analyses such as:

* Winning buyer concentration within the observed sample.
* Repeated transaction relationships.
* Enterprise-product price movements.
* Starting-to-final price differences.
* Transaction volume distribution.
* Broker participation.
* Observed winner sequences.
* Supply changes.

Do not claim to detect losing cover bids or bid rotation conclusively without the corresponding bid-level data and auction participation records.
If a verified bid-level dataset becomes available, evaluate established bid-rigging screening techniques.
The synthetic auction simulator may generate controlled bid-level evaluation fixtures separately.
Keep synthetic auction experiments separate from actual exchange market analytics.
Do not merge spot, forward, futures, English, reverse, and double auction observations without respecting their economic and contractual differences.
</exchange_auction_intelligence>
<product_information_architecture>
Refactor the existing product navigation around the new operational workflow.
Preserve existing route compatibility where appropriate.
The revised product areas should include:
1. Monitoring Center
Purpose: provide an operational overview of essential goods and exchange-listed commodity movements.
Show recent price events, ongoing increase episodes, observed supply changes, relevant economic indicators, investigation priorities, and data freshness.
Use actual data-derived information.
2. UZEX Surveillance
Purpose: replace manual daily spreadsheet monitoring.
Provide a high-density enterprise-product-date matrix.
Support:

* Product registry filtering.
* Enterprise filtering.
* Historical dates.
* Daily prices.
* Price changes.
* Consecutive increases.
* Episode highlighting.
* Cumulative increases.
* Sorting.
* Source inspection.
* Investigation creation.
* Excel-compatible export.

Red highlighting must represent a documented analytical condition, not a decorative effect.
3. Essential Goods
Provide a dedicated monitored product registry and product intelligence workspace.
Show observed wholesale and retail dynamics, historical prices, regional differences, product specifications, and source coverage.
4. Enterprises and Market DNA
Provide enterprise and store profiles.
Allow the analyst to inspect historical behavior, price adjustment episodes, factor sensitivities, uncertainty, ownership, benchmark deviations, and available local market context.
5. Price Explanation
Provide a dedicated workflow for understanding significant observed price events.
Include observed versus expected price, available economic drivers, model residuals, alternative explanations, and original evidence.
This capability should also be accessible directly from monitoring alerts.
6. Local Market Intelligence
Provide district, neighborhood, and catchment-level analytical exploration.
Use real geography and verified observations.
7. Market Simulator
Provide an independent, fully interactive simulation laboratory.
Include:

* Scenario editor.
* Economic factor controls.
* Agent population configuration.
* Market DNA parameter selection.
* Baseline selection.
* Simulation horizon.
* Random seed.
* Uncertainty configuration.
* Run management.
* Playback.
* Comparison.
* Sensitivity analysis.
* Detector evaluation.
* Consumer impact.

8. Investigations
Preserve evidence-backed investigation workflows, review decisions, analyst notes, assignments, reports, and audit history.
9. AI Analyst
Preserve the standalone Anthropic Claude-powered analytical workspace.
It must remain independently navigable.
Connect it to the new engines through secure analytical tools.
10. Data and Methodology
Provide dataset inventory, source coverage, ingestion, data quality, regulatory registry versions, model documentation, calibration details, parameter provenance, and integration status.
Do not create empty navigation destinations.
Integrate each area into a coherent user journey.
</product_information_architecture>
<frontend_workflows_and_visual_direction>
Maintain the previously established professional design system.
This product must feel like a mature institutional financial intelligence platform.
Do not transform the new modules into generic AI SaaS pages.
UZEX monitoring interface
Use a high-density monitoring matrix inspired by the actual spreadsheet workflow.
Important capabilities:

* Sticky enterprise identifiers.
* Sticky date headers.
* Virtualized rows and columns for large datasets.
* Conditional price-change highlighting.
* Consecutive episode grouping.
* Inline sparklines from real data.
* Sortable metrics.
* Keyboard navigation.
* Linked detail inspector.
* Export matching the currently applied filters.

Clicking an increase episode should open a detailed analytical investigation, not merely a generic modal.
Market DNA interface
Use a structured profile layout.
Show observed and estimated parameters with explicit provenance.
Prioritize:

* Price history.
* Benchmark comparison.
* Parameter confidence.
* Adjustment behavior.
* Economic sensitivity curves.
* Data coverage.
* Geographic context.

Do not turn Market DNA into a decorative futuristic identity screen.
Price Explanation interface
Implement appropriate visualizations:

* Observed versus expected price.
* Prediction intervals.
* Economic factor timelines.
* Residual movements.
* Change-point markers.
* Attribution waterfall only when valid decomposition exists.
* Alternative explanation evidence.

The interface must make it obvious which factors are observed, estimated, assumed, or unavailable.
Simulation interface
Create a professional analytical control environment.
A possible layout:
Left: economic scenario controls and assumptions.
Center: interactive market response charts and playback.
Right: selected agent or geographic market inspection, model assumptions, and uncertainty.
Allow baseline-versus-scenario comparisons.
Support a time scrubber and controlled playback of already computed simulation states.
Playback animation must not fabricate additional simulation observations.
Do not force an identical layout if the existing application supports a better workflow.
Visual quality constraints
Do not use:

* Generic AI geometric decorations.
* Glowing orbs.
* Decorative network backgrounds.
* Excessive gradients.
* Glassmorphism.
* Random illustrations.
* Oversized rounded cards.
* Repetitive bento layouts.
* Unnecessary shadows.
* Artificial charts.
* Decorative motion unrelated to analysis.

Preserve disciplined corner-radius tokens.
Prefer compact 4–8 px radii for controls and operational panels where appropriate.
Use flat analytical surfaces, subtle borders, professional typography, aligned numerical values, readable tables, and meaningful visual density.
Use red for genuine monitoring warnings, not arbitrary aesthetic emphasis.
Maintain accessible color contrast and non-color indicators.
Use ECharts and existing visualization infrastructure for actual analytical charts.
Use Motion for restrained functional transitions.
Preserve the existing State Emblem WebGL intro and its separate creative motion direction.
Do not introduce cinematic effects into the daily operational dashboard.
</frontend_workflows_and_visual_direction>
<claude_ai_analyst_extensions>
Preserve the previously specified real Anthropic Claude API integration.
Extend its authorized analytical tool registry to include:

* get_regulatory_product_registry
* get_uzex_daily_monitoring
* get_enterprise_price_history
* get_price_increase_episodes
* get_offered_supply_history
* inspect_market_dna
* compare_market_dna_profiles
* estimate_price_explanation
* compare_economic_factors
* inspect_local_market
* compare_geographic_markets
* build_simulation_specification
* validate_simulation_specification
* run_market_simulation
* compare_simulation_runs
* get_simulation_uncertainty
* calculate_consumer_impact
* retrieve_supporting_evidence

Register only implemented and authorized tools.
Claude must not generate numerical simulations in natural-language text.
Claude may translate an analyst's question into a strict, validated scenario specification.
Example:
“What happens to sugar prices in Yashnobod if USD/UZS increases by 10% and wholesale supply decreases?”
Claude should:

1. Resolve the product and geographic scope.
2. Determine available empirical parameters.
3. Identify necessary assumptions.
4. Create a typed scenario specification.
5. Validate factor dependencies.
6. Present the proposed scenario parameters for confirmation where appropriate.
7. Invoke the real simulation service.
8. Retrieve computed results.
9. Explain findings with interactive charts.
10. Distinguish scenario outcomes from observed market facts.

Do not allow Claude to silently invent model coefficients, store-level DNA, consumer demand, or geographic influence.
Claude must use actual backend calculations and evidence references.
Keep the simulation laboratory usable without Claude.
</claude_ai_analyst_extensions>
<technical_architecture>
Adapt the following domain modules to the existing backend architecture:

* regulatory_registry
* source_ingestion
* data_integrity
* product_resolution
* enterprise_resolution
* uzex_surveillance
* retail_surveillance
* market_dna
* price_explanation
* geographic_intelligence
* simulation_engine
* calibration_engine
* scenario_evaluation
* consumer_impact
* investigation_management
* ai_analyst
* evidence_management

Use the existing Python 3.12, FastAPI, PostgreSQL, DuckDB, pandas, SciPy, statsmodels, scikit-learn, and ruptures stack where appropriate.
Evaluate NumPy, Numba, Mesa, Optuna, PostGIS, H3, GeoPandas, and SALib only when they provide concrete value.
Prefer vectorized simulation and analytical processing over unnecessary Python object overhead.
For a workload such as 300 virtual sellers × 30 products × 730 days, evaluate memory usage, computational complexity, output storage, and execution time using actual benchmarks.
Do not claim a specific simulation throughput without measurement.
Use asynchronous jobs for expensive calibration and simulation runs.
Support job cancellation, progress reporting, failure recovery, and reproducible configuration.
Store large analytical artifacts efficiently.
Avoid introducing microservices purely for architectural complexity.
</technical_architecture>
<data_model>
Extend the existing schema with appropriate entities.
Potential entities include:

* RegulatoryProductEntry.
* ProductClassification.
* Enterprise.
* EconomicOwner.
* StoreBranch.
* GeographicMarket.
* CatchmentDefinition.
* PriceObservation.
* SupplyObservation.
* EconomicFactorObservation.
* PriceEpisode.
* MonitoringSignal.
* MarketDNAProfile.
* MarketDNAParameter.
* ExplanationRun.
* ExplanationFactor.
* ModelVersion.
* CalibrationRun.
* ParameterSet.
* SimulationScenario.
* ScenarioShock.
* SimulationRun.
* VirtualAgent.
* SimulationObservation.
* ScenarioTruthEvent.
* DetectorEvaluationRun.
* ConsumerImpactResult.
* EvidenceReference.

Every analytical output must preserve:

* Dataset version.
* Source lineage.
* Algorithm version.
* Parameter version.
* Applicable time period.
* Market definition.
* Observation or simulation classification.
* Execution timestamp.
* Reproducibility metadata.

Do not overwrite historical analytical results when parameters or models change.
Use versioning and immutable investigation evidence snapshots.
</data_model>
<api_contract>
Implement or extend typed API endpoints consistent with existing conventions.
Suggested endpoints:
GET /regulatory/products
GET /surveillance/uzex/matrix
GET /surveillance/uzex/enterprises/{id}
GET /surveillance/price-episodes
GET /surveillance/signals/{id}
GET /essential-goods/{id}/analytics
GET /market-dna/{entity_id}
POST /market-dna/estimate
GET /market-dna/profiles/{id}/parameters
POST /price-explanations
GET /price-explanations/{id}
GET /geographic-markets
GET /geographic-markets/{id}/competitors
POST /geographic-markets/catchments
POST /simulation/scenarios
POST /simulation/scenarios/{id}/validate
POST /simulation/runs
GET /simulation/runs/{id}
GET /simulation/runs/{id}/results
GET /simulation/runs/{id}/observations
POST /simulation/runs/{id}/cancel
POST /simulation/compare
POST /calibration/runs
GET /calibration/runs/{id}
POST /detector-evaluations
GET /detector-evaluations/{id}
GET /simulation/runs/{id}/consumer-impact
These endpoints are architectural suggestions.
Reuse compatible existing contracts.
Do not duplicate functionality unnecessarily.
Enforce authorization, validation, pagination, query limits, and structured error handling.
All results must explicitly identify whether they represent observed, estimated, synthetic, or simulated information.
</api_contract>
<implementation_sequence>
Organize execution according to technical dependencies.
Do not implement the visual simulation laboratory before its computational engine exists.
Stage A — Repository and source audit
Inspect the repository and actual datasets.
Verify regulatory product registries and source capabilities.
Create source inventory and migration plan.
Identify existing functionality that should be preserved.
Stage B — Operational surveillance
Implement the regulatory registry, product mapping, UZEX ingestion, enterprise-product grouping, price episodes, and daily monitoring matrix.
Verify real observed data.
Stage C — Market DNA and economic explanation
Implement eligible pricing profiles, economic sensitivity estimation, benchmark logic, observed-versus-expected price analysis, and evidence traceability.
Stage D — Geographic intelligence
Implement available district-level analytics and defensible store-level geographic modeling where actual location information supports it.
Stage E — Simulation engine
Implement scenario schemas, economic agents, calibration parameters, baseline comparison, deterministic execution, uncertainty analysis, and persistence.
Connect the existing detector to the simulation pipeline.
Stage F — Product integration
Implement the complete simulation laboratory, linked Market DNA views, explanation workflows, local market workspace, and consumer impact analysis.
Stage G — Claude extension
Connect the standalone AI Analyst to the new analytical tools and scenario specification workflow.
Stage H — Verification and refinement
Verify analytical correctness, data classifications, security, performance, visual quality, and complete operational workflows.
Proceed through implementation rather than stopping at a roadmap.
Do not replace unresolved external data requirements with fabricated production functionality.
</implementation_sequence>
<mandatory_verification>
Create automated tests covering:
Surveillance

* Correct daily price changes.
* Cumulative episode changes.
* Consecutive increase detection.
* Missing trading dates.
* Stable prices.
* Price reductions.
* Duplicate observations.
* Invalid product matching.
* Incorrect measurement units.
* Supply reduction signals.

Market DNA

* Correct observation frequency.
* Insufficient history.
* Parameter estimation.
* Model versioning.
* Independent ownership handling.
* No individual-store inference from aggregate observations.
* Out-of-sample validation.
* Parameter provenance.

Economic explanation

* Common market shocks.
* Correlated external variables.
* Incorrect benchmark membership.
* Missing internal cost data.
* Model residual calculations.
* Uncertainty representation.
* Prevention of double counting.

Local market intelligence

* District-level filtering.
* Geographic boundary crossing.
* Missing store coordinates.
* Shared ownership.
* Catchment calculation.
* Prevention of unsupported market-share claims.

Simulation

* Deterministic seeds.
* Repeatable baseline runs.
* Matched scenario comparisons.
* Valid shock units.
* Positive and negative economic shocks.
* Agent adjustment lags.
* Price rigidity.
* Inventory consistency where modeled.
* Prevention of invalid negative prices or quantities.
* Parameter sensitivity.
* Simulation cancellation.
* Output provenance.

Detector evaluation

* Common shocks.
* Independent price changes.
* Coordinated synthetic events.
* Promotion effects.
* Same-owner branches.
* Missing observations.
* Hidden truth separation.
* Correct evaluation metrics.

Consumer impact

* Counterfactual comparison.
* Consistent price and quantity units.
* Fixed-basket calculations.
* Missing demand data.
* Clear synthetic or simulated labeling.

Frontend
Inspect actual rendered screens using browser automation.
Verify:

* Monitoring matrix.
* Market DNA profiles.
* Price explanation charts.
* Geographic filters.
* Simulation editor.
* Simulation playback.
* Baseline comparison.
* Evidence inspection.
* Export consistency.
* AI Analyst integration.
* Loading and error states.
* Accessibility.
* Responsive layouts.
* Professional visual quality.

Run all relevant builds, migrations, unit tests, integration tests, end-to-end tests, security checks, and performance benchmarks.
Do not invent verification results.
</mandatory_verification>
<definition_of_done>
The strategic product evolution is complete when:

1. The monitored product registry is based on verified regulatory information.
2. Actual UZEX observations can be ingested and inspected.
3. The daily spreadsheet monitoring workflow is automated.
4. Price increase episodes are reproducible and evidence-backed.
5. Market DNA profiles contain defensible observed or estimated parameters.
6. Price explanations distinguish supported factors from unresolved hypotheses.
7. Geographic intelligence supports appropriate local market analysis.
8. The simulation laboratory executes an actual economic model.
9. Baseline and modified scenarios can be compared reproducibly.
10. Simulated observations can be processed by the real detection engine.
11. Detector performance can be compared against hidden scenario truth.
12. Consumer impact calculations are mathematically correct and appropriately qualified.
13. Claude can invoke real analytical services and validated simulations.
14. Actual, estimated, synthetic, and simulated information remain clearly separated.
15. All operational charts originate from actual computational results.
16. The interface meets the established professional design requirements.
17. Relevant tests and verification have been executed successfully.
18. External data prerequisites and unidentified parameters are represented honestly.

A static dashboard, hardcoded Market DNA profile, fake simulation slider, generic chatbot, or decorative map is not an acceptable implementation.
</definition_of_done>
<final_execution>
Begin by inspecting the existing repository and `uzexfinal` directory.
Understand the previous implementation and preserve working functionality.
Verify the regulatory product registries.
Refactor the system around the new operational requirements.
Automate actual UZEX surveillance.
Implement the Market DNA and Price Explanation engines.
Build local competition intelligence.
Implement and validate the economic simulation engine.
Connect all analytical components into the actual product.
Extend the existing Claude integration.
Inspect real rendered interfaces.
Verify mathematical correctness, data lineage, analytical limitations, security, and performance.
Fix discovered internal engineering defects.
Do not stop after generating documentation, architecture proposals, visual concepts, or placeholder interfaces.
Deliver the implemented product evolution inside the existing repository.
</final_execution>

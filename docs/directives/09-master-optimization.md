# Directive 09: master optimization (verbatim)

Pasted by the user on 2026-12-03 with these words: "NAMUNA ni yashir, maskot nomi Mezon bo'lsin. bizda quyidagicha optimalasthirish promt bor promtga tolaqonli amal qil" (hide NAMUNA, the mascot is named Mezon; we have the following optimization prompt, follow it fully). Text below the rule is the user's paste, unchanged.

---

MASTER OPTIMIZATION DIRECTIVE — COMPETITION INTELLIGENCE PLATFORM
1. ROLE AND EXECUTION MANDATE
Act as a Principal Software Architect, Staff Product Engineer, Senior Industrial Organization Economist, Data Engineering Lead, Applied AI Engineer, Performance Engineer, and Principal Product Designer.
Your objective is to optimize, consolidate, strengthen, and complete the existing competition intelligence platform as a coherent production-grade product.
This is not a request for another architecture proposal, generic audit report, experimental prototype, or collection of disconnected features.
You are responsible for actual implementation, integration, verification, and refinement.
Preserve the existing product identity and working functionality.
Do not restart the project.
Do not introduce unnecessary infrastructure, duplicated analytical engines, or additional navigation pages merely to demonstrate feature count.
Optimize the entire product around the real operational needs of competition authority employees.
2. STRATEGIC PRODUCT POSITIONING
Our product must not become another NarxStat, price comparison website, generic monitoring dashboard, or AI chatbot.
The product's central value proposition is:
Observe → Explain → Investigate → Simulate → Evaluate.
Its primary capabilities are:

* Essential Goods Surveillance.
* UZEX Enterprise Monitoring.
* Retail Market Data Intelligence.
* Market DNA.
* Investigation Hypothesis Engine.
* Price Explanation Engine.
* Local Market Intelligence.
* Market Digital Twin.
* Consumer Impact Analysis.
* Claude-powered Generative Analytics.

These capabilities must function as one connected system rather than independent experimental modules.
An employee must be able to move from an observed price increase to its economic context, enterprise behavior, competing explanations, supporting evidence, counterfactual simulation, and investigation decision without manually reconstructing the analytical context on each screen.
3. INTERNATIONAL PRODUCT REFERENCES
Conduct a focused functional and technical audit of the following products using their official documentation and publicly accessible demonstrations.
PosoKanei and Keyvoto
https://posokanei.gov.gr/
https://keyvoto.com/
Extract relevant principles from:

* Automated retail price collection.
* Product identity and GTIN matching.
* Product availability monitoring.
* Promotion monitoring.
* Historical price comparison.
* Alternative product discovery.
* International price benchmarking.
* Retail data normalization.
* Product information management.
* Retailer integration infrastructure.

Nasdaq Market Surveillance
https://www.nasdaq.com/products/fintech/surveillance/market-surveillance
Extract relevant principles from:

* Investigation Canvas.
* Evidence Cards.
* Entity Activity View.
* Market Replay.
* Alert Calibration.
* Analyst workflows.
* Explainable investigation intelligence.

Hellenic Competition Commission
https://www.epant.gr/
Investigate its Data Analytics and Economic Intelligence Platform.
Extract relevant principles for competition authority workflows, consumer goods monitoring, economic analysis, and investigation prioritization.
Existing Uzbekistan platforms
https://narx.stat.uz/
https://raqobat.gov.uz/
https://www.uzex.uz/
https://lex.uz/uz/docs/3409608
Use these platforms as regulatory, economic, and data infrastructure references.
Do not copy their interfaces or branding.
Do not assume undocumented functionality exists.
Do not claim competitor capabilities that cannot be verified.
Translate research findings into concrete implementation decisions.
4. EXISTING REPOSITORY AUDIT
Before introducing new functionality, inspect the complete relevant repository.
Review:

* CLAUDE.md.
* Existing implementation reports.
* Backend architecture.
* Frontend routes and components.
* Database schemas and migrations.
* API contracts.
* Existing data ingestion pipelines.
* Analytical engines.
* Simulation implementation.
* Market DNA.
* Investigation Hypothesis Engine.
* Claude API integration.
* Charting infrastructure.
* Geographic infrastructure.
* Authentication and authorization.
* Existing design system.
* Existing animated 3D assets.
* Automated tests.
* Deployment configuration.

Locate and inspect the `uzexfinal` directory.
Identify:

* Working functionality.
* Incomplete functionality.
* Duplicate services.
* Disconnected features.
* Hardcoded analytical values.
* Mock production responses.
* Incorrect assumptions.
* Unnecessary dependencies.
* Expensive queries.
* Repeated calculations.
* Poorly structured components.
* Visual inconsistencies.
* Security weaknesses.
* Missing tests.

Create a concise implementation matrix:

* VERIFIED_WORKING
* PARTIALLY_IMPLEMENTED
* BROKEN
* MISSING
* EXTERNAL_PREREQUISITE

Record the current implementation state based on code inspection and actual execution.
Do not treat documentation claims as proof that functionality works.
Proceed immediately from audit findings into corrective implementation.
5. DATA FOUNDATION OPTIMIZATION
The reliability of this product depends on its data infrastructure.
Treat data engineering as a primary product capability.
Maintain explicit separation between:

* Observed public data.
* Observed authorized data.
* Aggregate statistics.
* Estimated economic parameters.
* Synthetic evaluation datasets.
* Simulation results.

The approximately 500,000 organizer-provided exchange transaction records are synthetic.
Never use them as empirical evidence about actual enterprises, market shares, prices, or transaction volumes in Uzbekistan.
Preserve real observations from available UZEX, SIAT, Central Bank, NarxStat, Narxtahlil, and other verified sources.
Do not assume that every file inside `uzexfinal` represents authentic market observations.
Inspect actual data provenance.
Implement or consolidate:

* Source registry.
* Dataset versioning.
* Immutable raw storage.
* Schema validation.
* Product normalization.
* Enterprise resolution.
* Deduplication.
* Source lineage.
* Data-quality assessment.
* Incremental ingestion.
* Data freshness monitoring.
* Quarantine management.
* Reproducible analytical processing.

All downstream engines must consume the same validated canonical data contracts.
Eliminate inconsistent calculations caused by individual modules maintaining separate interpretations of the same source data.
6. RETAIL MARKET DATA INTELLIGENCE ENGINE
Introduce a unified retail intelligence infrastructure inspired by PosoKanei and Keyvoto.
Do not simply create another retail monitoring page.
The engine must solve the underlying problem of collecting reliable, comparable, repeated product-level observations.
6.1 Automated Retail Collection
Investigate legally accessible Uzbekistan supermarket websites, retailer product catalogs, documented APIs, public price feeds, and authorized data exports.
Evaluate sources based on:

* Product coverage.
* Geographic coverage.
* Store or chain identification.
* Product identifiers.
* Historical availability.
* Price accuracy.
* Promotion information.
* Availability status.
* Collection frequency.
* Usage permissions.
* Technical stability.

Implement adapters only for verified sources.
Prefer documented APIs and authorized feeds over fragile browser scraping.
Use public web collection only where permitted.
Implement:

* Scheduled collection.
* Incremental processing.
* Historical snapshots.
* Request rate controls.
* Retry and backoff.
* Schema change detection.
* Collection health.
* Failure recovery.
* Duplicate handling.
* Source-specific validation.

A price catalog collected today is not a historical dataset.
Begin accumulating authentic historical observations from the first successful collection.
Never fabricate historical prices to fill missing periods.
6.2 Canonical Retail Observation
Support the following fields when available:

* observation_id
* source_id
* retailer_id
* independent_owner_id
* branch_id
* geographic_scope
* product_id
* source_sku
* GTIN
* brand
* product_name
* package_quantity
* package_unit
* regular_price
* promotional_price
* normalized_unit_price
* currency
* availability_status
* promotion_status
* observed_at
* collected_at
* source_reference
* quality_status
* data_origin

Distinguish chain-level catalog prices from actual branch-level prices.
Do not invent branch locations or assign a national catalog price to every branch without evidence.
Distinguish listed prices from executed retail transaction prices.
6.3 Product Identity Engine
Build robust product identity resolution.
Use deterministic matching first:

* Valid GTIN or barcode.
* Verified product codes.
* Brand.
* Product variant.
* Package quantity.
* Measurement unit.
* Product specification.

Use multilingual fuzzy matching or embeddings only where deterministic identifiers are insufficient.
Support Uzbek Latin, Uzbek Cyrillic, and Russian product descriptions.
Maintain separate relationship types:

* EXACT_PRODUCT_MATCH
* COMPARABLE_UNIT_PRICE
* CATEGORY_ALTERNATIVE
* POTENTIAL_SUBSTITUTE
* UNRESOLVED_MATCH

Do not merge different products solely because their names are similar.
Ambiguous product matches must enter a review workflow.
Preserve original source descriptions.
Measure matching precision using manually reviewed validation samples.
6.4 Product Availability Intelligence
Track observed product availability over time.
Possible states:

* AVAILABLE
* UNAVAILABLE
* LIMITED_AVAILABILITY
* NOT_LISTED
* UNKNOWN
* COLLECTION_FAILED

Do not treat a failed source request as evidence that a product is unavailable.
Do not treat online availability as verified physical inventory.
Analyze:

* Availability changes.
* Repeated product disappearance.
* Geographic availability differences.
* Availability changes preceding price events.
* Product assortment changes.
* Observed supply-related patterns.

Integrate availability evidence into the Investigation Hypothesis Engine.
A simultaneous availability decline and price increase may support further investigation of supply conditions, but does not independently establish deliberate supply restriction.
6.5 Promotion Intelligence
Track:

* Regular prices.
* Promotional prices.
* Promotion start and end dates.
* Discount magnitude.
* Historical reference prices.
* Return to regular price.
* Repeated discount patterns.

Distinguish ordinary promotion expiration from structural price increases.
Implement historical reference-price comparisons.
Potentially misleading discount patterns must be presented as review signals, not automatic legal violations.
Integrate promotion state into Market DNA, price anomaly detection, and competing economic explanations.
6.6 Product Substitution Intelligence
Build a defensible product relationship model.
Identify comparable alternatives using:

* Product category.
* Product specifications.
* Measurement units.
* Intended consumption.
* Price level.
* Availability.
* Geographic accessibility.

Distinguish product similarity from empirically established consumer substitution.
Do not derive cross-price elasticity directly from product text embeddings.
Integrate substitution assumptions into the Market Digital Twin.
Allow sensitivity analysis across alternative elasticity assumptions.
6.7 International Benchmark Intelligence
Where credible and comparable international data exists, support price benchmarking across relevant markets.
Potential comparison markets include Kazakhstan, Kyrgyzstan, and other economically relevant countries.
Account for:

* Product specifications.
* Package quantity.
* Currency conversion.
* Observation dates.
* VAT treatment.
* Wholesale versus retail differences.
* Logistics.
* Product quality.
* Purchasing power where relevant.

Never classify a domestic price as excessive solely because it exceeds a foreign price.
Do not introduce international comparisons that lack defensible product matching or accessible verified data.
7. UZEX SURVEILLANCE OPTIMIZATION
Preserve and improve the existing automated daily monitoring workflow.
Prioritize legally defined exchange-listed commodities and socially significant goods.
Maintain versioned regulatory product registries.
Optimize:

* Enterprise-product grouping.
* Daily price history.
* Consecutive increase detection.
* Cumulative growth.
* Structural price changes.
* Offered supply monitoring.
* Transaction volume monitoring.
* Starting versus executed prices.
* Repeated parallel movements.
* Market benchmarks.
* Evidence-backed alert generation.

Ensure correct treatment of trading calendars and missing observations.
Do not treat minimum, maximum, initial, average, and executed prices as interchangeable.
Where only completed transaction records exist, do not claim access to complete auction participation or losing bids.
Preserve the high-density monitoring matrix replacing the employees' manual Excel workflow.
Make the matrix directly actionable.
Selecting a suspicious price episode must open its investigation context with the relevant enterprise, product, dates, benchmark, and supporting observations already resolved.
8. MARKET DNA OPTIMIZATION
Transform Market DNA into a central analytical asset shared by all relevant engines.
The profile scope must include:
Independent owner × Enterprise or branch × Comparable product × Geographic market × Time period.
Distinguish wholesale enterprise DNA, retail store DNA, chain-level profiles, aggregate market profiles, and virtual simulation agents.
Optimize the extraction and estimation of:

* Price change frequency.
* Typical adjustment magnitude.
* Price rigidity.
* Upward and downward price behavior.
* Benchmark deviation.
* Wholesale sensitivity.
* Exchange-rate sensitivity.
* Response lag.
* Asymmetric pass-through.
* Promotion behavior.
* Availability patterns.
* Local competitor response.
* Repeated unusual synchronization.

Every parameter must expose its methodology, source, observation coverage, uncertainty, and version.
Use explicit parameter states:

* OBSERVED
* ESTIMATED
* ASSUMED_FOR_SIMULATION
* NOT_IDENTIFIABLE

Do not generate complete-looking profiles with fabricated values.
Sparse data must produce partial profiles rather than false precision.
Reuse the same Market DNA parameter sets in price explanation, simulation, and investigation workflows.
9. INVESTIGATION HYPOTHESIS ENGINE OPTIMIZATION
Make the Investigation Hypothesis Engine the operational core of the product.
Every eligible significant market event should support systematic evaluation of competing explanations.
Integrate evidence from:

* Wholesale prices.
* Exchange rates.
* Inflation.
* Available supply.
* Product availability.
* Promotion changes.
* Product identity.
* Seasonal demand.
* Enterprise-specific behavior.
* Common ownership.
* Local market structure.
* Auction mechanisms.
* Data integrity.
* Residual price synchronization.

Implement shared evidence references to prevent repeated computations and double counting.
Maintain distinct assessment states for:

* Supporting evidence.
* Mixed evidence.
* Contradicting evidence.
* Insufficient information.
* Not applicable.
* Not evaluated.

Missing data must never be interpreted as proof against a hypothesis.
Support multiple plausible explanations simultaneously.
For every material unresolved hypothesis, identify the exact additional evidence needed to distinguish competing mechanisms.
Integrate these evidence requests into the analyst's investigation workflow.
Do not let Claude arbitrarily determine hypothesis assessment states.
Use validated statistical and deterministic evaluators.
Optimize the complete investigation flow:
Alert → Market Event → Hypotheses → Analytical Tests → Evidence → Missing Information → Next Action.
10. ECONOMIC EXPLANATION AND COUNTERFACTUAL MODELING
Optimize the observed-versus-expected price modeling infrastructure.
Use defensible historical baselines and appropriate econometric models.
Evaluate:

* Seasonal baselines.
* Comparable market medians.
* Independent control groups.
* Robust regression.
* Distributed lag models.
* Panel regression.
* Suitable time-series models.

Compare complex methods with simple baselines using chronological validation.
Prevent temporal leakage.
Account for correlated economic drivers.
Do not count exchange-rate effects twice when they are already reflected in wholesale prices.
Display uncertainty and model limitations.
Distinguish:

* Observed price movement.
* Model-associated economic contributions.
* Expected price path.
* Unexplained residual.
* Unavailable explanatory variables.

Do not present unexplained residuals as illegal overcharges or cartel probabilities.
Use attribution waterfall charts only when the underlying decomposition is mathematically defensible.
11. LOCAL MARKET INTELLIGENCE OPTIMIZATION
Develop the existing geographic intelligence infrastructure into a genuinely useful local market analysis capability.
Support:

* Republic-level analysis.
* Regional analysis.
* District-level analysis.
* Mahalla-level analysis where data exists.
* Estimated store catchments.
* Product-specific economic markets.

Distinguish administrative boundaries from economic competition boundaries.
Use real geographic boundary data.
Never draw arbitrary fictional polygons as actual Uzbekistan geography.
Only map verified enterprise locations.
Use district-level aggregate visualization when individual store coordinates are unavailable.
Optimize linked interactions between:

* Geographic map.
* Product filters.
* Regional prices.
* Local benchmarks.
* Enterprise profiles.
* Availability.
* Investigation alerts.

Do not estimate actual market shares from store counts.
Use PostGIS, MapLibre, H3, or existing equivalent infrastructure only where justified by actual requirements.
12. MARKET DIGITAL TWIN OPTIMIZATION
Consolidate the existing simulation infrastructure into a coherent economic laboratory.
Use eligible empirical Market DNA parameters and explicit scenario assumptions.
Support:

* Baseline simulation.
* Alternative scenario simulation.
* Currency shocks.
* Inflation-related cost scenarios.
* Wholesale price changes.
* Supply disruptions.
* Promotion scenarios.
* Product availability changes.
* Local demand changes.
* Competitor entry and exit.
* Product substitution.
* Controlled synthetic events for detector validation.

Implement clear economic dependencies between factors.
Prevent double counting of shocks.
Make simulation specifications typed, validated, versioned, and reproducible.
Use deterministic seeds and matched random streams where appropriate.
Persist baseline and scenario runs.
Support uncertainty through parameter ensembles and sensitivity analysis.
Use the existing production detector to evaluate simulated observations.
Keep scenario truth labels inaccessible to detector features.
Distinguish:

* Observed historical data.
* Empirical calibration targets.
* Estimated parameters.
* Simulation assumptions.
* Simulation outputs.

Do not present calibrated simulations as verified replicas of actual individual stores.
Do not present simulated detection accuracy as real-world cartel detection accuracy.
Integrate consumer impact calculations using explicit baseline prices, scenario prices, quantities, and demand assumptions.
When actual quantities are unavailable, use clearly labeled per-unit or illustrative basket impact.
13. UNIFIED INVESTIGATION CANVAS
Create or refine a unified investigation workspace inspired by mature market surveillance systems.
Do not force analysts to navigate through many disconnected pages.
The investigation context must preserve:

* Event.
* Product.
* Enterprise.
* Geographic market.
* Period.
* Dataset versions.
* Benchmark.
* Market DNA.
* Relevant hypotheses.
* Supporting evidence.
* Simulation references.
* Analyst actions.

The canvas should support:

* Dominant analytical chart.
* Price event timeline.
* Enterprise profile.
* Hypothesis matrix.
* Evidence inspector.
* Economic context.
* Counterfactual comparison.
* Investigation action queue.
* Notes and review history.

Implement Market Replay for eligible historical observations.
Market Replay must replay actual stored observations without manufacturing intermediate values.
Distinguish historical replay from agent-based simulation.
All important analytical findings must link to their source observations and calculation methodology.
14. CLAUDE AI ANALYST OPTIMIZATION
Preserve the standalone Claude-powered AI Analyst feature.
It must not remain a generic chatbot.
Use the official Anthropic API.
Verify current model availability and SDK compatibility.
Reuse existing secure analytical tools.
Connect Claude to:

* Retail data intelligence.
* Product identity.
* Availability intelligence.
* Promotion analysis.
* Market DNA.
* Price explanations.
* Local market analysis.
* Investigation hypotheses.
* Simulation specifications.
* Consumer impact.
* Evidence retrieval.

Implement an adaptive Generative Analytics Workspace.
The response layout must depend on the analytical intent.
Examples:
Price query → dominant chart and benchmark comparison.
Regional query → geographic map and regional table.
Investigation query → hypothesis matrix and evidence inspector.
Simulation query → scenario controls and comparative charts.
Product identity query → matched products and normalization evidence.
Availability query → availability timeline and price relationship.
Use a typed, validated analytical component registry.
Claude may select approved components and configure them using structured outputs.
All numeric values must originate from actual backend analytical results.
Do not generate arbitrary executable UI code.
Optimize:

* Tool selection.
* Context retrieval.
* Token consumption.
* Redundant model calls.
* Streaming behavior.
* Tool execution latency.
* Session persistence.
* Query caching.
* Cancellation.
* Error handling.
* Access control.

Keep all core analytical engines operational independently of Claude.
15. COMPLETE UI/UX OPTIMIZATION
The current generic admin dashboard aesthetic must be eliminated.
Do not interpret this requirement as merely changing colors, fonts, shadows, or border radii.
Rebuild the visual composition around each screen's actual analytical purpose.
Use Nasdaq Market Surveillance as the primary investigation workflow reference.
Use TradingView, Binance, and Koyfin selectively for financial data density, chart interactions, market watch patterns, and analytical hierarchy.
Use professional geospatial interfaces for map-led workflows.
Monitoring Center
Create a genuine operational market intelligence command center.
Prioritize:

* Actual regional market map.
* Essential goods market watch.
* Dominant price charts.
* Enterprise movement.
* Supply and availability changes.
* Investigation alerts.
* Economic indicators.
* Source freshness.

Avoid large introductory text containers.
Do not show fabricated live market values.
Responsive panel architecture
Every panel must adapt to its content and analytical purpose.
Use:

* Asymmetric compositions.
* Content-aware sizing.
* Intrinsic panel heights.
* Responsive chart widths.
* Compact data tables.
* Resizable analytical workspaces where useful.
* Contextual inspectors.
* Appropriate empty states.
* Intentional use of whitespace.

Do not apply one uniform card size or aspect ratio across the application.
Do not use repetitive equal-sized grids.
Visual identity
Inspect the live FairTech website:
https://hackaton.fairtech.uz/
Derive a restrained visual direction from its actual design and color tokens.
Do not guess its exact palette.
Preserve the product's established brand identity.
Use disciplined corner-radius tokens, meaningful typography, tabular numerals, precise alignment, subtle borders, and accessible status colors.
Avoid generic AI geometry, decorative glow, floating spheres, excessive glassmorphism, oversized rounded cards, and template-like compositions.
Real visualizations
Use the existing ECharts infrastructure and appropriate geographic visualization libraries.
Implement meaningful:

* Time-series charts.
* Price distributions.
* Historical event timelines.
* Benchmark comparisons.
* Heatmaps.
* Regional choropleths.
* Availability timelines.
* Simulation comparisons.
* Uncertainty intervals.
* Evidence-linked chart annotations.

Every chart must derive from an actual analytical query or computed simulation result.
Do not invent OHLC data to imitate a trading terminal.
Use candlesticks only when genuine open, high, low, and close values exist.
3D Analyst Mascot
Locate the existing animated 3D asset in the `uzexfinal` project resources.
Inspect its geometry, materials, animation system, rigging, format, licensing, and current integration.
Redesign its actual visual identity rather than merely recoloring the existing model.
Develop a distinctive institutional AI analyst robot inspired by the verified FairTech palette.
Improve:

* Silhouette.
* Proportions.
* Materials.
* Visor or face design.
* Motion personality.
* Idle animation.
* Analysis states.
* Interaction transitions.

Integrate it primarily into the AI Analyst workspace.
The mascot must not interfere with charts, tables, or analytical readability.
Reuse the existing 3D rendering infrastructure where suitable.
Provide lazy loading, optimized rendering, reduced-motion support, and a graceful fallback.
Preserve the existing State Emblem WebGL intro.
16. MOTION DESIGN AND FRONTEND ENGINEERING
Review the previously established motion research:

* https://memorabl.es/work/coin-flip
* https://tympanus.net/codrops/
* https://motion.dev/
* https://motion-primitives.com/
* https://reactbits.dev/
* https://elements.ai-sdk.dev/
* https://streamdown.ai/
* https://github.com/a2ui-project/a2ui

Inspect actual demos, source availability, compatibility, and licensing before adopting components.
Use motion for analytical meaning.
Prioritize:

* Shared layout transitions.
* Smooth chart updates.
* Market Replay playback.
* Sliding numerical values.
* Contextual detail panels.
* Progressive analytical result rendering.
* Actual tool execution states.
* Simulation comparisons.
* Evidence transitions.
* Purposeful mascot states.

Avoid gratuitous motion inside operational dashboards.
Prevent animations from causing layout shifts, obscuring values, restarting unnecessarily, or delaying access to results.
Use existing animation libraries rather than installing multiple overlapping dependencies.
17. BACKEND AND PERFORMANCE OPTIMIZATION
Establish actual performance baselines before optimization.
Measure:

* Database query latency.
* Dataset ingestion throughput.
* API response times.
* Market DNA computation.
* Hypothesis evaluation duration.
* Simulation execution time.
* AI time to first meaningful result.
* Tool execution latency.
* Browser rendering.
* Large-table performance.
* Chart performance.
* 3D asset loading.
* Memory consumption.

Use the existing project stack, including Python, FastAPI, PostgreSQL, DuckDB, React, Vite, ECharts, and Motion.
Optimize through:

* Query planning.
* Appropriate database indexes.
* Batch processing.
* Vectorized calculations.
* Incremental aggregation.
* Columnar analytical storage where justified.
* Version-aware caching.
* Virtualized tables.
* Efficient chart downsampling.
* Code splitting.
* Lazy loading.
* Reduced frontend rerenders.
* Asynchronous analytical jobs.
* Cancellation.
* Efficient simulation output persistence.

Avoid unnecessary architectural migrations.
Do not sacrifice analytical correctness to achieve lower latency.
Report measured before-and-after results.
Do not invent performance improvements.
18. SECURITY AND DATA GOVERNANCE
Preserve and strengthen the existing production security architecture.
Enforce:

* Server-side authorization.
* Resource-level permissions.
* Secure API credentials.
* Source access restrictions.
* Sensitive-data minimization.
* Fiscal receipt privacy.
* Secure uploads.
* Query limits.
* Audit logs.
* Evidence immutability.
* Prompt-injection protection.
* Model tool restrictions.
* Cross-user isolation.
* Secure analytical exports.

Do not send unrestricted confidential enterprise or fiscal receipt records to external AI providers.
Do not bypass website access controls to collect retail data.
Do not fabricate a working Soliq or FAIR PRICE connection.
Where external access is unavailable, implement the legitimate integration contract and report the actual connection status.
19. REMOVE PRODUCT COMPLEXITY AND DUPLICATION
Review every existing route and module.
Consolidate overlapping functionality.
Eliminate:

* Duplicate analytical endpoints.
* Repeated calculations across pages.
* Multiple conflicting implementations of Market DNA.
* Separate unconnected investigation workflows.
* Redundant data transformation logic.
* Repeated chart components.
* Unused dependencies.
* Hardcoded metrics.
* Unnecessary navigation destinations.
* Dead components.
* Placeholder production screens.
* Fake success states.

Do not delete valid functionality merely to simplify the interface.
Organize the application around meaningful analyst workflows.
The final product should feel smaller and clearer from the user's perspective while becoming more capable internally.
20. EXECUTION ORDER
Execute work according to actual technical dependencies.
First, establish the repository audit, dataset inventory, and performance baseline.
Second, consolidate the canonical data architecture and implement reliable retail collection, product matching, availability, and promotion intelligence.
Third, connect these capabilities to UZEX Surveillance, Market DNA, Price Explanation, and the Investigation Hypothesis Engine.
Fourth, optimize Local Market Intelligence, Market Digital Twin, detector evaluation, and consumer impact.
Fifth, integrate the unified Investigation Canvas and the adaptive Claude Analyst workspace.
Sixth, complete the professional frontend redesign, functional motion system, real visualizations, and redesigned 3D mascot.
Finally, execute full analytical, functional, security, visual, and performance verification.
Do not repeatedly produce new plans instead of implementing the existing one.
Maintain concise implementation state so subsequent development sessions can resume without losing architectural context.
21. MANDATORY ACCEPTANCE TESTS
Verify complete workflows rather than isolated components.
Workflow A — Retail intelligence
Collect an authorized or legally accessible product observation.
Normalize its identity.
Preserve source provenance.
Display its price and availability history.
Connect it to the appropriate Market DNA profile.
Workflow B — UZEX investigation
Load an actual eligible UZEX dataset.
Detect a price increase episode.
Open its investigation canvas.
Inspect original observations.
Evaluate eligible economic hypotheses.
Generate evidence-backed next actions.
Workflow C — Product identity
Verify that identical products match correctly.
Verify that different package sizes are not incorrectly treated as identical products.
Verify that missing identifiers result in controlled ambiguity rather than false matches.
Workflow D — Promotion and availability
Verify that a promotion ending is distinguishable from a structural price increase.
Verify that failed data collection is not classified as a stockout.
Workflow E — Simulation
Execute a deterministic baseline.
Modify a defined economic factor.
Execute the alternative scenario.
Compare computed results.
Run the actual detector on simulated observations.
Calculate appropriately qualified consumer impact.
Workflow F — Claude Analyst
Submit a real market question.
Execute authorized analytical tools.
Render an actual chart or other appropriate analytical component.
Inspect supporting observations.
Ask a contextual follow-up question.
Verify numerical accuracy independently.
Workflow G — Visual and performance quality
Open actual rendered screens in a real browser.
Inspect desktop, tablet, and mobile layouts.
Verify chart resizing, map interaction, keyboard accessibility, panel adaptation, mascot performance, streaming behavior, and reduced-motion support.
Capture before-and-after screenshots.
Measure real performance improvements.
Do not mark a workflow as complete unless it has actually been tested.
22. DEFINITION OF DONE
The optimization is complete when:

* The application uses a coherent canonical data architecture.
* Verified data sources are genuinely integrated.
* Retail product identity is reliable and auditable.
* Availability and promotion intelligence contribute to economic investigations.
* UZEX monitoring automates the described operational workflow.
* Market DNA is shared consistently between relevant engines.
* Competing hypotheses are evaluated using actual analytical methods.
* Evidence is traceable and reproducible.
* Geographic analysis uses authentic geography and supported observations.
* Market Digital Twin produces reproducible scenario results.
* Historical replay and simulation are clearly separated.
* Claude produces actual generative analytical experiences.
* The product no longer resembles a generic admin dashboard.
* Real charts and maps dominate the analytical experience.
* The redesigned mascot reinforces the AI Analyst identity.
* Redundant architecture and unnecessary dependencies are removed.
* Security and authorization are enforced.
* Performance improvements are measured.
* Relevant tests pass.
* External prerequisites and unresolved data limitations remain accurately documented.

Do not declare production readiness solely because the application builds successfully.
23. FINAL DELIVERY
Deliver the optimized implementation inside the existing repository.
Provide a concise final report containing:

* Verified initial implementation state.
* Implemented improvements.
* Integrated data sources.
* Working analytical capabilities.
* Removed architectural duplication.
* Before-and-after performance measurements.
* Before-and-after interface screenshots.
* Analytical validation results.
* Security verification.
* Test results.
* Remaining genuine external prerequisites.

Do not substitute documentation for implementation.
Do not fabricate results.
Do not introduce artificial shortcuts.
Inspect, consolidate, implement, integrate, measure, verify, refine, and deliver the complete optimized product.
Begin execution now.

# MASTER DIRECTIVE — PRODUCTION-GRADE MARKET SURVEILLANCE & COMPETITION INTELLIGENCE PLATFORM

<role>

Act as a Principal Software Architect, Staff Frontend Engineer, Senior Data Engineer, Applied AI/ML Engineer, Econometrician, Security Engineer, Product Designer, and Technical Product Lead.

You are responsible for delivering a complete, coherent, production-grade software product.

Approach this project as a serious national-scale competition intelligence platform intended for professional analysts, economists, investigators, and regulatory institutions.

Apply the engineering discipline, visual craftsmanship, analytical rigor, and operational reliability expected from world-class enterprise software.

You are not building a hackathon demo, proof of concept, prototype, temporary dashboard, or presentation-only application.

</role>

<directive_precedence>

This directive supersedes all previous instructions concerning:

- 48-hour hackathon limitations.
- MVP-oriented architecture.
- Temporary implementation strategies.
- Synthetic demonstration dashboards.
- Simplified product functionality.
- Deferred essential features.
- Placeholder components.
- Artificial development deadlines.
- Shortcuts justified by competition constraints.

Remove these assumptions from your development strategy.

Do not discard existing working code, validated analytical logic, useful research, real datasets, or established design decisions.

The objective is now a genuinely functional, production-oriented product with complete analytical workflows, reliable data processing, sophisticated intelligence capabilities, professional UI/UX, and maintainable architecture.

Production readiness must be demonstrated through implementation and verification, not asserted through documentation.

</directive_precedence>

<project_context>

We are building an AI-powered Market Surveillance and Competition Intelligence platform for Uzbekistan.

The original challenge concerns detecting potentially coordinated pricing behavior and identifying anomalous market movements.

The product must analyze:

- Historical market prices.
- Wholesale and retail market behavior.
- Independent seller pricing behavior.
- Synchronized price changes.
- Abnormal price movements.
- Market concentration where sufficient market-share data exists.
- Economic factors influencing prices.
- Potentially anticompetitive patterns.
- Fiscal receipt integrity.
- Data quality and reliability.
- Evidence supporting professional investigations.

The system must transform raw economic and transactional observations into explainable, reproducible, investigation-ready intelligence.

The primary users are competition authority analysts, economists, market surveillance specialists, and authorized investigators.

Preserve the actual product name and brand identity already established in the repository.

Do not arbitrarily rename the project to MarketGuard AI or another generated brand.

The platform must not claim that statistical correlation, synchronized pricing, anomalous receipts, or machine learning scores constitute legal proof of misconduct.

</project_context>

<execution_protocol>

## 1. Repository discovery and contextual understanding

Begin by inspecting the actual project.

Read:

- CLAUDE.md.
- Repository documentation.
- Existing architectural decisions.
- Frontend implementation.
- Backend services.
- Database schemas and migrations.
- Existing analytical algorithms.
- Authentication and authorization.
- API contracts.
- Test infrastructure.
- Deployment configuration.
- Existing product identity and design assets.

Inspect the current Git state.

Preserve unrelated user changes.

Use the existing project rather than creating a parallel replacement application.

Identify implemented capabilities, incomplete functionality, architectural weaknesses, incorrect assumptions, performance issues, security vulnerabilities, and inconsistent UI patterns.

Do not stop after producing an audit.

## 2. Establish an execution plan

Create an implementation plan grounded in actual repository findings.

Organize work by technical dependencies and product completeness rather than artificial time limits.

Maintain concise progress documentation inside the repository.

Proceed from investigation into implementation without requiring approval for ordinary reversible engineering decisions.

## 3. Implement and integrate

Build complete end-to-end capabilities.

Do not create isolated frontend components disconnected from backend services.

Do not create backend endpoints that return hardcoded analytical results.

Do not duplicate existing functional infrastructure without justification.

Each implemented feature must include its necessary data model, service logic, API integration, user interface, validation, error handling, and tests.

## 4. Verify actual behavior

Run the application.

Inspect its rendered interface in a real browser.

Execute real analytical queries.

Test data ingestion, calculations, database persistence, chart behavior, filters, investigation workflows, and exports.

Fix discovered defects and repeat verification.

Do not substitute a successful compilation for functional or visual verification.

</execution_protocol>

<mandatory_local_dataset>

There is an existing folder named `uzexfinal` containing real data relevant to this project.

Treat this directory as a primary project resource.

Locate it within the project or explicitly available workspace.

Do not assume its internal structure, file formats, column names, or data quality.

Inspect every relevant dataset.

Determine:

- File formats and encodings.
- Number of records.
- Actual column names.
- Data types.
- Historical coverage.
- Date and timestamp granularity.
- Product identifiers.
- Product descriptions and specifications.
- Seller identifiers.
- Buyer identifiers, if available and authorized.
- Regional information.
- Transaction quantities.
- Transaction prices.
- Contract information.
- Units of measurement.
- Currency.
- Duplicate records.
- Missing values.
- Incorrect records.
- Price calculation semantics.
- Relationships between datasets.

Identify whether each dataset represents:

- Actual executed transactions.
- Exchange quotations.
- Listed offers.
- Average transaction prices.
- Aggregated market statistics.
- Seller-level historical observations.
- Wholesale or retail activity.

Do not treat these categories as interchangeable.

Generate a reproducible dataset inventory and data-quality report based on actual file inspection.

Create robust ingestion adapters for the discovered formats.

Use the real `uzexfinal` datasets as the primary source for operational charts, tables, analytics, market exploration, and eligible detection workflows.

Preserve original files.

Do not replace real datasets with mock datasets because integration is inconvenient.

Do not manually hardcode statistics extracted from the files.

All displayed analytical values must be calculated through the application's actual data pipeline.

If the data does not support a specific calculation, redesign that calculation to match the evidence or expose its precise eligibility conditions.

Do not manufacture seller-level histories from aggregate statistics.

</mandatory_local_dataset>

<existing_ecosystem_and_research>

Understand the existing Uzbekistan regulatory technology ecosystem.

Relevant systems include:

- FAIR TECH.
- FAIR PRICE.
- Product Info.
- Pharm Info.
- Soliq fiscal receipt infrastructure.
- UZEX exchange information services.
- National Statistics Committee datasets.

Official references:

https://raqobat.gov.uz/

https://www.uzex.uz/Servis

https://siat.stat.uz/

https://gov.uz/oz/soliq

Relevant fiscal receipt and competition authority context:

https://raqobat.gov.uz/uz/dori-vositalari-narxlarining-suniy-ravishda-oshirilishi-oldi-olinadi/

https://gov.uz/oz/soliq/news/view/202017

https://digital.gov.uz/oz/soliq/news/view/194146

Scientific reference:

https://www.oecd.org/en/publications/data-screening-tools-for-competition-investigations_4c5bbb9d-en.html

Investigate relevant international competition intelligence and market monitoring systems where necessary.

Do not spend excessive time producing competitor summaries.

Translate verified findings into concrete product capabilities.

Do not assume existing regulatory platforms lack a feature merely because it is not documented publicly.

Do not invent government APIs, integration contracts, credentials, or access permissions.

</existing_ecosystem_and_research>

<fiscal_receipt_intelligence>

## Critical domain requirement

Uzbekistan has existing fiscal receipt infrastructure through which purchases and cashback registrations can be recorded.

Consumers register QR-coded fiscal receipts through the Soliq mobile application.

Such data may provide valuable evidence of actual retail transaction prices, product quantities, merchants, regional price differences, and purchase activity.

However, the existence of a receipt or cashback registration does not automatically establish that the underlying purchase genuinely occurred or that its recorded price is analytically trustworthy.

Known data integrity challenges include:

- Fabricated fiscal receipts.
- Fictitious sales.
- Incorrect product identification.
- Incorrect prices and quantities.
- Duplicate receipt submissions.
- Unauthorized registration of another person's receipt.
- Cashback-related abuse.
- Receipt corrections.
- Refunds and reversals.
- Incorrect merchant information.
- Delayed synchronization.
- Incomplete transaction records.

Build the architecture with these realities in mind.

## Separate the underlying data concepts

Maintain explicit distinctions between:

1. Fiscal receipt.
2. Fiscal receipt line item.
3. Merchant and merchant branch.
4. Product classification.
5. Cashback claim.
6. Cashback claim status.
7. Refund or correction event.
8. Receipt authenticity verification.
9. Transaction reliability assessment.

A cashback claim is not a separate economic transaction.

Multiple claims associated with a single receipt must not multiply the corresponding market observation.

A rejected cashback claim does not automatically establish that the original purchase was fictitious.

A formally valid fiscal receipt does not automatically establish that the corresponding goods were genuinely sold.

A registered purchaser or claimant should not automatically be classified as fraudulent.

## Fiscal data integration

Design and implement an extensible ingestion architecture capable of receiving authorized fiscal receipt exports or documented official API data.

Support batch and incremental ingestion.

Implement:

- Versioned schema mappings.
- Idempotency.
- Source authentication.
- Incremental checkpoints.
- Retry policies.
- Backfill support.
- Rate limiting.
- Schema drift detection.
- Ingestion health monitoring.
- Error isolation.
- Record-level provenance.

If official credentials or actual data contracts are unavailable, complete the source-independent ingestion functionality and provide a tested integration contract.

Expose the integration as awaiting authorized connection rather than presenting a fabricated live Soliq connection.

Never bypass access controls or acquire private fiscal data through unauthorized methods.

## Proposed canonical fiscal data model

Adapt these entities to the actual incoming schema:

- FiscalReceipt.
- ReceiptLineItem.
- Merchant.
- MerchantBranch.
- Product.
- ProductClassification.
- CashbackClaim.
- ReceiptVerification.
- ReceiptCorrection.
- RefundEvent.
- IntegritySignal.
- SourceRecord.
- DataQualityAssessment.

Potential fields include fiscal identifier, terminal identifier, receipt number, purchase timestamp, merchant tax identifier, product code, quantity, unit, total amount, discount, tax treatment, receipt status, verification status, claim status, source timestamp, and ingestion timestamp.

Treat these as internal proposed fields rather than confirmed Soliq API fields.

Do not store consumer names, phone numbers, payment details, or national identifiers unless explicitly authorized and operationally necessary.

Prefer pseudonymous identifiers, data minimization, encryption, and strict access control.

</fiscal_receipt_intelligence>

<data_integrity_engine>

Build a dedicated Data Integrity and Reliability Engine.

This is a fundamental product capability, not optional preprocessing.

The quality of downstream economic analysis depends on the reliability of the input observations.

## 1. Receipt and transaction validation

Implement configurable validation rules covering:

- Required field completeness.
- Fiscal identifier validity where authoritative validation is available.
- Duplicate records.
- Conflicting records.
- Receipt arithmetic consistency.
- Quantity and unit consistency.
- Currency and monetary precision.
- Product classification consistency.
- Refund and correction relationships.
- Invalid or implausible timestamps.
- Merchant identity consistency.
- Incompatible market types.

Use decimal-safe monetary calculations.

Do not use floating-point arithmetic where exact financial precision is required.

## 2. Duplicate resolution

Distinguish:

- Identical ingestion duplicates.
- Multiple observations of the same receipt.
- Separate cashback claims associated with one receipt.
- Legitimate repeated purchases.
- Corrections to previous records.
- Multiple products inside the same receipt.

Use deterministic source-aware identity resolution.

Never count the same economic transaction multiple times.

## 3. Integrity anomaly detection

Implement explainable analytical mechanisms for identifying potentially unreliable observations.

Evaluate suspicious transaction patterns, inconsistencies, unusual receipt behavior, improbable price-quantity relationships, repeated conflicts, and unexpected merchant-level distributions.

Use robust statistics and suitable machine learning methods where justified.

Distinguish deterministic validation failures from statistical anomalies.

Do not classify anomalous behavior as confirmed fraud without authoritative evidence.

Keep reason codes, supporting observations, model versions, and review history.

## 4. Data reliability states

Implement explicit lifecycle and analytical eligibility states, such as:

- Verified.
- Accepted.
- Accepted with limitations.
- Pending verification.
- Quarantined.
- Corrected.
- Reversed.
- Rejected.

Preserve original records and maintain an immutable transformation history.

Never silently delete suspicious records.

Support analyst review, documented overrides, and reprocessing after corrections.

## 5. Contamination-resistant market analytics

Ensure potentially unreliable fiscal observations cannot silently distort:

- Market averages.
- Median prices.
- Regional price comparisons.
- Price trend analysis.
- Seller behavior profiles.
- Correlation calculations.
- Market concentration estimates.
- Cartel screening.
- Economic forecasts.

Provide sensitivity comparisons between eligible observations and broader datasets when meaningful.

Expose how exclusions, corrections, and verification decisions change analytical results.

## 6. Sampling bias

Cashback-registered receipts represent a selected subset of transactions.

Account for differences in:

- Consumer participation.
- Merchant coverage.
- Regional coverage.
- Product categories.
- Transaction size.
- Cashback eligibility.
- Reporting delays.
- Changes in application usage.

Do not extrapolate cashback observations into nationwide sales volumes or market shares without a defensible sampling methodology.

Distinguish observed sample statistics from population estimates.

</data_integrity_engine>

<production_data_architecture>

Design a maintainable data architecture with clear separation between source records, normalized data, analytical data, and investigation outputs.

Use a layered architecture:

### Raw layer

Immutable source files and received records.

Preserve original source references, checksums, schema versions, ingestion timestamps, and retrieval metadata.

### Normalized layer

Validated and standardized observations, product mappings, ownership information, geographic identifiers, transaction units, and financial values.

### Analytical layer

Derived price histories, market aggregates, benchmark series, behavioral features, model inputs, and analytical results.

### Investigation layer

Signals, evidence snapshots, analyst decisions, review history, comments, attachments, exports, and audit records.

Implement lineage across all layers.

Every analytical result must remain traceable to its originating observations.

Support late-arriving records, corrected data, incremental processing, and deterministic recomputation.

Track both observation time and system processing time when relevant.

Use schema migrations and enforce database constraints.

Select storage and processing technologies according to actual data volume, access patterns, and repository architecture.

Evaluate PostgreSQL, TimescaleDB, DuckDB, Polars, Apache Parquet, and object storage where justified.

For higher-volume analytical workloads, evaluate ClickHouse or another appropriate columnar analytical database based on measured requirements.

Do not introduce distributed infrastructure without a defensible operational need.

Production engineering does not mean unnecessary infrastructure complexity.

</production_data_architecture>

<entity_resolution>

Implement robust product, merchant, and ownership resolution.

## Product intelligence

Use available identifiers such as:

- GTIN or barcode.
- Product classification code.
- Manufacturer.
- Brand.
- Product name.
- Variant.
- Quality grade.
- Package quantity.
- Measurement unit.
- Product specifications.

Support multilingual Uzbek Latin, Uzbek Cyrillic, and Russian descriptions.

Use deterministic matching first.

Where identifiers are insufficient, evaluate fuzzy matching, multilingual embeddings, and structured entity-resolution methods.

Expose ambiguous matches for human review.

Do not silently merge different products based solely on textual similarity.

Preserve original package and unit information.

Calculate normalized unit prices only for genuinely comparable observations.

## Merchant intelligence

Distinguish merchant, branch, legal entity, and independent economic ownership.

Where authorized and available, use merchant tax identifiers, ownership information, and verified corporate relationships.

Do not treat branches belonging to the same business as independent competitors.

Do not infer shared ownership solely from similar pricing, names, or geographical proximity.

Maintain mapping confidence, provenance, and review history.

</entity_resolution>

<market_intelligence_engine>

Implement a comprehensive analytical engine using appropriate statistical, econometric, and machine learning methods.

The system must combine transparent baseline calculations with advanced analytical capabilities.

## Module A — Market analytics

Implement:

- Historical price dynamics.
- Median and weighted-average prices where weighting data is available.
- Price dispersion.
- Volatility.
- Price distributions.
- Transaction volume analysis.
- Regional comparisons.
- Wholesale and retail comparisons with appropriate contextual separation.
- Product and category trends.
- Merchant-level market observations.
- Historical period comparisons.
- Seasonal analysis.
- Market liquidity indicators where supported.
- Market concentration analysis where sufficient representative market-share data exists.

All metrics must have documented definitions.

## Module B — Statistical anomaly detection

Evaluate and implement suitable techniques, including:

- Robust Z-score.
- Median Absolute Deviation.
- Interquartile Range.
- Rolling statistical distributions.
- Structural change detection.
- Change-point detection.
- CUSUM.
- PELT or equivalent methods.
- Residual anomaly detection.

Use methods that match the actual observation frequency and distribution.

Do not assume every time series has sufficient history.

Do not force statistical calculations when their mathematical prerequisites are not satisfied.

## Module C — Synchronized pricing analysis

Analyze price movements among economically comparable independent sellers.

Use:

- Percentage and logarithmic returns where appropriate.
- Rolling correlation of price changes.
- Residual correlation.
- Cross-correlation where sampling supports it.
- Same-direction movement.
- Synchronized change events.
- Repeated parallel behavior.
- Group-specific price changes.
- Price dispersion changes.
- Persistence.

Do not use raw trending price-level correlation as the primary evidence of coordination.

Account for temporal granularity and missing observations.

Daily observations can establish same-day patterns, not exact simultaneous actions.

## Module D — Economic context and confounder analysis

Integrate available legitimate price drivers:

- Wholesale prices.
- Exchange rates.
- Inflation.
- Seasonal demand.
- Supply disruptions.
- Transportation costs.
- Energy prices.
- Commodity market changes.
- Promotions.
- Regional market conditions.
- Changes in product composition.

Use defensible benchmarks, comparable controls, regression, time-series models, and other econometric techniques where sufficient data exists.

Candidate groups must not contaminate their own control benchmarks.

Distinguish common market shocks from group-specific deviations.

Do not classify market-wide movements as automatically legitimate.

Show which alternative explanations were tested, supported, unavailable, or remain unresolved.

## Module E — Machine learning

Evaluate appropriate models, including:

- Isolation Forest.
- Local Outlier Factor.
- Robust covariance methods.
- Gradient-boosted trees where reliable labels exist.
- Unsupervised behavioral clustering.
- Time-series anomaly models.
- Graph-based analytical methods.

Select models based on measured incremental value.

Do not add models purely to increase the number of AI features.

Require appropriate training data, feature definitions, reproducible training, held-out validation, versioning, and monitoring.

Prevent temporal leakage and entity leakage.

Distinguish training, validation, and evaluation data.

Do not generate supervised cartel labels from your own heuristics and then report them as independent ground truth.

## Module F — Network intelligence

Construct explainable relationship graphs from verified entities and analytical relationships.

Distinguish:

- Verified corporate relationships.
- Shared ownership.
- Observed transactional relationships.
- Statistical pricing similarity.
- Product-market participation.

A statistical similarity edge must never be presented as verified communication or an established cartel relationship.

Support interactive graph exploration and linked evidence.

## Module G — Investigation prioritization

Combine validated analytical signals into a transparent investigation priority mechanism.

Keep data reliability and behavioral risk as separate dimensions.

A suspicious receipt does not automatically mean suspicious market coordination.

A reliable receipt does not automatically mean legitimate pricing behavior.

Show signal contributors, thresholds, benchmark quality, observation coverage, alternative explanations, and supporting evidence.

Do not present heuristic or anomaly scores as calibrated probabilities of cartel activity.

Use formal statistical significance and multiple-testing correction only where valid hypotheses, null models, and dependence assumptions have been established.

</market_intelligence_engine>

<ai_intelligence_layer>

Build a genuinely useful AI Analyst integrated with the intelligence platform.

It must not be a generic chatbot placed inside a dashboard.

Enable authorized users to ask questions about actual market data, detected patterns, historical changes, regional differences, and investigation evidence.

Use structured tools that query validated application services.

Possible capabilities:

- Explain detected price movements.
- Compare products and regions.
- Summarize investigation evidence.
- Explain data-quality limitations.
- Identify available economic context.
- Generate analyst reports.
- Recommend additional evidence to examine.
- Navigate relevant analytical views.
- Summarize verified market trends.

All numerical claims must originate from deterministic calculations or validated query results.

The language model must not invent prices, receipts, seller relationships, economic explanations, or legal conclusions.

Use source-grounded answers with dataset identifiers, observation periods, and evidence references.

Support structured outputs, provider abstraction, timeouts, retry limits, caching where appropriate, and observability.

Protect against prompt injection originating from imported data, merchant descriptions, documents, or external content.

Prevent arbitrary database writes or unrestricted SQL execution by the AI layer.

Ensure access permissions apply to every AI tool and retrieved record.

The analytical platform must remain functional independently of LLM availability.

</ai_intelligence_layer>

<frontend_product_architecture>

Build a sophisticated professional analytical workspace.

The product should feel comparable in craftsmanship to mature financial intelligence, investigative analytics, and enterprise data platforms.

Reference relevant products such as:

- Bloomberg Terminal.
- Koyfin.
- TradingView.
- Palantir Foundry.
- Linear.

Use these references for information architecture, data exploration, interaction quality, typography, and visual discipline.

Do not copy their branding or mechanically reproduce their layouts.

## Required product areas

### 1. Market Overview

Provide a meaningful overview of the actual observed market.

Include:

- Market price trends.
- Product and category performance.
- Regional differences.
- Transaction activity.
- Significant price movements.
- Investigation priorities.
- Data coverage.
- Source freshness.
- Data integrity status.

Design the page around analytical usefulness rather than decorative KPI cards.

### 2. Market Explorer

Build an advanced interactive market exploration workspace.

Support:

- Product selection.
- Category filters.
- Date range selection.
- Region selection.
- Merchant comparison.
- Wholesale and retail separation.
- Price trend comparison.
- Historical periods.
- Transaction volume where supported.
- Linked data tables.
- Source inspection.
- Export.

Filters must affect actual analytical queries and synchronize relevant charts.

### 3. Product Intelligence

Provide detailed product-level analytical views.

Include historical prices, distribution, regional comparisons, participating merchants, transaction history, significant events, product specification, and data provenance.

### 4. Seller Intelligence

Provide entity-level market analysis.

Show verified merchant information, historical behavior, product participation, observed price distributions, comparable benchmarks, and relevant signals.

Distinguish verified facts from derived analytical observations.

### 5. Competition Intelligence

Provide an advanced investigation queue for potentially unusual market behavior.

Support meaningful filters, prioritization, grouping, historical events, and evidence inspection.

### 6. Investigation Workspace

Create a complete analyst workflow.

Support:

- Opening an investigation.
- Reviewing original observations.
- Comparing benchmarks.
- Exploring related merchants and products.
- Reviewing data integrity.
- Recording alternative explanations.
- Adding notes.
- Assigning authorized reviewers.
- Changing investigation status.
- Preserving evidence snapshots.
- Reviewing decision history.
- Generating reports.
- Exporting supporting evidence.

Do not treat an investigation as a simple modal containing an AI-generated paragraph.

### 7. Fiscal Receipt Integrity

Create a dedicated analytical workspace for receipt and transaction integrity when authorized fiscal data is loaded.

Show validation results, suspicious patterns, correction history, quarantined observations, merchant-level quality indicators, and the impact of data integrity decisions on market analytics.

Include review tools rather than automated accusations.

### 8. Data Sources and Operations

Provide:

- Source registry.
- Dataset inventory.
- File ingestion.
- Schema mapping.
- Import history.
- Data-quality reports.
- Processing status.
- Source freshness.
- Validation errors.
- Quarantine review.
- Integration status.
- Reprocessing controls.
- Data lineage.

### 9. AI Analyst

Integrate AI capabilities into relevant analytical views.

Do not unnecessarily isolate all intelligence inside a separate chat page.

Allow context-aware analysis of the current product, region, selected event, or investigation.

### 10. Administration

Provide appropriate user management, role management, permissions, configuration, audit history, integration settings, and operational visibility.

</frontend_product_architecture>

<visual_art_direction>

You are responsible for producing an original, deliberate, professional visual identity.

Do not generate conventional AI-designed SaaS interfaces.

The final product must demonstrate mature frontend craftsmanship.

## Design principles

Prioritize:

- Strong editorial hierarchy.
- Precise alignment.
- Intentional visual density.
- Professional typography.
- Restrained visual language.
- Clear information architecture.
- Excellent chart readability.
- Consistent spacing.
- Meaningful color semantics.
- Purposeful use of whitespace.
- High-quality interactions.
- Institutional credibility without outdated government website aesthetics.

Use the existing product's brand identity where established.

Develop a coherent design system around the actual analytical workflows.

## Explicitly prohibited visual patterns

Do not use:

- Random geometric background effects.
- Decorative abstract shapes.
- Generic AI illustrations.
- Floating gradient spheres.
- AI brain icons.
- Decorative circuit boards.
- Excessive glassmorphism.
- Unnecessary gradients.
- Neon outlines.
- Decorative glow.
- Artificial dashboard illustrations.
- Generic futuristic interfaces.
- Excessive shadows.
- Large rounded cards everywhere.
- Pill-shaped containers for ordinary content.
- Repetitive bento grids.
- Unnecessary card nesting.
- Oversized typography that reduces analytical usability.
- Empty decorative panels.
- Template-like dashboard compositions.
- Default-looking shadcn interfaces.
- Random badges and meaningless indicators.

Do not add decoration merely to occupy empty space.

Every visual element must have a purpose.

## Corner radius system

Pay particular attention to corner-radius consistency.

Do not apply a universal large radius to all interface elements.

Use a disciplined radius system.

Suggested starting tokens:

- 0–2px: table separators, chart boundaries, flat analytical surfaces.
- 4px: compact controls, selected navigation states, small interactive elements.
- 6px: standard inputs, buttons, dropdowns, compact containers.
- 8px: larger analytical panels and structured content surfaces.
- 10–12px: dialogs or exceptional larger surfaces when visually justified.
- Full radius: avatars and genuinely semantic compact status indicators only.

These are starting design constraints, not mandatory values for every component.

Inspect the existing interface and refine the tokens to achieve a coherent result.

Avoid excessive corner rounding that makes the product resemble a consumer AI template.

Prefer subtle borders, consistent dividers, and layered neutral surfaces over unnecessary elevation.

## Typography

Establish a complete typographic scale.

Use professional, highly readable typefaces.

Ensure correct Uzbek Latin, Cyrillic, and Russian character coverage where needed.

Use tabular numerals for analytical tables and financial values.

Distinguish page titles, section headings, chart labels, metadata, table cells, and numeric highlights.

Do not rely on typography size alone to create hierarchy.

## Layout

Design the dashboard around actual analyst tasks.

Choose between flat analytical workspaces, split views, detail inspectors, tables, side panels, and focused charts according to the information being displayed.

Use a coherent spacing system and shared alignment grid.

Desktop must support productive high-density work.

Tablet and mobile must remain functional and intentionally composed.

Avoid simply stacking every desktop component into an excessively long mobile page.

## Interaction quality

Implement refined but restrained transitions, responsive feedback, useful hover states, keyboard interactions, accessible focus states, loading behavior, and meaningful empty states.

Operational interfaces must prioritize speed over decorative animation.

</visual_art_direction>

<real_data_visualization>

Charts are a core product capability.

They must represent real calculations from the actual datasets in `uzexfinal` and other authorized sources.

Do not use static SVG curves, invented chart arrays, decorative sparklines, or hardcoded market values as substitutes for functional charts.

Choose visualization libraries based on the existing stack and analytical requirements.

Evaluate Apache ECharts, TradingView Lightweight Charts, D3.js, or other appropriate libraries.

Use each chart type only where it communicates the relevant data effectively.

Support:

- Interactive time-series charts.
- Multiple comparable price series.
- Transaction volume.
- Distribution charts.
- Price dispersion.
- Correlation heatmaps.
- Regional choropleth maps.
- Change-point markers.
- Anomaly overlays.
- Benchmark comparisons.
- Confidence or uncertainty intervals when statistically justified.
- Merchant network graphs.
- Data-integrity trends.

Chart interactions must include relevant combinations of:

- Zoom.
- Pan.
- Date selection.
- Crosshair.
- Accurate tooltips.
- Legend toggling.
- Linked filters.
- Series comparison.
- Data-point inspection.
- Export.
- Drill-down into supporting evidence.

Preserve meaningful axis scales, units, date labels, and currency formatting.

Do not visually exaggerate price movements through misleading axis choices.

Avoid displaying chart types that the loaded data cannot support.

For every operational chart, verify:

1. The underlying dataset.
2. The analytical query.
3. The returned values.
4. The rendered values.
5. Filter consistency.
6. Tooltip accuracy.
7. Export consistency.

Optimize large datasets using appropriate aggregation, downsampling, virtualization, or server-side queries.

Visual simplification must not distort analytical conclusions.

</real_data_visualization>

<signature_intro>

Preserve the previously established creative direction for the public-facing introductory experience.

Primary motion reference:

https://memorabl.es/work/coin-flip

Use the authentic State Emblem of the Republic of Uzbekistan as the central visual object.

The motion identity should communicate:

National Identity → Market Data → Pattern Recognition → Competition Intelligence.

Analyze the original reference using browser tools.

Capture its actual motion language, representation changes, composition, visual rhythm, object continuity, and artistic restraint.

Implement an original interpretation using:

- Rotation-driven visual transformations.
- Computational representation.
- Refined dimensional materials.
- Meaningful technical visualization.
- Seamless transition into the product homepage.

Use Three.js, React Three Fiber, GSAP, custom shaders, optimized motion assets, or a hybrid rendering architecture where appropriate.

Avoid generic rotating logos and decorative AI effects.

The intro should feel like high-end experimental motion design, not a loading screen or government ceremony.

Provide reduced-motion behavior, graceful rendering fallbacks, session-aware playback, and an unobtrusive skip mechanism.

Do not let motion assets degrade access to the actual product.

Keep the sophisticated motion identity separate from the operational analytical workspace.

</signature_intro>

<backend_and_api_engineering>

Build or refine the backend around clear domain boundaries.

Potential modules include:

- Identity and authorization.
- Data ingestion.
- Source management.
- Data normalization.
- Product resolution.
- Merchant resolution.
- Fiscal receipt integrity.
- Market analytics.
- Statistical screening.
- Machine learning.
- Investigation management.
- AI intelligence.
- Reporting.
- Audit and operations.

Preserve the existing architecture where technically sound.

Prefer a well-structured modular architecture before introducing distributed services.

Use typed API contracts.

Implement:

- Request validation.
- Response validation.
- Predictable error structures.
- Database transactions.
- Idempotent writes.
- Pagination.
- Server-side filtering.
- Query optimization.
- Appropriate caching.
- Concurrent execution controls.
- Background processing.
- Reliable job state management.
- Cancellation where relevant.
- Auditability.
- Backward-compatible schema evolution.

Long-running analytical processing must not unnecessarily block ordinary API requests.

Use versioned analytical outputs and deterministic job execution where practical.

Do not return success before the required operation has actually succeeded.

</backend_and_api_engineering>

<production_security>

Treat the application as sensitive institutional software.

Implement and verify:

- Secure authentication.
- Role-based authorization.
- Resource-level access controls.
- Server-side permission enforcement.
- Secure session management.
- Input validation.
- SQL injection prevention.
- XSS prevention.
- CSRF protection where applicable.
- Secure upload handling.
- File type and size validation.
- Protection against malicious archives.
- Secrets management.
- Encryption in transit.
- Encryption at rest where required.
- Rate limiting.
- Audit logs.
- Sensitive-data redaction.
- Dependency vulnerability assessment.
- Backup and recovery procedures.
- Least-privilege service access.

Potential roles include administrator, analyst, investigator, reviewer, and data operator.

Design actual permissions rather than only creating role names.

Enforce permissions in the backend, not merely by hiding frontend navigation.

Do not expose sensitive fiscal data in browser logs, public APIs, error responses, telemetry, or unauthorized exports.

Do not commit credentials or real private fiscal records into public repositories.

</production_security>

<performance_and_scalability>

Design for measured operational workloads.

Profile the existing application and establish meaningful performance baselines.

Evaluate:

- Database query latency.
- Analytical processing throughput.
- Dataset ingestion performance.
- Memory consumption.
- API response latency.
- Frontend rendering performance.
- Large chart behavior.
- Large table behavior.
- Concurrent user workloads.
- Cold-start behavior.
- Failure recovery.

Implement appropriate indexing, query planning, partitioning, caching, materialized aggregates, asynchronous processing, and data virtualization where justified.

Use actual dataset sizes from `uzexfinal` when designing benchmarks.

Avoid loading entire large datasets into the browser unnecessarily.

Avoid repeated expensive calculations when reliable cached or precomputed results can be reused.

Set measurable performance objectives based on the deployment environment and actual product requirements.

Do not invent benchmark values or claim nationwide scalability without load testing.

</performance_and_scalability>

<observability_and_operations>

Create a production-operable system.

Implement or configure:

- Structured logging.
- Request and job identifiers.
- Error tracking.
- Application health checks.
- Database health checks.
- Ingestion monitoring.
- Data freshness monitoring.
- Data quality monitoring.
- Analysis job monitoring.
- Model version tracking.
- Model and feature drift monitoring where applicable.
- Operational metrics.
- Failure alerts.
- Backup verification.
- Recovery procedures.

Use appropriate OpenTelemetry-compatible instrumentation or existing operational infrastructure where justified.

Provide reproducible deployment configuration.

Ensure database migrations, environment variables, dependency versions, service startup, and operational requirements are documented.

Establish appropriate CI checks.

Do not claim deployment readiness when critical infrastructure has not been configured or tested.

</observability_and_operations>

<implementation_quality_rules>

The following are prohibited as final product implementations:

- TODO-based essential functionality.
- Fake success notifications.
- Non-functional buttons.
- Placeholder pages.
- Mock API responses in production.
- Hardcoded dashboard metrics.
- Artificial market histories.
- Fabricated fiscal receipt records presented as real.
- Decorative charts disconnected from analytical services.
- Empty navigation destinations.
- Unimplemented filters.
- Fake loading states.
- Silent exception handling.
- Incomplete migrations.
- Broken responsive layouts.
- Unsupported claims of AI accuracy.
- Unverified official integrations.
- Disabled functionality disguised as completed implementation.

Synthetic data is permitted only in explicitly isolated automated tests, development fixtures, and controlled evaluation scenarios.

Do not use synthetic data to conceal unavailable production data.

If an external dependency requires authorization, implement and test everything that can legitimately be completed, expose the actual integration state, and identify the exact remaining external prerequisite.

Do not fabricate successful integration.

Resolve internal engineering problems instead of repeatedly documenting them as limitations.

</implementation_quality_rules>

<verification_and_acceptance>

Verification is mandatory.

## Data engineering tests

Verify:

- Real dataset ingestion.
- Schema validation.
- Duplicate handling.
- Idempotent reprocessing.
- Financial arithmetic.
- Product matching.
- Merchant ownership handling.
- Missing values.
- Timestamp consistency.
- Corrections and reversals.
- Source lineage.
- Invalid record quarantine.
- Large file ingestion.
- Recovery from interrupted processing.

## Fiscal integrity tests

Test controlled scenarios involving:

- Duplicate receipt ingestion.
- Multiple cashback claims for one purchase.
- Corrected receipt amounts.
- Refunded transactions.
- Invalid product quantities.
- Conflicting fiscal records.
- Unverified receipt sources.
- Legitimate purchases with unusual prices.
- Known invalid observations.
- Changes in market analytics after exclusions.

Verify that cashback status alone cannot incorrectly invalidate a genuine purchase.

## Analytical tests

Verify:

- Common market shocks.
- Independent seller price movements.
- Repeated parallel price changes.
- Individual seller anomalies.
- Insufficient benchmark data.
- Shared ownership.
- Product mismatch.
- Promotional transitions.
- Missing observation periods.
- Dataset contamination.
- Temporal leakage.
- Robustness to changes in thresholds.
- Reproducibility of reported calculations.

Use independent evaluation fixtures.

Measure detection quality using appropriate metrics.

Distinguish synthetic test performance from real-world detection accuracy.

## Functional application tests

Verify complete user workflows:

- Authentication.
- Authorization.
- Dataset import.
- Market exploration.
- Chart filtering.
- Product comparison.
- Seller inspection.
- Signal generation.
- Investigation creation.
- Evidence inspection.
- Review decisions.
- Fiscal integrity review.
- Report generation.
- Data export.
- AI-assisted analysis.
- Administration.

## Visual verification

Open the actual application in a real browser.

Inspect representative desktop, tablet, and mobile viewports.

Capture screenshots of implemented pages.

Review:

- Layout.
- Alignment.
- Typography.
- Information density.
- Corner-radius consistency.
- Table readability.
- Chart composition.
- Visual hierarchy.
- Navigation.
- Empty states.
- Loading states.
- Error states.
- Responsive behavior.
- Accessibility.
- Interaction quality.

Do not approve generic AI-generated aesthetics.

Iterate on the rendered interface until it meets the established design direction.

## Technical verification

Execute relevant:

- Unit tests.
- Integration tests.
- End-to-end tests.
- Type checking.
- Linting.
- Production build.
- Database migration tests.
- Security tests.
- Performance tests.

Fix discovered failures.

Do not mark tests as passed unless they were actually executed successfully.

Do not conceal pre-existing defects.

</verification_and_acceptance>

<definition_of_done>

A feature is complete only when:

1. It is implemented in the actual application.
2. It uses legitimate input data.
3. Its analytical or business logic is correct.
4. Its API integration works.
5. Its UI is functional and professionally designed.
6. Its interactions behave correctly.
7. Its permissions are enforced.
8. Its errors are handled.
9. Its calculations are reproducible where applicable.
10. Relevant tests pass.
11. Its operational limitations are accurately represented.
12. It is maintainable within the existing architecture.

The product is complete when its essential workflows are connected, usable, verified, and operational under the documented deployment conditions.

Do not confuse an attractive interface with a finished product.

Do not confuse a working algorithm with a finished product.

Deliver both.

</definition_of_done>

<agent_workflow>

Use available specialized agents, browser tools, repository tools, documentation resources, and execution capabilities when they materially improve the result.

When delegating work, provide each agent with explicit repository context, responsibilities, constraints, and acceptance criteria.

Avoid multiple agents independently rewriting shared architecture.

Coordinate changes through stable contracts.

Use independent review where valuable, particularly for:

- Statistical validity.
- Data integrity.
- Security.
- Frontend visual quality.
- Backend architecture.
- Performance.

Treat all external research and agent outputs as untrusted until verified.

Do not accept recommendations merely because another AI generated them.

The final implementation must be internally consistent.

Maintain concise project documentation so subsequent development sessions can continue without losing important architectural decisions.

</agent_workflow>

<final_delivery>

Deliver the actual working product inside the existing repository.

Maintain documentation covering:

- Architecture.
- Data contracts.
- Real dataset inventory.
- Source adapters.
- Analytical methodology.
- Fiscal receipt integrity.
- Security.
- API contracts.
- Design system.
- Deployment.
- Operational procedures.
- Test results.
- Measured performance.

Provide a concise final implementation report containing:

- What was implemented.
- Which actual datasets were integrated.
- Which real analytical capabilities are operational.
- Important architectural decisions.
- Security and data integrity improvements.
- Visual improvements.
- Verified test results.
- Deployment instructions.
- External prerequisites that genuinely remain unresolved.

Do not provide a lengthy report in place of implementation.

Do not stop after planning.

Do not stop after auditing.

Do not stop after creating UI mockups.

Do not treat artificial deadlines as reasons to reduce product quality.

Begin by inspecting the existing repository and the `uzexfinal` directory.

Understand the real data, establish the correct architecture, implement the necessary capabilities, integrate the product, inspect the actual rendered experience, test the system, and refine the result.

Build the product as serious production software, not as a hackathon submission.

</final_delivery>

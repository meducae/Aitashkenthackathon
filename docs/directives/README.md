# Product directives

The user's requirements, saved verbatim on 2026-12-02. Read them in order, then the decisions below, which
override the directive text where the two conflict.

| File | What it covers |
|---|---|
| `01-master-directive.md` | The whole platform: data, analytics, backend, security, frontend areas, verification. |
| `02-motion-and-generative-analytics.md` | Motion system, landing page, dashboard motion, generative analytics UI. |
| `03-claude-ai-market-analyst.md` | The standalone Claude-powered AI Market Analyst (`/ai-analyst`). |
| `04-strategic-pivot-surveillance-dna-digital-twin.md` | Strategic pivot: essential-goods and UZEX daily surveillance, Market DNA and price explanation, local markets, market digital twin. Supersedes 01–03 on product logic, priorities, navigation, monitored scope and simulation. |
| `05-ui-critique-and-market-simulation-dashboard.md` | UI critique: landing page in the UZEX-final language, no frame around the emblem, UZEX-final radii, motion from 02. The market simulation is shown in the dashboard. Re-check 01–04 for ignored items. |

## User decisions that override the directives

1. **Intro: the IntroGerib animation, unchanged.** `web/src/intro`, `web/public/emblem`, `web/assets-src` and
   `web/scripts` are the team's own finished work (byte-identical to `~/Desktop/IntroGerib`). The parts of 01
   (`<signature_intro>`) and 02 (section 1: coin.flip, ASCII renderer) that ask to build or reinterpret an intro are
   already met by it and are **not** to be implemented again. Allowed: integration around it (hero copy in
   `content.ts`, routes into the product, header and footer). Its tests stay green.
2. **Design after the intro: learned from UZEX-final.** Rules, real component code and screenshots in
   `~/Desktop/UZEX-final` (read-only; copies in `docs/design/`). Icons from `web/src/design-system/icons`, more from
   UZEX-final if needed, no icon packages. No UZEX logo and no UZEX or state identity.
3. **Radii.** The operational workspace (dashboard, AI Analyst) uses compact radii through the token system under
   `data-density="compact"` (controls and analytical surfaces 4–8 px, dialogs at most 12 px). Public pages keep the
   comfortable radii.
4. **Git.** Work integrates on `platform/v1`. Nothing is pushed to GitHub and nothing merges into `main` without
   the user's OK.
5. **Radii from UZEX-final everywhere (directive 05, 2026-12-02).** The user found the shapes default-looking. The
   workspace drops the compact radius override and uses the UZEX-final steps (6, 8, 12, 16, 24 px, pills where
   UZEX-final uses them). This supersedes decision 3 and the 4–8 px preference in 04. Compact control heights stay.
6. **Landing page in the UZEX-final visual language (directive 05).** It is no longer a black default page. The
   emblem intro still opens the site; the corner-bracket frame around the emblem goes (the user: "logodagi frame
   kerak emas"). After the intro the page settles into a light landing built from real product data. It takes UZEX-final's
   visual language (light surfaces, the brand palette from the tokens, rounded cards, a ticker and sparklines of observed data),
   not its identity: no UZEX logo or name, no state-service framing, and the footer disclaimer stays.
7. **The market simulation is shown in the dashboard (directive 05).** The workspace home and `/simulyator` show the
   market digital twin as a working system: agents, price propagation, baseline against scenario, playback of computed
   states, consumer impact and detector evaluation. All of it is labelled "Simulyatsiya" and never mixed with
   observed data.
8. **Nothing from 01–05 is silently dropped.** `docs/directives/GAPS.md` lists every requirement area with its status
   (done, in progress, not started, or not possible and why) and its owner session.

## Supervisor clarifications for 04 (audit of the repo and data, 2026-12-02)

04 supersedes 01–03 on product logic, analytical priorities, navigation, monitored scope and simulation. The user
decisions above still override every directive. These points fill gaps that 04 leaves open; the user can change any.

1. **Source folders.** 04's `uzexfinal` is two read-only folders here. `~/Desktop/UZEX-final` is the team's earlier
   project (design kit and code, no market data). `~/Desktop/UZEX(saralash)/uzex_spot_data` holds the organizer's
   500,000 synthetic deals, read in place through `XRAY_REGISTRY_DIR`.
2. **Real UZEX data first.** `data/reference/uzex-shakar-2024.csv` (uzex.uz monitoring, contracts 17065 and 2374)
   already has date, seller, specification and the daily minimum and maximum price, so the daily matrix runs on
   observed data. Add products only through verified public uzex.uz sources: respect their terms, rate-limit, keep
   raw files with sha256, invent no endpoints. Minimum and maximum stay separate series; their average is never shown
   as a transaction price.
3. **Synthetic registry.** Shown only in an explicit synthetic evaluation mode with a persistent label. Its seller
   names are never linked to real enterprises (pseudonymise any that match a real company), and its prices are never
   called retail or market prices.
4. **Data classes.** The six classes of 04 extend the current provenance enum in one lead-owned contract (backend
   enum, generated web types), not a second enum. Groups, controls and baselines stay single-class. Observed-family
   inputs (observed public, observed authorised, aggregated) may feed one explanation with lineage; its outputs are
   `ESTIMATED_PARAMETERS`. `SYNTHETIC_EVALUATION_DATA` and `SIMULATION_OUTPUT` never enter an observed analysis;
   observed data enters a simulation only as calibration targets or parameters, with lineage.
5. **Registries.** Registry A comes from the current consolidated text on lex.uz, stored with URL, retrieval date,
   hash and version; no hard-coded product count. Registry B's ten goods are the team's list: store them with the
   status "team list, legal source not yet verified" until a legal source is found.
6. **Geography.** No store coordinates exist (narxtahlil is weekly district data: date, district, product, value),
   so no PostGIS, H3, GeoPandas or MapLibre for now. District views use ECharts; a map needs a boundary file whose
   licence allows use, with attribution, otherwise a district table. Catchments are listed in Data and Methodology as
   a data prerequisite, not as an empty page.
7. **Simulation engine.** Vectorised NumPy (already a dependency), not Mesa. Seeds through `numpy.random.SeedSequence`
   streams; baseline and scenario share common random numbers; agents decide simultaneously from the previous day's
   state. Scenario configuration, run metadata and the truth table live in PostgreSQL; bulk daily observations are
   immutable Parquet or DuckDB artefacts with sha256. Only the evaluation service reads the truth table, enforced by a
   module boundary and a test. Throughput claims come from a measured 300 × 30 × 730 benchmark.
8. **Order under the 48-hour clock.** Stage A short; then B (registries and UZEX surveillance) and E (simulation
   engine, detector evaluation, consumer impact) in parallel; then C, D and F; G after the services it calls exist;
   H throughout. The demo spine stays: a judge uploads a CSV and the card is recomputed from its source rows. Until
   Stage G the AI analyst stops at its core (SDK client, run lifecycle and SSE, budgets, owner-scoped sessions, a
   registry that lists only implemented tools).
9. **Screens.** Existing `/ish/*` routes keep working. A navigation entry appears only when its screen shows real
   computed results; no `PendingArea` placeholder stays in the final navigation. UI copy is Uzbek Latin; class badges
   such as "Kuzatilgan · ochiq manba", "Kuzatilgan · ruxsatli", "Agregat kuzatuv", "Baholangan", "Sintetik baholash",
   "Simulyatsiya". Red marks a documented monitoring condition and always comes with an icon or text.

## Library decisions (from evaluating the references in 02)

| Responsibility | Choice | Not used, and why |
|---|---|---|
| Analytical charts | Apache ECharts (Apache-2.0), modular imports, one `<Chart>` wrapper themed from `--tz-*` | A second chart library |
| UI motion | `motion` (motion.dev, MIT): layout, panels, tabs, dialogs, sliding numbers | GSAP: the only cinematic timeline is the intro, which has its own engine |
| Generative UI | Own typed, versioned block protocol and component registry | a2ui and AI SDK Elements as code (other protocol, Tailwind and AI SDK); their interaction patterns are fine |
| Streaming text | Structured blocks rendered as text | streamdown (responses are not free markdown) |
| Reveals | Motion or CSS, a few deliberate moments | reactbits pro (paid licence: do not copy) |
| Visual review | `heydamir/unslop` as a checklist | |

Region maps need an Uzbekistan admin-1 boundary file with a licence that allows use (with attribution).

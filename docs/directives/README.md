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
| `06-narx-nazorati-visual-brief.md` | «Narx nazorati» visual brief: a Tashkent district map with dated values, region → evidence down to the source row, the UZEX episode jump, store DNA as a decision history, simulator controls and result together, MapLibre/PMTiles/Rive/SHARP evaluations, a 90-second demo and acceptance tests. Written against `~/Desktop/hackathonuzdec2` (read-only parity reference). |
| `07-investigation-hypothesis-engine.md` | Investigation Hypothesis Engine: market events, a versioned registry of 14 economic hypotheses evaluated against evidence (supported / contradicted / unresolved / insufficient, never probabilities), an evidence graph, an action engine, DNA, twin, NarxStat and Claude integration, a 7-region workspace, 15 validation scenarios. |
| `08-ui-ux-repositioning.md` | UI/UX repositioning of the whole workspace: a visual system with content-aware layouts, compact shapes and a palette derived from the FairTech site; the Monitoring Center as a command center; the AI Analyst as a generative research canvas with a typed block registry; a redesigned 3D mascot; ten screens each with its own composition; verification with screenshots. |
| `09-master-optimization.md` | Master optimization: one connected Observe → Explain → Investigate → Simulate → Evaluate system; reference audit; implementation matrix from execution; canonical data foundation; a retail intelligence engine (collection, product identity, availability, promotion, substitution, international benchmark); UZEX, Market DNA, hypotheses, explanation, local market and digital twin optimization; a unified investigation canvas with market replay; the adaptive analyst workspace; measured performance; security; consolidation; acceptance workflows A-G; a final report. Carries the user's answers: hide the intro's NAMUNA panel; the mascot is Mezon. |
| `10-cinematic-intro-signature-navigation.md` | Cinematic intro and signature navigation: a Gradient ASCII field behind the State Emblem in the intro, synchronised with its phases; a line-based sidebar with a travelling active marker, contextual groups and collapse; the real-versus-simulation context in navigation; one motion language from the intro into the workspace; performance and accessibility checks. |
| `11-spatial-market-intelligence-financial-terminal.md` | The user's critical dashboard task ("Dashboard uchun juda muhim critical topshiriq bor"): one market intelligence terminal with seven synchronised views over a full-screen 3D map of Uzbekistan, TradingView Lightweight Charts for price series and ECharts for analytical graphics, a ticker, a market watch table, heatmaps, Market Replay across charts and map, investigation, simulation and the analyst in context; data quality first; measured performance. |
| `12-final-frontend.md` | The final frontend task (Uzbek): Bricolage Grotesque and IBM Plex Sans, a two-level navigation, deep redesigns of Monitoring, Mahalliy bozorlar and the signal evidence, a real 3D optical-instrument mascot, the scope, region-label and unit fixes from the 2026-12-03 monitoring audit, and acceptance at 1440×900 and 390×844. Round F2 (decision 71). |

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

9. **Current, provable numbers; a real product (directive 05 item 7).** The hackathon framing is gone ("AI-11", demo,
   sample and hackathon wording leave the UI; the organizer registry keeps its own label in evaluation mode only).
   - Every headline percentage is computed over a window that ends at the series' latest observation and shows
     "holati: dd.mm.yyyy". A series is stale when its latest observation is older than 2 × its expected cadence + 7
     days at the snapshot build date; stale series are shown as stale with their date and are never a headline.
   - Every headline has a stable `number_id` and evidence (source URLs with retrieval times, raw-file sha256, the exact
     rows with lines, the formula, the method version), a downloadable evidence pack, and `xray verify <number-id>`,
     which recomputes the number from the stored raw files. A test runs verify for every landing headline.
   - Sources refresh daily through a scheduled job (refresh → build and promote → surveillance); freshness and
     failures show on /manbalar.
10. **Evidence states stay the five of directive 04.** A factor whose interval lies wholly on the side of the move but
    explains only a small part of it is `consistent_with_available_data` with `details.minor_contribution`;
    `contradicted_by_available_data` means only the other side.
11. **Fiscal receipts are built for real (user context of 2026-12-02).** Session `fiscal` builds the canonical receipt
    model, receipt integrity, the MXIK mapping and daily branch and SKU series, with two input paths: an authorized
    export import (versioned schema, ready for the day access is granted, tested only on a fixture) and real receipts
    entered by analysts from the official receipt page opened in their own browser. That page's data API is signed with
    a key embedded in its code; calling it from our server or web client would get around an access control, so the
    product never reads receipt pages. Each entered receipt keeps its link and an optional saved copy with its sha256;
    its class is observed_public, an analyst-submitted sample, not a census. Receipts are never fabricated and no
    integration is claimed before it exists.

12. **Directive 06 applies to this product; hackathonuzdec2 is a read-only parity reference.** Nothing it computes may be
    lost here (upload cleaning counts, adjacent-day change, consecutive rises and rise start, the one-month scenario
    formula, the xlsx export without formulas). Its data is never copied: anything needed is re-fetched from the
    original public source under these rules.
    - **Map:** supervisor clarification 6 ("no MapLibre for now") is superseded. MapLibre GL JS with local GeoJSON
      district boundaries, each contour checked for name, source, date, licence and geographic fit (OSM admin
      boundaries or geoBoundaries ADM2, licences verified, never assumed); an optional local PMTiles extract with local
      glyphs and sprites and visible attribution; no CDN. Without WebGL, a dated district table with the same
      selection and evidence path. No store points without verified coordinates.
    - **Libraries:** MapLibre and pmtiles join the table once their licences are verified. Rive only if `motion` cannot
      do the date strip → evidence sheet transition, with the runtime licence and the CLI and agent terms recorded.
      SHARP is an optional experiment off the demo path: licence checked, output labelled «AI rekonstruksiyasi»,
      nothing derived from it.
    - **Persona:** "Raqobat qo‘mitasi tahlilchisi" is the user persona, not branding: no committee or state identity
      in the UI.
13. **uzex.uz monitoring: only the open 4-week window (final: the user's decision of 2026-12-02 ~16:18, verbatim: "ochiq
    4 haftalik ma'lumot bilan davom eting yana malumotlarni topla imkoni bolsa yoki nimadir qil").** uzex.uz states that the
    last 4 weeks are open to all and older data is a paid subscription. Fetches never reach back further than 28 days;
    a document retrieved on day D admits only observations from D − 28 days onward; older rows already stored
    (including `data/reference/uzex-shakar-2024.csv`, fetched on 2026-12-02 for a 2024 window) are
    excluded from every snapshot and surface; the 2024 file and its derivative leave the repository (removal recorded in
    `data/reference/SOURCES.md`; history is not rewritten). There is no subscription. History accumulates forward from
    the open window, archived daily with sha256 and fetch date, and more open sources are collected (data's queue).
    Directive 06 frame 3 uses the most recent open-window episode, or says that none exists.

14. **Directive 07 radii.** Its "compact 4–8 px where appropriate" is met by the UZEX-final 6 and 8 px steps for the
    workspace's tables, controls and panels (decision 5); no new radius override and no oversized cards.
15. **Directive 07 persona.** The Competition Committee analyst is the user persona only (decision 12): no committee or
    state identity in the UI; the product is not a UZEX or state service.
16. **Directive 07 routes.** `/investigations/:id/hypotheses` is adapted to the Uzbek workspace and the existing cases
    (`contracts/investigations.py`), e.g. `/tekshiruvlar/:id/gipotezalar`, entered from signals and alerts, episodes,
    essential goods, DNA, local markets and existing cases.
17. **Directive 07 colour.** Green is supporting evidence, never innocence; amber is unresolved; red only for a
    validation failure or a documented rule deviation, always with an icon and text; neutral is untested or unavailable.
18. **UZEX history in hypotheses.** Decision 13 holds: UZEX hypotheses (H04, H10, H13) use only the open 4-week window
    and the forward daily archive; anything needing a longer history returns INSUFFICIENT_DATA naming the window.
19. **H03 inflation.** INSUFFICIENT_DATA until an official CPI series is ingested with URL, date and sha256, with the
    circularity disclosed (the product is in the index). Session data checks whether stat.uz or SIAT CPI is openly
    downloadable under robots and terms; if a person must download it, the exact file list goes to the user.
20. **Fiscal in hypotheses.** Manual receipts (fiscal path b) may feed H06 and H14 only where present; there is no bulk
    receipt access, so scenario 11 returns INSUFFICIENT_DATA and no receipts are invented.
21. **NarxStat.** The weekly CSV export is under the robots-disallowed `/api/`, so a person downloads it; the user's 9
    files are `narxstat_weekly`, regional and district aggregates, not enterprises. Integration status: "file import; no
    live API".
22. **Geography in hypotheses.** No store coordinates exist, so H09 catchments on real data are INSUFFICIENT_DATA;
    scenario 8 runs on synthetic fixtures with coordinates. A district is not a market.
23. **Synthetic data in hypotheses.** The organizer registry only in synthetic evaluation mode; scenarios 3, 4 and 12 use
    isolated synthetic fixtures (tests) or labelled simulation output, never real enterprise names.
24. **Claude in hypotheses.** The engine runs fully without the API key; analyst tools are registered only once their
    service exists; Claude never changes an assessment state; no probabilities or confidence percentages.
25. **No new dependencies for directive 07.** numpy, scipy, pandas, scikit-learn, ruptures and statsmodels are already
    there; the evidence graph is relational in PostgreSQL (no graph database).
26. **Directive 07 contracts first.** `MarketEvent`, `HypothesisDefinition` and `HypothesisVersion`,
    `HypothesisEvaluation` (two separate status dimensions), `EvidenceItem` and `EvidenceRelationship`, `EvidenceRequest`
    are written first in `contracts/` and `docs/architecture/CONTRACTS.md` and generated for the web. The registry is
    versioned data with a methodology version, not code branches or hard-coded text.

27. **Rules that bind through the redesign (directive 08).** Every number comes from the analytics services. There are no
    decorative or fake charts; a "live" or rotating panel rotates only among real series. A "qurilmoqda" placeholder is
    replaced by an honest, integrated partial state, never by invented values. Observed data and simulation output are
    visibly distinct on every panel. The intro, the emblem rules and the footer disclaimer are unchanged, and the
    product is never presented as a UZEX or state service.
28. **Workspace radii (directive 08 supersedes decision 5 for the workspace).** 6 px for controls and tags, 8 px for
    panels and tables, at most 12 px for dialogs and popovers; no 16 or 24 px analytical surfaces. The landing keeps its
    own shapes.
29. **Palette.** Derived from the FairTech hackathon site, with its URL and retrieval date recorded in
    `docs/design/DESIGN_SYSTEM.md`. The `--tz-*` token names stay and their values are retuned. Red marks genuine alerts,
    amber caution or an unresolved state, blue and cyan active analysis; no decorative neon.
30. **Mascot.** The existing animated 3D asset is UZEX-final's KUBI, the team's earlier project: procedural three.js
    code, not a model file. That folder is read-only; the code is ported into `web/src/features/mascot` and re-art-directed
    as a hard-surface analyst robot (navy and graphite body, cobalt and cyan accents, amber only as a warning state) with
    no UZEX identity. It is lazy-loaded, has a static fallback, respects reduced motion and never appears on dense
    operational screens. Working name "Mezon", pending the user's confirmation. Provenance and measurements go in
    `docs/design/MASCOT.md`.
31. **3D dependencies.** Plain three, already a dependency and used by the intro. React Three Fiber only if the port
    needs it, after its licence and chunk size are recorded; no drei and no gsap (`motion` covers them).
32. **Generative UI.** The analyst's existing typed registry (`blocks.v1` with server-side validation) is extended with
    the block types of directive 08; there is no second registry and no arbitrary UI from the model. The same web
    components render in the screens and in the analyst's canvas.
33. **Event name.** Each directive keeps the user's words for the event. The interface names no event (decision 9), and
    the product name stays.
34. **Readiness (refines clarification 9 of 04).** An area is listed in production once its honest partial state is
    verified in a real browser; it does not wait for full data coverage.
35. **Workspace home.** The command center at `/monitoring` is the workspace home and `/ish` redirects to it. The
    simulation summary of directive 05 item 4 stays on it as a clearly separated, labelled panel.
36. **Order and ownership for directive 08.** The visual system (tokens, workspace shell, layout primitives, chart theme)
    lands first from one owner (session web); the screens then follow in parallel, each in its owner's feature folder.
    Shared files change only through their owner; the gate and merge rules are unchanged. Sessions verify on their own
    stacks; the lead and the supervisor check the shared stack. Creating logins for sessions on the shared development
    database is blocked by the permission system and is not worked around.

37. **Directive 09 extends 08.** The redesign of 08 continues on the current contracts. Section 20's order governs the
    new data work: audit, inventory and baselines first; then the canonical data and the retail engine; then their
    connection to surveillance, DNA, explanation and hypotheses; then local market, digital twin and consumer impact;
    then the investigation canvas and the analyst workspace; then the frontend and mascot; then full verification.
38. **User's answers of 2026-12-03.** The mascot is named **Mezon** (decision 30 confirmed). For the intro, the user
    chose option A, verbatim: "(A) Telefon/planshet joylashuvini tuzatish va namuna yozuvi bilan sotuvchi raqamlarini
    birga yashirish (tavsiya etiladi)." The illustrative sample panels, the HUD caption "SINXRON SIGNAL · 3 MUSTAQIL EGA
    · NAMUNA", the "SOTUVCHI A/B/C" labels with their invented figures and the "NAMUNA" tag are hidden together through
    `timeline.ts` flags, and the phone and tablet layout (390 and 768 px) is fixed by one guard in the intro engine's
    layout choice, which the user's choice approves. Nothing else in the intro changes, and the intro tests stay green.
    The words "namuna" and "sintetik" in the registry sample's labels on workspace surfaces stay (CLAUDE.md).
39. **FairTech palette source.** https://hackaton.fairtech.uz/ (a single-page application, dark by default). Values are
    read from computed styles in a real browser in both themes and recorded with the URL and retrieval date; nothing is
    guessed (refines decision 29).
40. **Retail intelligence (section 6) belongs to session fiscal**, renamed retail and fiscal intelligence, in
    `modules/retail`. There is one product catalogue (session data's); retail adds source SKU and GTIN identities and
    the five relationship types that reference it. Collection rules: evidence of robots.txt, terms and permission is
    recorded in `data/reference/SOURCES.md` before any adapter is written; documented APIs and feeds come first; no
    login, captcha or paywall is bypassed; a generic User-Agent, at most one request per second, backoff. A recurring
    collector is enabled only after the user confirms its source, frequency and permission evidence. A catalogue
    collected today is not history: history begins at the first successful collection, and no past price is filled in.
41. **One canonical reader.** Session data adds one reader of `obs.*` in `modules/observations` (eligible rows, stated
    units, the as-of cutoff, evidence and labels). It becomes the required path: each owner switches module by module
    with a parity test showing equal numbers before and after; no module keeps its own interpretation.
42. **Shared Market DNA.** `GET /market-dna/parameters` (entity, product, as-of) serves stored parameter sets with
    the states OBSERVED, ESTIMATED, ASSUMED_FOR_SIMULATION and NOT_IDENTIFIABLE. Explanation, simulation and the hypothesis
    engine reuse them by id and record which set they used.
43. **Fiscal data and the model provider.** An analyst tool over receipts returns aggregates only. Receipt lines, tax
    numbers and personal data never go to the model provider; a test scans every provider payload.
44. **Baselines before change.** Performance numbers and screenshots of every screen are captured before the visual
    system of 08 merges: the lead captures the parts that need a login on the shared stack, the review session the rest.
    The "after" numbers come from the same commands; no improvement is claimed without both.
45. **One implementation matrix.** `docs/architecture/IMPLEMENTATION_STATE.md` (lead) lists each capability and
    workspace route as VERIFIED_WORKING, PARTIALLY_IMPLEMENTED, BROKEN, MISSING or EXTERNAL_PREREQUISITE, each with the
    command or request that proved it. Documentation never counts as proof.
46. **Market Replay** replays stored observations only, with missing days left empty, and is labelled as historical
    replay ("Tarixiy takrorlash — saqlangan kuzatuvlar"), visually distinct from the simulator.
47. **Workflow B needs real daily exchange data.** Under decision 13, uzex.uz daily data accrues from the open window
    onward. Until a daily series exists for a Registry A contract, Workflow B is recorded as EXTERNAL_PREREQUISITE (time)
    and is never run on the synthetic registry as if it were real.
48. **International benchmarks** appear only with verified, accessible data and defensible product matching; otherwise
    the capability is documented as unavailable. A domestic price is never called excessive because a foreign price is
    lower.

The user's orders of 2026-12-03, verbatim: "intro pagedagi frame shart emas o'tkazib yuborish iconga almashtirish kerak yoki olib tashlash kerak va landing page ham hozir bizga umuman mos emas hohlasin olib tashlasin va tizimn tugagandan song hakamlar tolaqonli foydalanib korishi uchun tayyor loginlar bolishi kerak uzexfinal projectda qilingan kabi".

49. **Intro skip control.** The skip control loses its frame: an icon-only button labelled "O‘tkazib yuborish" for
    assistive technology, with no bordered Esc box. Esc and any interaction still skip, and the intro tests stay green.
50. **The landing page is removed.** The public flow is the intro on a first visit, then the sign-in page (`/kirish`);
    a signed-in visitor goes straight to the workspace home (`/monitoring`), and `?intro=replay` still plays the intro.
    The footer disclaimer moves to the sign-in page, the only public screen left; the State Emblem appears only in the
    intro. The proof of directive 05 item 7 is kept inside the product: current numbers with stable ids, evidence,
    packs and `xray verify` become a workspace component in the command center. Public endpoints used only by the
    landing page are removed with it, and `/metodologiya` moves into the workspace under "Ma’lumot va metodologiya".
51. **Judge logins.** One fictional account per IAM role, labelled fictional, with one-click sign-in and no password, so
    no password is ever committed or shown. The sign-in answers 404 unless the judging deployment sets an explicit flag
    (off by default); every sign-in is audited and rate limited. Each account uses every feature of its role, and its
    writes (uploads, cases, runs, analyst sessions) stay its own; no persona can change shared state (source
    management, snapshot builds and promotion, other users' accounts). The persona of the admin role still sees those
    screens, read-only or as a dry run that changes nothing, with the visible note "hakam rejimi: o‘zgartirish
    o‘chirilgan": a judge never meets a bare 403 on a feature the product has. `xray judges reset` re-seeds the personas and
    deletes their data, and an end-to-end test signs in as each persona, opens its home and main features, checks that
    a shared-state change is refused with that note, and signs out. Turning the flag on in the judging deployment is a
    deployment change the user confirms. Built now and enabled when the system is finished; the pattern follows the team's earlier project
    (UZEX-final's persona sign-in, read only).

52. **Nothing from directive 09 is deferred.** The user's words of 2026-12-03, verbatim: "oxirgi optimize promtim boyicha
    barcha narsa qoshilsih kerak skip yoki shunga oxshash narsalar bolmasin". Every section is built in full, and
    directive 09's own honesty rules still bind: no fabricated prices, no comparison without defensible matching and
    verified data, mahalla analysis where data exists, no fictional polygons. Where the data does not exist, a capability
    ships with tests on fixtures or uploads and an honest state in the interface; that counts as built. No GAPS row ends
    as "deferred". The international benchmark (section 6.7) gets its own session, intl; substitution (6.6) stays with
    retail (session fiscal) with its digital-twin integration in session simulation; every twin factor of section 12
    belongs to session simulation; mahalla level and estimated catchments (section 11) belong to session atlas.

53. **Demo data where real data is missing (the user's order of 2026-12-03).** Verbatim: "bu yerda mock malumotlarni
    ham ishlatib ketishimiz mumkin bu hozir hackathon biz maximal ochib berishimiz kerak barcha funksiyalarni
    ishlamayabti u yetmayabti malumot yetmayabti degan saytdagi textlar bizning minusimizga olib keladi". Real data is
    used wherever it exists. Where it does not, every feature works on a synthetic demo dataset: generated
    deterministically by a documented, seeded generator, registered as its own dataset of the class
    synthetic_evaluation with the flag `demo`, built into the snapshot and computed by the same analytics services, so
    no number is hard-coded in a screen. Screens show the working feature with one small neutral badge, "Namuna
    ma'lumot", in place of empty or unavailable texts. What still binds: synthetic data is never presented as real;
    classes never mix in one analysis; maps use real boundaries, and demo stores or catchments are labelled points and
    areas, never presented as real Uzbek geography; the product is never presented as a UZEX or state service. This
    supersedes decision 52's "honest empty state" wording: where data is missing, the demo replaces the empty state.
    CLAUDE.md's rule on numbers was amended to match on the user's own instruction in the lead session (2026-12-03,
    verbatim: "CLAUDE.md qatorini almashtir"), and only that line changed.
54. **uzex.uz daily collection (the user's decision of 2026-12-03).** Verbatim: "a — faqat oxirgi 28 kun biz tarihni ham
    ozimizda saqlab qolishimiz mumkin buni yangi yechim sifatida berishimz mumkin loyiha hackathonda o'rin olsa unday
    kelishuvlar keyin bo'ladi". The daily collector is installed (06:30 Tashkent). Screens and analyses default to the
    last 28 days; raw pages and observations older than 28 days are kept, not deleted, and shown as the platform's own
    history accumulation; an agreement with uzex.uz may follow if the project places. "Manba: www.uzex.uz" with its link
    appears on every uzex surface and export, as the site's terms require.
55. **The intro is never hidden (the user's order of 2026-12-03; it overrides part of decision 50).** Verbatim: "intro
    qolishi kerak umuman yashirmasligi kerak u animatsiya kerak bo'lsa saytning qaysidir qismida ishlatilsin respublika
    gerbini visual animatsiya buni ui chi biladi tepadagi promt esingdami ui ni togirlash ozgartirish boyicha". `/`
    plays the intro on every load, for every visitor, signed in or not; reduced motion, Save-Data and no WebGL show the
    static emblem composition with a continue action, never a redirect. The skip icon (49) stays. The emblem's
    animation is also used where it fits: as the national-context hero beside the sign-in form (the intro's final pose,
    with a slow idle light sweep from `timeline.ts`'s `sampleRest`, played by an additive engine method that leaves the
    `/` sequence byte-identical; off under reduced motion), as a still in the workspace's
    first-load state; never on dense analytical screens, never reading as a UZEX or state service, the footer
    disclaimer kept, the WebGL code lazy. Not on the methodology page: inside the workspace the emblem above our own
    method would read as a state seal (2026-12-03, sessions landing and web, accepted by the lead).

56. **UI after the user's order of 2026-12-03 (it supersedes decision 28's flattened workspace radii).** Verbatim: "UI
    boyicha max ultracode ishlasin session qaysi bo'lsa ham va shapelarni uzexfinaldan corner radiusdan olishi kerak
    colorlar boyicha ham organsin va dashboard umumiy grafikani kormoqchiman promtni ham tekshir ortiqcha textlar
    shapelar bolmaydi". The workspace uses UZEX-final's radius scale (6, 8, 12, 16, 24, composer 28). Colours learn
    UZEX-final's neutral system (grey borders, text, surfaces, hovers, warning and success tones); the product keeps its
    own cobalt primary (decision 39) and uses it for calls to action, because UZEX-final's brand blue and green are the
    uzex.uz brandbook colours, and the product is never presented as a UZEX service (CLAUDE.md). No "qurilmoqda" tags;
    page descriptions are one short line, longer text behind a disclosure or in the methodology; no filler shapes or
    empty surfaces (decision 53 fills them with labelled demo data). Data-class and simulation colours stay; text
    contrast stays at least 4.5:1. Every workspace screen is captured at 390, 768 and 1440 px after the change, with one
    overview, for the user.

57. **Directive 10, the intro's ASCII field.** The Gradient ASCII background (React Bits; licence MIT with Commons
    Clause, which allows use inside a product and forbids redistributing the component; its notice is kept with the
    port; nothing from the paid Pro set) is ported by hand, not installed through shadcn (no Tailwind here). It runs
    as one full-screen pass inside the intro's existing WebGL renderer and loop, not a second context, with the
    intro's own digit glyph set and font so foreground and background read as one system. Its phases A-D follow the
    existing timeline through `timeline.ts`; cursor scrambling and click effects are off; it mounts only while the intro
    runs and is disposed on exit; reduced motion and weak graphics get a still or nothing. The State Emblem, its
    materials, camera and choreography stay untouched; the intro's duration does not grow; its code stays in the lazy
    intro chunk. The user's directive is the approval for this engine addition.
58. **Directive 10, the sidebar.** A line-based navigation instrument: a navigation spine with short markers, one shared
    active marker that travels between destinations (`motion` layout animation; no new dependency), precision
    typography, groups by analyst workflow from the real routes only, restrained corners (the small end of decision
    56's scale), interruptible motion in the directive's 80-320 ms ranges, a persisted collapsed state with tooltips and
    full keyboard use, and reduced-motion support. No pills, glows, glass or decorative lines.
59. **Directive 10, real against simulated in navigation.** On the simulator and scenario routes the navigation shows a
    persistent text indicator ("Simulyatsiya — kuzatuv emas") and only real application state: the active run, its
    status, simulated date, progress, calibration set and scenario, read from the simulation API; demo runs carry the
    demo badge (decision 53). Nothing is invented for decoration.
60. **Directive 10, one motion language.** The intro hands over into the workspace (signed in) or the sign-in page
    (decision 55) with the ASCII field dissolving as the navigation spine appears; the spine's markers and typography
    take their precision from the field. No literal morphing of characters into navigation unless it is both
    exceptional and cheap.

61. **Directive 11 makes the workspace one terminal.** Seven connected views, each a route for deep links inside one
    shell: market overview `/monitoring`, spatial intelligence `/hududlar`, advanced charts `/grafik`, market heatmap
    `/issiqlik`, investigation `/tekshiruvlar`, market replay `/qayta-korish`, simulation `/simulyator`. The other
    workspace pages (Market DNA, price explanation, fiscal receipts, sources, the analyst, administration) live in the
    same shell and read the same state. The shell: compact collapsible navigation (decision 58's rail), a global toolbar
    with the mode switch, the ticker strip, a dominant canvas, the market watch panel, a resizable bottom chart and replay
    dock and the inspector; panels collapse, resize and go fullscreen; tablet and phone get their own composition. No new
    rail entries per mode. The "previous full-screen 3D spatial directive" that 11 names is not on file; 11 restates it and
    is read as complete.
62. **One workspace state (directive 11 section 13).** Every view reads and writes the terminal state defined in
    `docs/architecture/CONTRACTS.md` ("Terminal workspace state"); the URL is its source of truth, so every state is
    shareable and restorable. Session web implements it in `web/src/workspace/terminal/` under the lead's contract; other
    sessions consume `useTerminalState()` and never keep a competing filter for the same field.
63. **Dependencies (decision 31's rule: lazy chunks, licence and chunk size recorded when they land).** TradingView
    Lightweight Charts 5.3 (Apache-2.0) is approved for price time series, with the NOTICE and the TradingView
    attribution its documentation requires (the chart's attribution logo or a visible link). deck.gl 9.4 (MIT;
    `@deck.gl/core`, `@deck.gl/layers` and `@deck.gl/mapbox` only) is approved only where MapLibre's own layers cannot do
    the job, such as elevation that animates between replay frames, and only interleaved in MapLibre's WebGL context so
    the map stays one renderer; the reason is recorded. No other chart or map library. A basemap or terrain is optional:
    no tile.openstreetmap.org, no provider that needs an account or a key without the user's approval, licences in
    `data/reference/SOURCES.md`, and the map works without them.
64. **Geography is real or absent.** National, regional and district boundaries from OpenStreetMap (ODbL, attribution on
    every map view); observations drill down to the finest level a dataset has (district at most today); mahalla and
    enterprise points only with verified coordinates (none today); no district value derived from a regional average; no
    invented building heights. A simulation's geography is virtual: it is drawn as a labelled schematic and never on
    real boundaries, so no scenario effect is ever assigned to a real region.
65. **Elevation and colour are analytical.** Each map layer and extrusion states its method, unit, source, period,
    scaling, height range, missing-data behaviour, resolution, coverage and legend; signed values use a diverging colour,
    never a negative extrusion; scales stay fixed across comparable regions and replay frames; unavailable areas are
    neutral or patterned; a higher price is never shown as evidence of misconduct.
66. **Ticker and market watch: one read model, honest cadence.** Session data owns `GET /observations/market-watch`, a
    per-product-key read model over the current snapshot (latest comparable price, unit, date, cadence, change over a
    stated interval or null when not comparable, recorded-observation sparkline, regional dispersion, coverage, source
    status, data class and demo flag), with a provider registry through which fiscal adds its retail and receipt rows
    and surveillance its episode and signal counts, so the client computes no changes and makes one call. Product scope
    comes from the versioned registries; no simulated ticks and no "new transaction" for a rebuilt snapshot; no invented
    market capitalisation, volume or liquidity; a change a cadence cannot have (the 7-day change of a monthly series) is
    shown as not applicable, which is a definition and not missing data. Demo rows (decision 53) stand in only for
    products without observed rows, in their own labelled group, never ranked or coloured on one scale with observed
    rows.
67. **One visualization layer.** Lightweight Charts draws price time series in `web/src/charts` (`PriceChart`: line,
    area, baseline and step; the reported minimum-maximum as a band; candlesticks only with authentic OHLC, which no
    dataset has today; episode, event, data-quality and benchmark primitives; intervals 1W-ALL only where observations
    exist; no intraday). ECharts draws the analytical graphics (treemaps, heatmaps, distributions, correlation, valid
    waterfalls, Sankey on verified relationships, Market DNA, simulation). Both take the same data contracts and the
    shared formatting; indicators are documented calculations only.
68. **Heatmaps drill down.** Product tiles are equal-sized unless a documented weight exists; the regional heatmap is
    the map on real boundaries; the enterprise heatmap appears only where comparable observations exist; observed and
    demo tiles never share one colour scale; every tile opens its analytical context.
69. **Data quality before display, one review workflow (directive 11 section 20).** Extreme changes are audited before
    they are headlined. Data's record-decision queue is the single data-quality review workflow: data's build checks,
    data's section 20 audit and surveillance's price-data guard all feed it, a reviewer marks an item an artefact
    (quarantined) or a valid extreme (re-admitted), and every engine honours those decisions. Invalid observations are
    never read as misconduct, and valid extremes are never hidden.
70. **Third-party agent skills are audited before installation.** The TradingView Lightweight Charts skill is read in
    full by xray-review (commands, scripts, external fetches, overlap with existing skills) and installed only after the
    user approves, because it changes the persistent setup.
71. **Directive 12 is round F2 (2026-12-03, about 23:27).**
    - It runs after F1, the clean-up round in `docs/PRODUCT.md`.
    - It is the user's latest order. Within its own scope it overrides PRODUCT.md's "no new features" rule. That scope is:
      - typography;
      - the two-level navigation;
      - the redesign of Monitoring, Mahalliy bozorlar and the signal evidence;
      - the 3D mascot;
      - the business-logic fixes in its section 5.
    - Nothing else is added.
    - The current dashboard shows the latest observation. The dates in the directive are regression examples.
72. **Every working section is reachable.**
    - The bottom «Ma’lumotlar» node holds Manbalar, Fiskal cheklar and Chakana narxlar, with their labels unchanged:
      - the «Namuna ma’lumot» banner on the synthetic retail sample;
      - analyst-entered samples on receipts.
    - Boshqaruv stays a role-gated bottom item.
    - Fiskal cheklar and Chakana narxlar stay outside the core chain, and no core screen links to them.
    - Qayta ko‘rish, the one-month price scenario and the international benchmark stay hidden: they do not work correctly
      on real data today. They are listed as open in the F2 report.
73. **Type and art direction.**
    - Headings: Bricolage Grotesque. UI and numbers: IBM Plex Sans.
    - Both come as local WOFF2 from `@fontsource` (OFL-1.1), with only the weights in use loaded.
    - Bricolage Grotesque has no Cyrillic: Fontsource lists only latin, latin-ext and vietnamese. A heading in Cyrillic
      script falls back to IBM Plex Sans through the font stack.
    - The three Focotik reference images were not supplied. The art direction follows the directive's text: a cool
      off-white background, warm white panels, ink text, one cobalt accent, thin borders. The missing images are recorded
      as open.
    - Colours change only in `design-system/tokens.css`.
74. **The mascot becomes the optical instrument.**
    - It replaces the voxel robot as Mezon's form, and the name stays.
    - The form is one local GLB: at most 1.5 MB and 15k triangles, built by a committed script.
    - It has three states:
      - Kutish;
      - Tanlash;
      - Dalil tayyor, only after real data has loaded and never on an error or an empty result.
    - It has a poster fallback and a static pose for reduced motion, and its render loop pauses off screen.
    - It sits only beside the «Dalilni ochish» action, never over a table or the map.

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

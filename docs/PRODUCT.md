# What we are building

The product definition agreed with the user on 2026-12-03 at 22:35 (supervisor session), for the final round. Every
change from now on is checked against this page. Where it conflicts with an older directive, this page wins; the
decisions in `docs/directives/README.md` still hold where this page is silent.

## In one sentence

**«Narxlar skriningi»** is a workspace for a competition analyst. It watches price movements in Uzbekistan's goods
markets (exchange and retail), explains them with economic factors, and shows the cases that stay unexplained and merit
an investigation, in priority order.

## User and problem

- **User:** a Competition Committee analyst (Raqobat qo‘mitasi tahlilchisi). This is a persona only: the UI carries no
  state or UZEX identity.
- **Today's manual work:** copying uzex.uz prices into spreadsheets day by day, noting the date a rise starts, counting
  consecutive rises, and marking worrying moves in red.
- **The real problem:** seeing that a price moved is easy. The hard part is telling a market-wide shock (exchange rate,
  raw materials, season) from behaviour specific to one enterprise.

## The chain: Observe → Explain → Investigate → Simulate → Evaluate

The final round shows one complete chain, end to end, and every step of it must work flawlessly. The worked example
follows sugar (shakar) and the uzex.uz exchange data. Each step uses its own labelled data; data classes are never
mixed in one analysis.

| Step | What it does | Screens | Role in the final |
|---|---|---|---|
| Observe | Prices, signals and rise episodes | Monitoring markazi (`/monitoring`), UZEX kuzatuvi (`/uzex`), Narx terminali (`/grafik`) | core |
| Explain | An enterprise's usual pricing behaviour (Market DNA); a price move split into factors with the unexplained residual | Korxonalar va Market DNA (`/korxonalar`), Narx izohi (`/narx-izohi`) | core |
| Investigate | A signal becomes a case; 14 economic hypotheses judged on evidence, never as probabilities; the AI analyst helps | Tekshiruvlar (`/tekshiruvlar`, with `/gipotezalar`), AI tahlilchi (`/ai-analyst`) | core |
| Simulate | The digital twin: shocks and hidden-coordination scenarios in a virtual market | Bozor simulyatori (`/simulyator`) | core |
| Evaluate | How accurately the detectors work on the synthetic test split | inside `/simulyator` | core |

Supporting screens stay in the navigation because they run on real open data and serve the chain:

| Screen | Why it stays |
|---|---|
| Muhim tovarlar (`/tovarlar`) | Real narx.stat.uz and SIAT retail series for essential goods |
| Mahalliy bozorlar (`/hududlar`) | Real narx.stat.uz regional and district prices on the map |
| Issiqlik xaritasi (`/issiqlik`, a terminal mode) | Real observed changes as a heatmap |
| Ma’lumot va metodologiya (`/manbalar`) | Sources, freshness and method: the basis of trust |
| Fiskal cheklar (`/cheklar`), Chakana narxlar (`/chakana`) | Reachable from the bottom «Ma’lumotlar» node only (directive 12, decision 72). Their labels are unchanged: analyst-entered receipt samples, and the synthetic `demo_retail` sample with the «Namuna ma’lumot» banner. Outside the core chain; no core screen links to them |
| Boshqaruv (`/boshqaruv`) | System administration |

Hidden from the navigation in the final, because they do not work correctly on real data today: the code stays, the route stays reachable by URL, `ready = false`, and no core
screen links to it. Each is recorded as a next stage.

| Screen | Why it is hidden |
|---|---|
| Qayta ko‘rish (`/qayta-korish`, a terminal mode) | Review's live verdict (2026-12-03 23:20): HIDE. The entry from `/grafik`'s default view finds no series to replay, and the bare page shows parameter names |
| International benchmark (`/api/v1/intl/*`, no screen) | Its only data is the generated `intl_demo`, so it is not generated in the final and leaves `/manbalar`; the real comparison (stat.gov.kz with CBU factors) is the next stage |
| One-month price scenario (`/simulyator/bir-oylik`) | Development-only in the final: `PRICE_SCENARIO_READY` becomes `false` (it is `true` on 877b019) |

## Data: three classes, never mixed

The labels below are the ones the code already shows (`web/src/features/shared/dataClass.ts`, mirroring
`DATA_CLASS_LABELS_UZ` in `server/src/xray/core/schemas.py`). They are not renamed in the final.

1. **Observed open sources** come first on every core screen.
   - Sources: uzex.uz (the open 4-week window only, decision 13), narx.stat.uz, SIAT and the CBU exchange rate.
   - Labels: «Kuzatilgan · ochiq manba», and «Agregat kuzatuv» for official aggregates.
2. **Organizer sample:** the organizer's fictional sample of exchange deals.
   - Class `synthetic_evaluation`.
   - Labelled «Sintetik baholash — tashkilotchi namunasi» (as a badge, «Sintetik baholash»).
   - Never called retail prices.
3. **Synthetic demo data and simulation:** only where real data is missing (decision 53).
   - Generated demo datasets are class `synthetic_evaluation` and carry the «Namuna ma’lumot» banner, which says they
     are synthetic.
   - Digital-twin output is `simulation_output`, labelled «Simulyatsiya».
   - In the final, both appear only in simulation and evaluation, and are never presented as real.

## What it is not

- It does not pronounce anyone a cartel. A signal is a place in the investigation queue, not a probability.
- It is not a state or UZEX service. The footer disclaimer says so and stays.
- The AI does not invent numbers. Every number comes from an analytics service over the current snapshot.

## Final-round rules ("clean soft")

No new features. The work is making what exists correct, clean and consistent, in this order:

1. **Core screens are correct.** Every core screen:
   - opens with real data;
   - has no console error;
   - has a complete Uzbek copy, labels and empty states;
   - has no half-built panel.
2. **Non-core is hidden or set apart.** The hidden areas above get `ready = false`; the receipt and retail screens
   live only under «Ma’lumotlar»; no core screen links to either.
3. **Code hygiene, with no behaviour change:**
   - dead code, unused exports and components, duplicates;
   - hard-coded values outside tests;
   - lint and type warnings, flaky tests.
4. **Docs match the code:** README, `docs/PROGRESS.md`, `docs/architecture/CONTRACTS.md`, and `docs/directives/GAPS.md`
   with every unbuilt item marked as a next stage. Setup works from the README.
5. **Large-file splits come last.** Examples: `EntityPage.tsx`, `MonitoringPage.tsx`, `analyst/tools.py`,
   `hypotheses/service.py`. They are done only after 1–4, with no behaviour change and the full gate green.

## Round F2: the final frontend (directive 12)

The user's frontend task of 2026-12-03 (about 23:27, `docs/directives/12-final-frontend.md`) runs after F1. Within its
scope it overrides the "no new features" rule above (decisions 71-74 in `docs/directives/README.md`):

- typography (Bricolage Grotesque headings, IBM Plex Sans UI and numbers);
- the two-level navigation: Kuzatuv, Tahlil, Laboratoriya, Ishlar, and «Ma’lumotlar» at the bottom;
- deep redesigns of Monitoring, Mahalliy bozorlar and the signal evidence;
- the optical-instrument mascot, which replaces the voxel robot as Mezon's form;
- the scope, region-label, unit and stale-filter fixes from the 2026-12-03 monitoring audit.

Acceptance:
- 1440×900 and 390×844, in the normal, empty, loading and error states, with the keyboard;
- before and after images (the before set is in `var/f2/before`);
- the GLB and the script that builds it, and the font licences;
- a 60-second judge path, with every unfinished item left open.

One gate for every round: the server's ruff, mypy and pytest, and the web's typecheck, lint, test and build, with the
index chunk under the 400 kB budget. Rounds deploy to the live demo after the supervisor's audit.

# Session `hypweb`: directive 07, the investigation workspace (7 regions)

Read `docs/sessions/_common.md`.

**First, `git merge lead/docs`.** Then read:
- `docs/directives/07-investigation-hypothesis-engine.md`: `<frontend_investigation_workspace>`, `<visual_direction>`, and the result and evidence contracts;
- README decisions 14–24;
- `docs/design/DESIGN_SYSTEM.md`;
- `docs/directives/02-motion-and-generative-analytics.md` §3 and §6.

The lead session is `competition-xrayai-d2`.

## You own

- **`web/src/features/hypotheses/**`**, the route `/tekshiruvlar/:id/gipotezalar` (decision 16).
- **Entry links** from signals and alerts, episodes, essential goods, DNA, local markets and existing cases. Agree each placement with that screen's owner: xray-web for /uzex, /monitoring and /tovarlar; xray-dna; xray-atlas for /hududlar; xray-surveillance for cases.

## Build

Build against xray-hypotheses' contract (`server/src/xray/contracts/hypotheses.py`, once drafted and approved), generated types, and recorded API responses. Never invent results.

The seven regions:
1. **Event summary.**
2. **Observed versus expected price.** Observed is solid; expected comes with its interval.
3. **Hypothesis matrix.** Two separate status dimensions. Never a probability.
4. **Evidence inspector.** Rows link to `/sources/lineage`.
5. **Factor explanation.**
6. **Counterfactual laboratory.** Simulation output, labelled.
7. **Investigation action queue,** from the action engine.

Visual rules:
- **Colour (decision 17):** green is supporting evidence, never innocence; amber is unresolved; red only for a validation failure or a documented rule deviation, always with an icon and text; neutral is untested or unavailable.
- **Radii:** 6 and 8 px (decision 14).
- **Text and motion:** tabular figures; reduced motion respected.
- **Identity:** no committee or state identity.

## Done

- ready=false until verified on a real stack.
- The full checks (`_common.md`, Commits), plus browser checks at 1440, 768 and 390 and with reduced motion.
- Then message the lead.

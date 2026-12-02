# Session `simweb`: the market simulator screen and the dashboard simulation panel (directive 05, P0.4)

Read `docs/sessions/_common.md` first. Then read:
- `docs/directives/05-ui-critique-and-market-simulation-dashboard.md`, item 4;
- in `docs/directives/04-strategic-pivot-surveillance-dna-digital-twin.md`: product areas §7 and "Simulation
  interface";
- `docs/directives/02-motion-and-generative-analytics.md` §3 and §6;
- `docs/design/DESIGN_SYSTEM.md`;
- `server/src/xray/contracts/simulation.py` and the simulation module (`server/src/xray/modules/simulation/**`,
  merged into platform/v1).

The lead session is `competition-xrayai-d2`.

## You own

- **`web/src/features/simulation/**`**, with the route `/simulyator` through its `routes.tsx`. `ready` stays false
  until the screen is verified on a real calibrated run.
- **One placement in `web/src/workspace/WorkspaceHome.tsx`:** the "Bozor simulyatsiyasi" panel component from your
  folder.
- Session `simulation` (xray-simulation) owns the backend: send it backend changes by message. Contract changes go
  to the lead.
- Reuse `web/src/charts/**` and `web/src/features/shared/**` read-only. Ask session `web` for changes there.

## /simulyator

- **Left:** the scenario editor and factor controls (`ScenarioSpecV1`).
- **Centre:**
  - market response charts;
  - playback of computed states, from stored run outputs only. Playback never invents observations.
  - baseline against scenario.
- **Right:** an agent or district inspector with its assumptions and uncertainty.
- **Also:** the list of runs, seed, horizon, sensitivity, consumer impact, and detector evaluation through the
  evaluation service only.
- **Data honesty:**
  - Every number comes from the simulation API.
  - Every chart and panel carries the SIMULATION_OUTPUT label "Simulyatsiya natijasi — kuzatuv emas".
  - Simulated and observed values are never drawn in one series.
  - Calibration targets are shown with their observed source.

## The /ish panel

- "Bozor simulyatsiyasi" shows the latest calibrated sugar-market run (producers → UZEX → distributors → retailers
  → consumers): its price paths, consumer impact and calibration targets.
- It is labelled SIMULATION_OUTPUT and sits beside the observed monitoring summary, never mixed with it.
- With no calibrated run, the panel says how to start one (permission `simulation.run`). It never shows placeholder
  numbers.

## Checks

- **Tests:** use recorded API responses; production code contains no mocks. Run typecheck, lint, tests and build.
  The index chunk stays at or under 400 kB, so the route is lazy.
- **Real-stack browser check:**
  - against a real run, made with the simulation CLI or `POST /api/v1/simulation/runs`, on a throwaway database;
  - at 1440, 768 and 390 px and with reduced motion;
  - the way session web checked /uzex: your own API port and your own Vite port. Leave port 8740 alone.

## Done

The full checks pass (see `_common.md`, Commits). Then message the lead with the commits, what works, what does not,
and any API needs. Send API needs to xray-simulation as well.

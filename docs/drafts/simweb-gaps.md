# Draft for the supervisor's merge: simweb's GAPS rows and PROGRESS lines (final round, 2026-12-03)

Written from the code on `final/simweb` (cut from platform/v1 `877b019`) and the live demo. Not applied to
`docs/directives/GAPS.md` or `docs/PROGRESS.md` directly, so that edits from different sessions don't conflict.

## GAPS: the short status table

| Item | Status | What exists, or what is missing | Owners |
|---|---|---|---|
| 05.1 | done | `/simulyator` runs the real engine and opens on the calibrated showcase whose calibration is admissible on the current snapshot. It shows observed against simulated with the calibration verdict; a detector evaluation's runs are labelled «sintetik». | simweb |
| 06.5 | next stage | The one-month price scenario page and API work (checked live in round 1), but stay development-only in the final (PRODUCT.md, `PRICE_SCENARIO_READY = false`). Where the page is not routed, its path opens the lab without a run. | simweb |
| 08.S7 | done | The lab: run rail, scenario editor in a drawer with Mezon's first-use hint, Natija strip, playback canvas with the price chain, bench tabs and inspector. | simweb |
| 09.WF-E | done | Baseline, scenario, paired comparison, consumer impact, calibration with its verdict, sensitivity and detector evaluation. Evaluation B is on the server's test split, reachable from any run's «Detektor baholash» (the newest stored evaluation, found through the API); the table states the Aniqlik@5 ceiling computed from the evaluation, and where a scenario hides no coordination it says «o‘lchanmaydi», never 0 %. | simulation, simweb |
| 10.SIM | done | `SimulationNavContext` in the workspace rail: the shown run's id, status, period, calibration verdict and scenario, read from the terminal state's `run`. | simweb, web |
| 11.SIM | partial | Done: observed against simulated on PriceChart with the run's band and the verdict, the `run` and `origin` terminal keys, real engine runs only, and the virtual districts V-1…V-11 in the inspector. Next stage: a virtual-district schematic, the Simulation mode in the terminal layout's panels, and a shared time axis (two separate charts today). | simweb, simulation |

## GAPS: the detailed rows (the older table)

- **05.1:** status «done: `/simulyator` and the `/ish` panel on the live demo; opens on the calibrated showcase».
- **06.5:** status «next stage: page and API merged and checked live; development-only in the final (PRODUCT.md)».
- **08.S7:** status «done: the laboratory layout (b8551c4) with the Mezon guide (16aa11d)».
- **09.WF-E:** status «done: evaluation B stored on the server; the evaluation table shows not measurable where there are no
  targets (5a59b98)».
- **10.SIM:** status «done: mounted in the workspace rail (226d5c4)».
- **11.SIM:** status «partial: observed against simulated (69c375b, 0fcb882, 6efa770); next stage: schematic, terminal
  layout, shared time axis».

## PROGRESS: the simulator lines

- **Bozor simulyatori (`/simulyator`), final round.** It opens on the calibrated sugar showcase (paired scenario and
  baseline, 20 replicates, 365 days, 11 virtual districts) with the calibration verdict on every run.
  - The bench opens on observed against simulated (SIAT monthly, so‘m/t, against the run's baseline and scenario with
    the 2,5–97,5 % band).
  - The other tabs: market response, consumer impact, calibration, detector evaluation (synthetic, labelled) and
    sensitivity.
  - A judge reruns a scenario from the editor in about 14 s.
  - The workspace rail shows the shown run's context.
- **Next stages:** the one-month price scenario in production; a virtual-district schematic; the Simulation mode in
  the terminal layout; a shared time axis for observed and simulated.

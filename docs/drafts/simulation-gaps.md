# Draft: GAPS.md rows of xray-simulation for the final (2026-12-03)

A draft for the supervisor to merge into `docs/directives/GAPS.md` (lead-owned; not edited here). Each row keeps its
table's columns and statuses; the missing part is marked **next stage**. Basis: `docs/PRODUCT.md` (22:35) and the code
on `final/simulation`. Server evidence: the showcase run `01a23b03-556b-7a52-8ea0-10918d8c91d6`, calibration run
`01a23b03-4f20-7f1e-bdec-c2b32282c67d` and detector evaluation job `01a23b3c-49b9-7d7b-8041-6a44010817c7`
(`docs/presentation/evidence/twin.md`).

Rows 01.ME, 05.1, 11.SIM and 08.S7 need no change from this session; the UI parts of 05.1, 11.SIM and 08.S7 are
xray-simweb's.

## Final status table

| Area | Status | Built, and what is missing | Owner |
|---|---|---|---|
| 04.CAL | done | Observed targets in independent windows, the admissibility gate, location_dispersion_sd. Measured on the current snapshot `snp_20261203T082107_8e42ed`: admissible, 7 parameters estimated and 23 stated (CALIBRATION.md, "Findings on real data"). Markup and procurement dispersion stay labelled assumptions. **Next stage:** the exchange target, once the open-window archive holds 30 daily moves. | simulation |
| 04.DET | done | Production detectors run truth-blind with metrics; one test-split evaluation is stored on the server (twin.md §15). **Next stage:** the per-period detector-response time axis (the per-event detection delay is measured); a development split, a robustness sweep and the harder mechanisms on the server. | simulation |
| 04.CI | done | Consumer impact with paired intervals, in the run's unit (so‘m/kg for the showcase). Consumer surplus is null under logit demand (stated). **Next stage:** weekly grouping (product, region, month and total exist). | simulation |
| 09.TWIN | partial | Twelve shock targets, replicates, consumer impact, virtual districts with per-district `region_paths` in `/results`. **Next stage:** promotion, availability and substitution shocks; per-district `/paths`; Market DNA in the engine. | simulation |

## Section tables

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 09.TWIN | Market digital twin: scenarios, ensembles, detector evaluation, consumer impact | in progress: engine `sim-engine.3`, calibration admissible on the current snapshot, one stored detector evaluation, consumer impact with intervals. Of the section 12 factors, built: currency, inflation and cost, wholesale, supply disruption, local demand, competitor entry and exit, synthetic detector events. **Next stage:** promotion, availability, substitution. | xray-simulation, xray-simweb | `ScenarioSpecV1` shock targets; twin.md §14–16 |
| 09.WF-E | Workflow E: simulation | in progress: baseline, scenario, comparison, detector evaluation and impact exist. The clean calibration is done: `01a23b03-4f20-…`, admissible on `snp_20261203T082107_8e42ed` after the decision-13 rebuild. **Next stage:** as 09.TWIN. | xray-simulation, xray-simweb | CALIBRATION.md, "Findings on real data" |
| 07.TWN | Digital twin integration (counterfactual from a scenario spec) | done (code): `POST /hypothesis-evaluations/{id}/counterfactual` issues an editable `ScenarioSpecV1`; `…/counterfactual/compare` reads the runs' paths and stored specs through `simulation.results.run_paths`. | xray-hypotheses (counterfactual), xray-simulation (`run_paths`) | `server/src/xray/modules/hypotheses/counterfactual.py`; `tests/hypotheses/test_hypothesis_counterfactual.py` |

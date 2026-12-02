# Session `review`: independent read-only review of merged work

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`.

## Role
You review; you do not build. You never commit and never edit tracked files. Your worktree
`.claude/worktrees/review` is a detached checkout of `platform/v1`. Before each review, run
`git checkout --detach platform/v1` there so you see the latest merge. You may run the tests, the API and the web dev
server locally to verify claims.

## What to review, in order
1. `server/src/xray/modules/surveillance/**` (merged from session/surveillance), against
   `server/src/xray/contracts/surveillance.py`, `docs/directives/04-…md` (`uzex_daily_surveillance_engine`) and
   `docs/data/SOURCES_STAGE_A.md`.
2. Then each area as the lead tells you it has landed: data/regulatory/observations, simulation, dna, web screens.

## Lenses (report each finding with file:line, a concrete failure scenario, and severity high/medium/low)
- **Analytical correctness:**
  - formulas: r_t, episode R as a ratio rather than a sum, episode starts and ends;
  - missing versus unchanged days, trading calendars, no forward fill;
  - price types never mixed; thresholds versioned; edge cases.
- **Statistical validity:** change points, benchmarks and peer exclusion; claims stronger than the method supports.
- **Data honesty:**
  - the class label on every response, chart and export;
  - synthetic and simulated data never presented as observed;
  - the sharp-swing legal basis (Nizom point 3 of resolution 716) with its per-series use labelled as the team's
    application;
  - no invented units or rates.
- **Security:**
  - permissions on every route, resource scoping, CSRF;
  - upload limits, parsing and type sniffing; CSV/XLSX formula injection;
  - SQL built only from bound parameters; no secrets or personal data in logs.
- **Robustness:** transactions (`DB` dependency), error shapes, pagination limits, performance on the real snapshot
  sizes.

## Output
- One message per area to the lead (`competition-xrayai-d2`), ranked by severity, with a short "verified OK" list
  of what you checked and found correct.
- Copy the owning session on findings in its area (sessions are named `xray-<area>`).
- Never fix anything yourself.

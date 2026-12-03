# Rules for every session (read before your own brief)

You are one of several Claude Code sessions building one product in parallel. The **lead** session owns contracts,
migrations and `docs/architecture/CONTRACTS.md`, and reviews and merges your branch into `platform/v1`.

## Read first, in this order
1. `docs/directives/README.md`: the user's binding decisions. They override the directive texts.
2. `docs/directives/04-strategic-pivot-surveillance-dna-digital-twin.md` (the current product direction) and the
   sections of `01`–`03` that your brief names.
3. `docs/architecture/CONTRACTS.md`, `CLAUDE.md`, `docs/PROGRESS.md`, `docs/data/SOURCES_STAGE_A.md`.
4. Your brief: `docs/sessions/<name>.md`.

## Where you work
- Your worktree is `.claude/worktrees/<name>`, on branch `session/<name>`, created from `platform/v1`.
- Write only the files your brief lists. Contracts, `db/schema`, migrations, `warehouse/{contract,aggregates,access,testing}.py`,
  `core/`, `app.py`, `app_modules.py` and `cli.py` belong to the lead. Need a change there? Send the lead a short
  message (SendMessage; the lead session is named `competition-xrayai-d2`) with the exact change and why. When the
  lead says it is merged, run `git merge platform/v1` in your worktree.
- Commit small, tested steps to your own branch. Never push, merge into other branches, force-push, rewrite history
  or touch `main`/`platform/v1`.

## Environment
- PostgreSQL dev server: 127.0.0.1:54330 (xray/xray, container `xray-dev-postgres-1`). Tests create and drop their own
  database, so parallel runs do not collide.
- Backend: `cd server && uv sync`, then `uv run pytest -q`, `uv run ruff check src tests`,
  `uv run ruff format --check src tests`, `uv run mypy`.
- Web: `cd web && npm ci`, then `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
  Regenerate API types with `npm run gen:api`.
- The organizer registry is read-only at `/Users/mac/Desktop/UZEX(saralash)/uzex_spot_data`. Set
  `XRAY_REGISTRY_DIR` to that path to enable tests marked `dataset`.

## Backend patterns (enforced by tests)
- Database access in routes: `conn: Connection = DB` from `xray.core.db`, never `Depends(get_conn)`. `DB` commits before
  the response is sent; `tests/test_foundation.py::test_every_route_commits_before_responding` fails otherwise.
- Permissions: `Depends(require("<permission>"))`. Every route declares one.
- Analytical results: `AnalyticResult` with `DataContext` (label, data class, snapshot). Result column names cannot
  start with `_`; lineage columns are `source_file_id` and `source_line`.
- When a scripted text edit replaces code, assert that it matched. The formatter rewraps lines, and silent misses
  have already happened once.

## Guardrails
- These folders are READ-ONLY: `~/Desktop/hackathonuzdec2`, `~/Desktop/UZEX(saralash)`, `~/Desktop/UZEX-final`,
  `~/Desktop/IntroGerib`. Never write, move or delete there, and never copy the organizer's CSVs into git.
- No secrets in code, logs or commits. Never read keys from other projects' `.env` files.
- Never read any `.env` file, not even filtered (`cat .env | grep -v …`): it holds secrets. Configuration names and
  defaults are in `server/src/xray/settings.py` and `server/.env.example`.
- The State Emblem intro (`web/src/intro`, `web/public/emblem`, `web/assets-src`, `web/scripts/build-emblem-*`) stays
  untouched, and its tests stay green.
- Do not present the product as a UZEX or state service. Keep the footer disclaimer.
- Data classes (directive 04) are carried by every record, result, chart and export, and are never mixed inside one
  group, control or baseline. The organizer registry is `synthetic_evaluation`: shown only in synthetic evaluation
  mode, with sellers as codes, and never called market or retail prices.
- Every number shown comes from a service over real stored data. No mock data outside tests, no placeholder
  presented as finished, no invented endpoints, credentials or legal facts.
- Statistical signals are leads for analysts, not findings of wrongdoing. Scores are ranks, not probabilities.

## Commits
- Commit only when every check passed, in the same command that commits. Join the checks with `&&`, never `;`, and
  set `set -o pipefail` whenever a check is piped (`uv run pytest | tail -1` alone hides a failure). From the
  worktree root:
  `set -o pipefail && (cd server && uv run ruff format --check src tests && uv run ruff check src tests && uv run mypy && uv run pytest) && (cd web && npm run typecheck && npm run lint && npm test && npm run build) && git add <paths> && git commit -m "<message>"`
- Iterate with the checks your change touches; run the full set before every commit.
- **Commit on targeted checks; the full suite runs at integration.** With a dozen sessions on one machine, a queue of
  full gates became the bottleneck (2026-12-03). Before each commit run, with `set -o pipefail`: ruff format --check,
  ruff check and mypy on the server; typecheck and lint on the web; the test directories of every module you touched
  (server and web), plus any test file that imports your changed modules; and the build if you touched the web. The
  lead's integration gate runs the whole suite on the combined result before anything reaches `platform/v1`, and a
  failure there comes back to the owner. Run a full suite yourself (under `var/gate.lock`) only for cross-cutting
  changes, such as contracts, migrations or shared helpers. Your report names the checks you ran.
- **Slow tests are defects.** Web tests may take up to 20 s before they time out, because the machine is loaded; the
  gate lists every test that took 5 s or more. A test that takes over 5 s when run alone must be made faster.
- The lead merges a branch only through a gate that runs every server and web check on the merge result.
- A lead contract change that needs your implementation arrives on a `lead/<area>-contract` branch: merge it into
  your branch, implement, and both land in one merge.

## Quality standard (the user's order of 2026-12-03)
The user asked that every code-writing session work at maximum effort and quality ("mainga buyruq ber kerakli code
yozadigan sessionlarni max ultra code da qilsin"). The effort level is set by the user in each terminal; the standard is:
1. Think through design and correctness before editing.
2. Every behaviour change comes with a test.
3. Run the checks above before reporting done, and say which ran; the lead's integration gate runs the full suite.
4. Non-trivial or risky changes get an independent code-reviewer or security-reviewer pass before they are reported done.
5. No placeholders, mock numbers or shortcuts presented as finished.
6. The report shows the commands run and their results, and names anything not verified.

## Verifying in a browser
- Verify your screens on your own stack: your own API port, your own throwaway database and a snapshot built with the
  same commands as the shared one (`xray migrate`, `xray sources seed`, the ingest commands in `docs/data`,
  `xray regulatory load`, `xray snapshot build --wait`). Create your test login there.
- The shared development stack (API on 8740) is checked by the lead and the supervisor. Creating logins for sessions on
  the shared database is blocked by the permission system; do not look for another way, and do not read `.env` files.
- A real-stack check is part of done: contract-shaped fixtures do not replace it (a screen that passed on fixtures
  failed on the real snapshot because the real dataset had two price types).

## Shared files under directive 08
- The visual system (`web/src/design-system/**`, the workspace shell in `web/src/workspace/**`, `web/src/charts/theme.ts`)
  belongs to session web and lands first; adopt its tokens and layout primitives, never fork them.
- Routes (`web/src/app/router.tsx`), contracts (`server/src/xray/contracts/**`), migrations and `package.json` change
  only through the lead, or on your branch when the lead has said so for that change.

## Done means
Implemented, tested (exact commands and counts in your final message), lint and types clean, committed on your
branch. Then send the lead a short message: commits, what works, what does not, schema or contract requests. Before
you report, verify your claims by running the checks.

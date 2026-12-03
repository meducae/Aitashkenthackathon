# Narxlar skriningi

**«Narxlar skriningi»** is a workspace for a competition analyst. It watches price movements in Uzbekistan's goods
markets (exchange and retail), explains them with economic factors, and shows the cases that stay unexplained and merit
an investigation, in priority order.

Built by team FUSION for the FairTech · Competition & Consumer Protection AI Challenge 2026 (task AI-11). The interface
is in Uzbek (Latin script). It is an independent analytical tool: **not a state or UZEX service**. The State Emblem is
shown only as national context (`web/assets-src/emblem/SOURCE.md`), and the footer disclaimer stays.

Product definition: `docs/PRODUCT.md`. Progress: `docs/PROGRESS.md`. Shared contracts: `docs/architecture/CONTRACTS.md`.

## The chain

Observe → Explain → Investigate → Simulate → Evaluate, worked through on one example (sugar, uzex.uz exchange data).

| Step | Screens |
|---|---|
| Observe | Monitoring markazi `/monitoring`, UZEX kuzatuvi `/uzex`, Narx terminali `/grafik` |
| Explain | Korxonalar va Market DNA `/korxonalar`, Narx izohi `/narx-izohi` |
| Investigate | Tekshiruvlar `/tekshiruvlar` (with the 14 hypotheses), AI tahlilchi `/ai-analyst` |
| Simulate | Bozor simulyatori `/simulyator` (the digital twin) |
| Evaluate | Detector evaluation on the synthetic test split, inside `/simulyator` |

Supporting screens on real open data: Muhim tovarlar `/tovarlar`, Mahalliy bozorlar `/hududlar`, Ma’lumot va
metodologiya `/manbalar`, Boshqaruv `/boshqaruv`.

## Data: classes are never mixed

Every number comes from an analytics service over the current snapshot and carries its data class label:

- **Observed open sources**, «Kuzatilgan · ochiq manba» (official aggregates: «Agregat kuzatuv»): uzex.uz (the open
  4-week window), narx.stat.uz, SIAT and the CBU exchange rate. Reference snapshots and their provenance:
  `data/reference/SOURCES.md`.
- **Organizer sample**, «Sintetik baholash — tashkilotchi namunasi»: the organizer's fictional sample of exchange deals,
  never called retail prices. It is read in place from `XRAY_REGISTRY_DIR` and never copied into git.
- **Synthetic demo data and simulation**, «Sintetik baholash» and «Simulyatsiya»: only where real data is missing, for
  simulation and evaluation, never presented as real.

A signal is a place in the investigation queue, not a probability, and never a finding of wrongdoing.

## Quick start (development)

Requirements: Docker, [uv](https://docs.astral.sh/uv/) (Python 3.12), Node.js with npm.

```sh
# 1. PostgreSQL on 127.0.0.1:54330 (development credentials only)
docker compose -f infra/docker-compose.dev.yml up -d

# 2. Server: environment, schema, reference data, first snapshot
cd server
cp .env.example .env                 # then edit .env (see below)
uv sync
uv run xray migrate
uv run xray sources seed             # registers the reference files in data/reference
uv run xray worker --once            # ingests them (the worker drains the job queue and exits)
uv run xray snapshot build --wait    # builds and promotes the analytical snapshot
uv run xray judges reset             # the one-tap judge personas (shown when XRAY_JUDGE_SIGNIN=true)

# 3. Run: API on http://127.0.0.1:8740 and the worker, each in its own terminal
uv run xray serve
uv run xray worker

# 4. Web on http://localhost:5173 (proxies /api to 8740)
cd ../web
npm ci
npm run dev                          # /?intro=off shows the emblem intro's still composition
```

Settings in `server/.env` (all optional for a first run except the database URL, which defaults to the compose service):

| Variable | Purpose |
|---|---|
| `XRAY_DATABASE_URL` | PostgreSQL URL; the default matches `infra/docker-compose.dev.yml` |
| `XRAY_COOKIE_SECURE=false` | Needed on plain http in development |
| `XRAY_JUDGE_SIGNIN=true` | Shows the judge personas on `/kirish` (off by default) |
| `XRAY_REGISTRY_DIR` | Folder with the organizer's sample registry, read in place |
| `XRAY_ALLOW_NETWORK_SOURCES=true` | Lets adapters fetch public sources; then `uv run xray sources daily --wait` collects them (`docs/data/DAILY_COLLECTION.md`) |
| `ANTHROPIC_API_KEY` | The AI analyst (server side only); the analytics engines work without it |

## Checks

```sh
cd server && uv run ruff check src tests && uv run mypy && uv run pytest -q   # pytest creates a throwaway database per run
cd web && npm run typecheck && npm run lint && npm test && npm run build
npm run gen:api        # regenerate the web's API types from the server's Pydantic models
```

## Deployment

Docker Compose behind Caddy on a VPS: `infra/docker-compose.yml`, `infra/Caddyfile`, `infra/prod.env.example` and
`docs/operations/DEPLOYMENT.md`.

## Layout

| Path | What |
|---|---|
| `server/` | Python 3.12 FastAPI modular monolith (`src/xray`): PostgreSQL for operational data, DuckDB snapshots for analytics |
| `web/` | Vite + React + TypeScript: the emblem intro (`src/intro`), sign-in and the analytical workspace (`src/workspace`, `src/features`) |
| `data/reference/` | Public reference snapshots with provenance |
| `infra/` | Docker Compose files, Caddy, backup |
| `docs/` | Product definition, architecture, data, methodology, operations, design system |

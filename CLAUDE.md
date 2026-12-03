# COMPETITION-XRAYAI

Team project for the **AI Digital for Markets** hackathon. Product working title: *Narxlar skriningi* (AI-11 task:
price screening and competition analysis). Site copy is Uzbek Latin.

## Layout

| Path | What |
|---|---|
| `docs/directives/` | The user's directives (verbatim) and `README.md` with the decisions that override them. Read first. |
| `docs/architecture/CONTRACTS.md` | Shared contracts and module ownership. Contracts are lead-owned. |
| `docs/PROGRESS.md` | What is done, verified and pending. |
| `server/` | Python 3.12 FastAPI modular monolith (`src/xray`): PostgreSQL for operational data, DuckDB snapshots for analytics. |
| `web/` | Vite 8 + React 19 + TypeScript 7. Public site with the State Emblem intro (`src/intro`, unchanged) and the analytical workspace (`src/workspace`, `src/features/<area>`). |
| `web/src/content.ts` | Public site copy and `PRODUCT_NAME`. |
| `web/src/design-system/` | Tokens (`--tz-*`, motion, compact density), fonts, icons and components learned from `~/Desktop/UZEX-final`. Browse at `/dizayn`. |
| `data/reference/` | Real public reference snapshots with provenance (`SOURCES.md`). The organizer registry is read in place via `XRAY_REGISTRY_DIR`, never committed. |
| `infra/` | Docker Compose files. |

## Commands

```sh
docker compose -f infra/docker-compose.dev.yml up -d   # PostgreSQL on 127.0.0.1:54330
cd server && uv sync && uv run xray migrate            # backend environment and schema
uv run pytest -q                                       # backend tests (creates a throwaway database per run)
uv run ruff check src tests && uv run mypy             # lint and types
uv run xray serve                                      # API on http://127.0.0.1:8740
uv run xray worker                                     # background jobs
cd web && npm run dev                                  # http://localhost:5173 (?intro=replay to see the intro again)
npm run typecheck && npm run lint && npm test && npm run build
npm run gen:api                                        # regenerate web types from the server's Pydantic models
```

## Rules

- New UI uses the `--tz-*` tokens and `<Icon>`; no raw colours or icon packages. Rules: `docs/design/DESIGN_SYSTEM.md`.
- The intro keeps its own dark theme in `index.css`; change it through `timeline.ts` and keep its tests green.
- The State Emblem may be displayed only as national context; confirm permission before public deployment
  (`web/assets-src/emblem/SOURCE.md`). The footer disclaimer stays.
- Do not present the product as a UZEX or state service.
- The organizer registry is fictional sample data of exchange (wholesale) deals: label it on every surface and never
  call its prices retail prices. Never mix provenance classes in one analysis (`docs/architecture/CONTRACTS.md`).
- Every number shown comes from an analytics service over the current snapshot; no hard-coded values. Where real data
  is missing, a labelled synthetic demo dataset is used (README decision 53), never presented as real; no other mock
  data outside tests.

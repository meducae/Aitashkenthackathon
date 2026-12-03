# Market-watch fixtures (GET /observations/market-watch)

Real responses of the market read model (contract: `server/src/xray/contracts/observations.py`, "market watch"),
for building the ticker, the overview table and the heatmap before they call the endpoint. The numbers are observed
data of the snapshot each file names (`snapshot_id`); none is written by hand. Screens use the endpoint itself; the
fixtures are for tests and development.

| File | Request | Rows |
|---|---|---|
| `market-watch.retail.json` | `{"registry": "essential_goods", "market": "retail"}` | 19 retail rows (narx.stat.uz weekly by region, SIAT monthly Tashkent), 1 product unavailable |
| `market-watch.urea.json` | `{"product_id": "urea"}` | 12 uzex.uz monitoring rows: 4 per-tonne min-max bands (three of them one seller's contracts 40445, 40446 and 40961, each its own series), 8 lot prices without a stated unit, one row per contract |

- Snapshot `snp_d11_check3`: a check build of 2026-12-03 (Tashkent) from the shared development database's inputs,
  code of directive 11 row 3 (the review queue with the §20 audit and surveillance's guard feeding it, one series per
  contract). It was not promoted; the organizer's synthetic registry is not in it. Its dataset notes show the
  removed 2024 file only as "2024 yilgi uzex.uz fayli" (decision 13).
- Regenerate from any built snapshot file:
  `cd server && uv run python -m xray.modules.observations.market_watch_fixture SNAPSHOT.duckdb OUT.json '<request>'`.
- What the shapes show: a range pair is a band (`value_min`, `value_max`), never one price; a lot price has
  `unit` and `price_unit_label` null; a change that cannot be compared has `comparable: false` and a `reason`; rows of
  different groups (observed, synthetic, demo) are never ranked or coloured on one scale (`groups[].scale`); a
  comparable change states `missing_periods`, the periods of its frequency with no recorded value between its two ends.
- `providers` lists the registered cell providers (surveillance counts, intl benchmark); `unavailable` until their
  modules land, and the view never breaks on them.
- The terminal's default dataset is `default_dataset_id` (curated per market: uzex.uz monitoring for the exchange,
  narx.stat.uz for retail), and its rows carry `primary: true`. An uploaded file never becomes a default; its rows
  appear only when it is selected by `dataset_id`.

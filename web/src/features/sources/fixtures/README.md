# Market-watch fixtures (GET /observations/market-watch)

Real responses of the market read model (contract: `server/src/xray/contracts/observations.py`, "market watch"),
for building the ticker, the overview table and the heatmap before they call the endpoint. The numbers are observed
data of the snapshot each file names (`snapshot_id`); none is written by hand. Screens use the endpoint itself; the
fixtures are for tests and development.

| File | Request | Rows |
|---|---|---|
| `market-watch.retail.json` | `{"registry": "essential_goods", "market": "retail"}` | 19 retail rows (narx.stat.uz weekly by region, SIAT monthly Tashkent), 1 product unavailable |
| `market-watch.urea.json` | `{"product_id": "urea"}` | 10 uzex.uz monitoring rows: 2 per-tonne min-max bands, 8 lot prices without a stated unit |

- Snapshot `snp_p0_check3`: a check build of 2026-12-03 07:04 (Tashkent) from the shared development database's inputs,
  code `e6032e3` (monitoring prices are lot prices). It was not promoted; the organizer's synthetic registry is not in
  it.
- Regenerate from any built snapshot file:
  `cd server && uv run python -m xray.modules.observations.market_watch_fixture SNAPSHOT.duckdb OUT.json '<request>'`.
- What the shapes show: a range pair is a band (`value_min`, `value_max`), never one price; a lot price has
  `unit` and `price_unit_label` null; a change that cannot be compared has `comparable: false` and a `reason`; rows of
  different groups (observed, synthetic, demo) are never ranked or coloured on one scale (`groups[].scale`).
- The terminal's default dataset is `default_dataset_id` (curated per market: uzex.uz monitoring for the exchange,
  narx.stat.uz for retail), and its rows carry `primary: true`. An uploaded file never becomes a default; its rows
  appear only when it is selected by `dataset_id`.

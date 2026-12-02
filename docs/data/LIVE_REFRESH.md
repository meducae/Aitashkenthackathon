# Live refresh of public sources

Network fetching is off unless `XRAY_ALLOW_NETWORK_SOURCES=true`. When it is off, every public source reads the stored
reference files, `/manbalar` and `xray sources list` show it as `manual_upload` with a note, and series that end well
before the snapshot date say so in their limitations.

```sh
cd server
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources refresh cbu_rates --wait   # fetch in this process, print the run
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources refresh uzex_monitoring    # queue source.refresh for the worker
uv run xray snapshot build --wait                                              # new data reaches screens via a snapshot
```

API: `POST /api/v1/sources/{source_id}/refresh` (permission `sources.manage`, audited) returns the queued
`source.refresh` job, or the one already queued or running for that source. 409 `network_disabled` when the flag is
off; 422 `not_refreshable` for the sources below that have no fetcher.

## What each refresh does

| Source | Requests | Checkpoint (`src.checkpoints.cursor`) | Config (`src.sources.config`) |
|---|---|---|---|
| `cbu_rates` | one JSON per day, from the day after the checkpoint (or `backfill_from`) to today | `last_date` | `backfill_from`, `max_days_per_run` |
| `uzex_monitoring` | one page per configured contract, from its checkpoint minus 7 days (or `window_start`) to tomorrow (the end is exclusive) | `contracts: {id: last date}` | `contract_ids` (numeric, chosen by analysts), `window_start` |
| `uzex_contracts` | listing pages of 1,000 until a short page or `max_pages` | `last_listing`, `pages` | `page_length`, `max_pages` |
| `uzex_weekly_quotes` | the import periods offered on the page and not fetched before (at most 8 per run), 100 rows per page | `imports_done` | — |
| `siat_3780` | the dataset CSV | `last_fetch` | `csv_url` |

Not refreshable: `narxtahlil_districts` (robots.txt disallows `/api/`), `uzex_registry_sample` (read in place),
`price_observation_csv` (uploads only), `cbu_base_rate` (refreshed with the regulatory documents,
`POST /api/v1/regulatory/documents/{slug}/refresh`).

## Guarantees

- One request per second per host, a generic User-Agent, robots.txt with RFC 9309 semantics on every request and
  redirect hop, bounded retries and size. `/Trade/Offer*` on uzex.uz is never requested.
- Each document is stored content-addressed (origin `fetch`, `origin_ref` = the final URL) and ingested in its own
  transaction. The same bytes again are a duplicate and change nothing.
- The checkpoint advances only past stored documents. CBU stops at the first failed day, so the stored days stay
  contiguous and the next run resumes there (`stats.stopped_at`).
- The run records availability: requests, successes, failures, robots refusals and the last error. A run with no
  successful request is `failed`; one with failures, refusals, rejected files or header drift is `partially_succeeded`.
- Every surface that shows uzex.uz data links www.uzex.uz.

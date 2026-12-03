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
`source.refresh` job, or the one already queued or running for that source. A refresh that starts while another run of the
same source holds its lock (for example the daily collector, `DAILY_COLLECTION.md`) records no run and fails with
`refresh_running`; the worker retries the job twice (15 s, 30 s), then it stays failed: run it again afterwards. 409 `network_disabled` when the flag is
off; 422 `not_refreshable` for the sources below that have no fetcher.

## What each refresh does

| Source | Requests | Checkpoint (`src.checkpoints.cursor`) | Config (`src.sources.config`) |
|---|---|---|---|
| `cbu_rates` | one JSON per day, from the day after the checkpoint (or `backfill_from`) to today | `last_date` | `backfill_from`, `max_days_per_run` |
| `uzex_monitoring` | one page per contract, from its checkpoint minus 7 days but never before today − 28 days (the open window, below), to tomorrow (the end is exclusive). Configured ids every run, then ids discovered in the deal register (`DAILY_COLLECTION.md`) not fetched within `refetch_days` | `contracts: {id: last date}`, `fetched: {id: day}` | `contract_ids` (numeric, chosen by analysts), `discover_registry`, `discover_traded_within_days`, `refetch_days`, `max_discovered_per_run`. A `window_start` left in an older database's config is ignored |
| `uzex_contracts` | listing pages of 1,000 until a short page or `listing_max_pages` (80; formerly `max_pages`), then deal register (`/Trade/List`) pages of 1,000 until a short page or `max_register_pages` | `last_listing`, `pages`, `last_register`, `register_pages`, `register: {id: grade, unit, newest deal}` (90 days) | `page_length`, `listing_max_pages`, `max_register_pages`; the daily collector's cadence `listing_every_days`, `register_every_days` |
| `uzex_weekly_quotes` | the import periods offered on the page and not fetched before (at most 8 per run), 100 rows per page | `imports_done` | — |
| `siat_3780` | the dataset CSV | `last_fetch` | `csv_url` |

Not refreshable: `narxtahlil_districts` (robots.txt disallows `/api/`), `uzex_registry_sample` (read in place),
`price_observation_csv` (uploads only), `cbu_base_rate` (refreshed with the regulatory documents,
`POST /api/v1/regulatory/documents/{slug}/refresh`), `soliq_fiscal` (no authorised access to Soliq / FAIR PRICE data,
so there is no fetcher; see "Fiscal receipts" below). A test keeps every catalog source in exactly one of the two lists.

## The open window of uzex.uz monitoring (02.12.2026)

The /Home/Monitoring page, fetched on 02.12.2026, says: "Tovarlarning narx diapazoni bo‘yicha so‘nggi 4 haftalik
ma’lumotlar barcha foydalanuvchilar uchun ochiq. 4 haftadan avvalgi ma’lumotlar pulli obuna asosida taqdim etiladi."
Only the last four weeks are open; older price ranges are a paid subscription. The site did return older rows to an
anonymous request, but that is not an entitlement, so:

- the fetcher never asks for dates before today − 28 days (`ingest.MONITORING_OPEN_DAYS`), whatever a checkpoint or an
  old `window_start` says;
- a page retrieved on day D (Tashkent) contributes only listing dates ≥ D − 28 to observations, reference series and
  re-parse proofs. Older rows stay in the stored page, untouched with its sha256, and are counted per run
  (`outside_open_window`, with the reason) and in the `uzex_monitoring` dataset note of every snapshot;
- history grows forward from open data only, one refresh at a time.

The 2024 sugar file that was committed earlier, and its v1 derivative, were older than the open window. They left the
repository on 2026-12-03 (README decision 13; the record is in `data/reference/SOURCES.md`). Their sha256 values stay
quarantined (`ingest.QUARANTINED`). A copy already stored, or delivered again, is kept and verifiable, counted with the
reason in run stats and the dataset note, and never reaches a snapshot.

## Configured coverage (2026-12-02)

What the catalog configures today, and what the screens show without network access. "Stored" is the committed
reference file (`data/reference/`); a live refresh adds to it only for the configured scope.

| Source | Configured scope | Stored without network |
|---|---|---|
| `cbu_rates` | USD/UZS, every day from `backfill_from` 2024-01-01, at most 400 days per run | 3 days, 08.07–10.07.2024 (`usd-iyul-2024.csv`) |
| `uzex_monitoring` | `contract_ids` 17065 (Angren Shakar) and 2374 (Xorazm Shakar), TS-2 sugar in 50 kg bags, the open 28 days only. Plus contracts the exchange published in its deal register for in-force Registry A goods (717 on 2026-12-03), each at most once a week, 150 per run. Ids are never invented; a non-numeric id is skipped | nothing: history starts from the first refresh (the 2024 file left the repository on 2026-12-03, decision 13) |
| `uzex_contracts` | active-contract listing, 1,000 rows per page, at most 80 pages per run (more than 30 pages on 2026-12-03), and the deal register (8 pages, 7,426 deals over 5 trading days, 1,220 contracts on 2026-12-03). The listing gives units, lots and names with sellers (a monitoring price is a lot price, `DAILY_COLLECTION.md`); the register gives units and which contracts trade | nothing: the source shows "Ma’lumot yo‘q" until refreshed |
| `uzex_weekly_quotes` | the import periods the page offers (only the last 4 weeks are public), at most 8 per run, 100 rows per page (the largest length the page offers) | nothing: history starts from the first refresh |
| `siat_3780` | the dataset CSV at `csv_url`; unit from the dataset page ("1 kg so‘mda") | 41 product rows, monthly, 01.2013–10.2026 (`siat-3780-2026-11-16.csv`) |
| `narxstat_weekly` | no fetch: narx.stat.uz builds its file from `/api/`, which robots.txt closes to bots. A person downloads each week's file and runs `xray sources ingest <file> --source narxstat_weekly` (`docs/data/NARXSTAT.md`) | nothing committed; 9 weeks (30.09–25.11.2026, 62,094 rows) when the user's downloads are ingested |
| `narxtahlil_districts` | no fetch (narxtahlil.uz `/api/` is closed to bots) | `tuman-kuzatuv.csv` is quarantined: no rows in a snapshot |

Live checks on 2026-12-02: CBU 2026-11-27 returned 12002.10 UZS per USD; contract 17065 for 25–29.11.2024 matched the
stored file (one day with prices, 26.11) and has no monitoring rows for November 2026, which is consistent with sugar
having moved to the spot system. Contract 2374 was not checked live.

Config keys an analyst set on `src.sources.config` survive a re-seed. Two catalog keys that no fetcher read were
removed: `from_listing` (monitoring) and `page_length` (weekly quotes). A database seeded earlier may still carry them;
they are ignored.

## spot.uzex.uz (not covered)

Fuels, oils, polymers, cotton products and sugar trade on `spot.uzex.uz`, so the observed seller-level series above
stop where those goods moved. There is no adapter and no configured id for it. Its robots.txt answered
`502 Bad Gateway` on all three checks on 2026-12-02 (the home page too on the first two; the last check, at 15:33
Tashkent time, used the project client with its generic User-Agent and one retry and stopped at robots.txt). No catalog
source claims spot coverage.

Before an adapter is written, once the site answers:

1. Read robots.txt and the site's terms of data use; keep the attribution rule (link the source on every surface).
2. Find the public price pages and record whether a figure is a deal price, an offer bound or a quote, and its unit.
   A figure whose meaning or unit the page does not state is stored as such, never assumed.
3. Never request offered-lot pages (the equivalent of `/Trade/Offer*`), whatever robots.txt allows.
4. Take contract or product ids only from a public listing or from analysts, as for `uzex_monitoring`.
5. Record the findings in `SOURCES_STAGE_A.md` with saved page copies, then add the source to the catalog and to the
   table above.

## Fiscal receipts

`soliq_fiscal` is listed with state `awaiting_authorization`: there is no authorised Soliq / FAIR PRICE data, so it has
no fetcher, no files and no observations, and `/manbalar` shows the missing prerequisite (GAPS 01.F7, 01.D6). A refresh
request answers 422 `not_refreshable`. Authorised exports, once they exist, come in through the fiscal import contract
(`server/src/xray/contracts/fiscal.py`), not through this fetcher.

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

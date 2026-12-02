# Daily collection of uzex.uz and CBU data (prepared, not scheduled)

uzex.uz keeps two kinds of page open for a short time only:
- the deal register (`/Trade/List`) for about one week;
- the price monitoring pages (`/home/monitoring`) for 28 days.

Older monitoring data is a paid subscription. Every day nobody collects these pages is a day of history lost
(Workflow B).

The daily collector exists, but the application never schedules it. A recurring run starts only after the user
confirms it (see [Schedule](#schedule-not-installed) below).

```sh
cd server
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily          # queue job source.daily (one queued or running)
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily --wait   # collect in this process, print the result
uv run xray snapshot build --wait                                  # new data reaches screens via a snapshot
```

`xray sources daily` queues a collector unless one is already queued or running. If a collector failed or was
cancelled, it can be queued again the same day. A job collects for the Tashkent day on which it runs.

## What it runs

The collector runs `fetch.DAILY_SOURCES` in order, through one polite client, so the one-request-per-second limit
per host holds across all sources. Each source gets its own ingestion run, as `xray sources refresh` would create.

| Order | Source | Requests | When |
|---|---|---|---|
| 1 | `cbu_rates` | one JSON per day after the checkpoint | every day |
| 2 | `uzex_contracts`, listing | `/Trade/ContractsSumNew?page=N&status=1&length=1000` until a short page (at most 30) | when the last complete listing is at least `listing_every_days` (7) old |
| 2 | `uzex_contracts`, deal register | `/Trade/List?page=N&status=1&length=1000` until a short page (at most 15) | when the last complete register is at least `register_every_days` (3) old |
| 3 | `uzex_monitoring` | one page per contract, the open window only (`LIVE_REFRESH.md`) | every day |
| 4 | `uzex_weekly_quotes` | the `/WeeklyQuotes` index, then the pages of imports not fetched before | every day |

A pass is complete when pages 1..N were all stored and page N was short (checkpoint `listing_complete`,
`register_complete`). A pass with a missing page is repeated the next day.

Monitoring covers two groups of contracts:
- **Configured ids** (`contract_ids`): fetched every run.
- **Discovered ids:** published by the exchange in its deal register.
  - Each traded within the last 28 days (`discover_traded_within_days`).
  - Each grade maps to a product with a non-rejected mapping on an in-force entry of the current Registry A edition
    (`discover_registry` = `exchange_listed`). Expired position 13, rolled steel, is excluded.
  - Each is requested at most once per `refetch_days` (7). A failed request counts too, so an id without a monitoring
    page waits like the others instead of taking the cap every day. Ids never requested come first, then the oldest
    request, at most `max_discovered_per_run` (150) per run (checkpoint `attempted`; `fetched` is the last stored
    page).
  - Capacity:
    - Up to 150 × 7 = 1,050 contracts: each gets one page a week, and that page covers its whole 28-day window.
    - More contracts: the rotation slows to one page every ⌈N / 150⌉ days per contract. No price day is lost while
      that gap stays within 21 days (N ≤ 3,150): each page covers the open 28 days, back past the previous fetch
      with a week to spare.
    - 717 contracts qualified on 2026-12-03.

No contract id is invented: every id comes from the configuration or from a page the exchange published.

A source that fails is recorded: its ingestion run says `failed`, and the collector's result gives its status. The
next source still runs. Cancelling the job stops the collector. One refresh per source runs at a time, held by a
PostgreSQL session advisory lock:
- A source whose lock is held is reported `not_run` (`refresh_running`), and no run row is written.
- A manual `source.refresh` job that starts during the collector fails with `refresh_running` after the worker's two
  retries (15 s, 30 s). Run it again after the collector.

## Source and robots evidence (checked 2026-12-03)

- **robots.txt:** `https://uzex.uz/robots.txt`, HTTP 200, 382 bytes, sha256
  `09fbb2bc46c6c49f86b769a75d74cced14a0c240500ee1556d7ce6dbb7937f9c`.
  - It opens with `User-agent: *` / `Allow: /`.
  - Disallowed: `/Trade/Offer`, `/Servis/Cabinet`, `/Servis/CabinetOld`, `/Servis/CabinetAll`, `/Search/Index`,
    `/page`, `/Login`, `/Tps/TpsDetails`, `/Edit`, `/Delete`, `/Create`, `/id`, `/Account`, `/Trade/OffersSum`.
  - None of the collector's paths (`/Trade/List`, `/Trade/ContractsSumNew`, `/home/monitoring`, `/WeeklyQuotes`)
    starts with a disallowed prefix.
  - `?page=` is a query, not the `/page` path.
  - The client checks robots.txt again on every request and redirect hop.
  - `/Trade/Offer*` is refused in code, whatever robots.txt says.
- **Data use:** the uzex.uz footer requires a link to www.uzex.uz wherever its data is used. Every surface shows it.
- **Deal register**, measured at about 01:30 on 2026-12-03:
  - 8 pages of 1,000 rows, page 8 has 426 rows: 7,426 deals from 26.11, 27.11, 30.11, 01.12 and 02.12.2026
    (5 trading days).
  - 1,220 distinct contracts.
  - Page size about 1.0 MB, about 7.5 MB per full pass.
  - Parser findings: 88 rows have no grade (recorded as `invalid_record`). 79 rows use units outside the adapter's
    list (`грамм` 46, `декалитр` 32, `погонный метр` 1), recorded as `unknown_unit` and not guessed.
  - Contracts by mapped product: wheat 372, diesel 152, ammonium nitrate 72, cement 56, rebar 35, urea 31, LPG 29;
    copper cathode, feed, bitumen, gasoline and barley 1 each. 468 contracts map to no catalogue product.
  - Without rebar (expired position 13), 717 contracts qualify for discovery.
  - The value column is never read: the page does not say whether it is a unit price or a deal total.
- **Contract listing:** page 1 of `ContractsSumNew` (length 1000) has 1,000 rows, 0.9 MB. The pager shows at least
  10 pages.
- **Monitoring:** one page (wheat contract 60732, the open window) is about 73 KB and took 1.4 s.
- **Shared contract ids:** register and monitoring use the same contract numbers.
  - Register contract 60732, "Пшеница 3 класс" (deal on 26.11.2026), opens
    `/home/monitoring?contractid=60732` as "Пшеница 3-класс Инвест агро файз чорва ф/х", with prices on 16.11, 19.11
    and 26.11.2026.
  - The monitoring name adds the seller.
  - One contract was checked, not all.

## Request budget

| Item | Requests | Data |
|---|---|---|
| `cbu_rates` | 1 a day | under 1 KB |
| deal register | 8–9 every third day | about 7.5 MB |
| contract listing | about 10–11 a week | about 9–10 MB |
| monitoring, configured | 2 a day | about 0.15 MB |
| monitoring, discovered | 150 a day in the first 5 days, then about 717 / 7 ≈ 103 a day (cap 150) | at most about 11 MB a day |
| weekly quotes | 1 index a day, about 25 pages once a week (2 imports × 12–13 pages of 100) | small |

- **Busiest day:** about 200 requests. At one request per second plus the response time (0.6–1.4 s each), that is
  4–7 minutes.
- **Typical day:** about 110 requests.
- **Storage:** about 11–12 MB of raw pages a day on average, roughly 0.35 GB a month:
  - the register, 7.5 MB every third day;
  - the listing, about 9.5 MB a week;
  - about 103 monitoring pages of 73 KB a day.

  Identical bytes are stored once, but a monitoring page gains rows every day, so its copies rarely match.
- **Snapshot build cost:** the build parses every stored `uzex_contracts` page for units, so build time grows slowly
  with the number of stored listing and register pages.

## Schedule (not installed)

Nothing here is installed. After the user confirms the recurring job, a launchd agent like the one below runs the
collector at 06:30 Tashkent time. The machine's clock is UTC+5. If the Mac sleeps through 06:30, launchd runs the job
when it wakes; if the Mac is powered off, that run is missed and the next day's run catches up. Monitoring keeps a
28-day window, and the register is due every third day. The worker is not needed with `--wait`.

```xml
<!-- ~/Library/LaunchAgents/uz.xray.sources-daily.plist (template; load with launchctl only after confirmation) -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>uz.xray.sources-daily</string>
  <key>ProgramArguments</key><array>
    <string>/bin/zsh</string><string>-lc</string>
    <string>cd "$HOME/Desktop/COMPETITION-XRAYAI/server" &amp;&amp; XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily --wait</string>
  </array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>/tmp/xray-sources-daily.log</string>
  <key>StandardErrorPath</key><string>/tmp/xray-sources-daily.log</string>
</dict></plist>
```

Snapshots are not built or promoted by the collector; the lead's build makes the new data visible.

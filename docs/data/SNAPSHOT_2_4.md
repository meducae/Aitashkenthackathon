# Snapshot contract 2.4.0: evidence, publication dates and exchange coverage

2.4.0 adds four tables and changes no existing one, so every positional insert into an older table keeps working.
The DDL and its comments live in `server/src/xray/warehouse/contract.py`. This page records what the data session
fills them with, and why.

## `obs.observation_evidence`

This table holds what a source states about one observation besides its price. Readers join it with
`LEFT JOIN obs.observation_evidence USING (dataset_id, observation_id)`. A missing row means "not stated", never
"nothing happened".

| Source | Fields written |
|---|---|
| Price CSV v1.1 uploads | `event_type`, `event_note`, `event_source` from `omil_turi`, `omil_izohi`, `omil_manbasi`. Written only when the note and its source are both given (`PRICE_OBSERVATION_CSV.md`) |
| narx.stat.uz weekly | `soato` (the file's `saoto`), `source_column` = `narx_som`, `source_url` |
| narxtahlil.uz districts | `source_column` = the source's column header (e.g. `Ун (1-нав)`) |
| SIAT 3780 | `source_column` = the month column (e.g. `2026-M10`), `source_url` |
| uzex.uz monitoring, weekly quotes | `source_url` (the page the row was read from) |

`source_sheet` stays empty until a source names a workbook sheet.

## `meta.dataset_publication` and `warehouse/asof.py`

This table says how long after an observation's date (the period's first day) a source makes the observation
public. `warehouse/asof.py` is the one reading of it, in Python (`available_from`) and in SQL
(`available_from_sql`, `retrospective_sql`, `publication_join`). Directive 07 forbids future data, and these
functions decide what counts as future.

- **`stated` or `observed`:** `available_from` = `obs_date` + `publication_lag_days`.
- **`lower_bound`, `unknown`, or no row:** `available_from` = the later of `obs_date` + the bound and the end of
  the observation's own period. A period ends at the next day, the next Monday, or the 1st of the next month or
  quarter. `retrospective_basis` is then true.
- **Retrieval:** a reconstruction dated before a file's retrieval (`meta.source_file_receipts.received_at`) is
  retrospective as well.

| Dataset | Lag (days) | Kind | Basis |
|---|---|---|---|
| `siat_3780` | 46 | observed | One release was seen: it was updated on 16.11.2026, and its last month was 10.2026 |
| `narxstat_weekly` | 2 | lower_bound | The site's calendar lists observation dates only. On 02.12.2026 at 17:30, 25.11 was still the newest. The file's date (a Wednesday) is the Monday + 2 |
| `uzex_monitoring` | 0 | lower_bound | When the day's monitoring appears was not checked, so the end of the day is awaited |
| `uzex_weekly_quotes`, `narxtahlil_districts` | — | unknown | The source states no release date, so the end of the week is awaited |
| `cbu_rates` | 0 | observed | On 02.12.2026 the rate for 03.12 was already published |
| `cbu_base_rate` | 0 | stated | Rows are keyed by the decision's effective date |
| uploads (`csv_*`) | — | unknown | The uploader does not say |
| synthetic datasets | — | unknown | Synthetic: no publication date |

## `meta.source_file_receipts`

This table holds `received_at` and `origin` (fetch, upload or manual) for each file in `meta.source_files`. It is
a separate table so that writers of `meta.source_files` keep their column list. The CBU base rate comes from
`reg.reference_rates`, not from a file row, so it has no receipt.

## `obs.exchange_coverage`

There is one row per catalogue product that could be checked. Each row is derived at build time from stored
documents only (`warehouse/build/exchange.py`).

- **`observed`:** exchange prices (uzex.uz monitoring or weekly quotes) are in the snapshot. `checked_on` is the
  newest receipt date of those price files.
- **`listed_no_prices`:** the newest complete ContractsSumNew listing has active contracts for the product, and no
  exchange price is stored.
- **`no_public_exchange_data`:** that listing has no contract that our name rules map to the product, and no
  price is stored. The row also gives `unmapped_listed`, the number of listed contracts the rules map to no
  product, because the reading depends on them.

A listing day is complete when its pages run 1..N without a gap and page N holds fewer contracts than the page
length the fetcher asked for. Without a complete day, nothing is read as absent: products without prices get no
row, and the registry API returns `exchange_check: null` for them. The registry API combines the rows of an
entry's mapped products into `EntryOut.exchange_check`, for `exchange_listed` entries only.

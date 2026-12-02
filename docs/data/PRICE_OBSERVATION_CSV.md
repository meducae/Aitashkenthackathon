# Price observation CSV v1 (and v1.1)

The upload format for price observations from a judge, an analyst or a partner. The header is fixed by the lead and
does not change within v1. The validator is `server/src/xray/modules/sources/adapters/price_csv.py`; the upload goes
through source `price_observation_csv` (`POST /api/v1/sources/price_observation_csv/files`, or
`xray sources ingest FILE --source price_observation_csv --data-class CLASS`).

Examples:

- `server/tests/sources/fixtures/uzex-synthetic-monitoring.v1.csv`: 58 **synthetic** rows (the daily minimum and
  maximum of two coded sellers, `S-01 (sintetik)` and `S-02 (sintetik)`). Tests upload it; it is not market data. The
  real 2024 uzex.uz example is quarantined (README decision 13);
- `data/reference/examples/price-observations-v1.csv`: five illustrative rows showing every column.

## File

- UTF-8 (a BOM is accepted), comma-separated, `"` quoting, one header row. XLSX is accepted and read from its first
  sheet with the same header.
- Header, exactly and in this order:

```
date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row
```

- **v1.1** may add exactly these three columns after them, all three together and in this order:
  `omil_turi,omil_izohi,omil_manbasi`. Any other header rejects the file. A v1 file stays valid as it is.

- The file declares **one data class** at upload (`observed_public`, `observed_authorized`, `aggregated_observations`,
  `synthetic_evaluation`, `simulation_output`). Every row inherits it; classes are never mixed in a file. Each file
  becomes its own dataset `csv_<first 8 hex of the file sha256>`, labelled with the file name.
- Upload limits: `XRAY_MAX_UPLOAD_MB` (default 200 MB); archives (XLSX) are checked for entry count, compression ratio
  and nested archives before they are read.

## Columns

| Column | Required | Rule |
|---|---|---|
| `date` | yes | `YYYY-MM-DD`, not after the day the file was received. Daily granularity. |
| `entity` | yes | The seller, store or branch as the source names it (≤ 200 characters). Shown as published for `observed_public` and `observed_authorized`; for other classes shown as a code `E-` + the first 6 hex of its sha256. |
| `owner` | no | The independent economic owner when verified (≤ 200 characters). Empty means independence is assumed, not verified, and detectors give the entity no group vote. |
| `product` | yes | A catalogue id (`norm.products`), e.g. `sugar`, `flour`, `cement`. |
| `spec` | no | Grade, pack or specification as published (≤ 200 characters). Rows of one product with different specs are different series. |
| `unit` | yes | The unit the price is quoted per: `t`, `kg`, `l`, `pcs`, `m`, `m2`, `m3`. Prices per `kg` are stored per tonne (× 1000) and quantities in tonnes. |
| `price_type` | yes | One of `initial_offered`, `listed`, `range_min`, `range_max`, `avg_transaction`, `executed`, `weighted_avg`, `average_market`, `district_average`, `retail_shelf`, `receipt_line`, `exchange_quote`, `simulated` (meanings in `server/src/xray/warehouse/contract.py`). `simulated` is allowed only in a `simulation_output` file, and such a file allows only `simulated`. |
| `price` | yes | UZS per `unit`, a positive number with a dot and at most 4 decimals (`12300000.00`). No spaces, no currency sign. |
| `quantity` | no | A non-negative number in `unit`, with a dot. |
| `region` | no | A region id (`toshkent_shahri`) or its name in Uzbek Latin, Cyrillic or Russian, or its ISO 3166-2 code. |
| `source_row` | no | The row's id in the sender's system; must be unique in the file. |
| `omil_turi` (v1.1) | no | The kind of a documented event behind the price, e.g. `aksiya` (≤ 200 characters). |
| `omil_izohi` (v1.1) | no | What the source says happened (≤ 500 characters). |
| `omil_manbasi` (v1.1) | no | Where it is stated: a document, notice or link (≤ 500 characters). |

An event is kept only when both `omil_izohi` and `omil_manbasi` are filled. A type alone, or a note without its
source, is dropped and counted (`events_without_source` in the run's stats), and the row's price is kept. A kept
event stays on the parsed record. Snapshot contract 2.4.0 carries it into the snapshot (`obs.observation_evidence`).
It is shown as the source's statement, never as a finding.

The market of a row follows from its price type: shelf, receipt and market-average types are `retail`; `range_min`,
`range_max`, `initial_offered` and `exchange_quote` exist only on an exchange (`exchange`); `listed`,
`avg_transaction`, `executed` and `weighted_avg` are recorded as `wholesale`, because v1 does not state the market.

## Validation and errors

- A wrong header rejects the whole file (error `header` on line 1).
- Every other problem rejects only its row. Line numbers count the header as line 1, so the first data row is line 2.
  Each rejected row is stored in `src.ingestion_errors` with the line, a code (`invalid_date`, `invalid_entity`,
  `invalid_product`, `invalid_unit`, `invalid_price_type`, `invalid_price`, `invalid_quantity`, `invalid_region`,
  `invalid_source_row`, `invalid_row`, `invalid_text`, `conflicting_price`, `row_width`), the message listing every
  problem of that row, and an excerpt. A row whose quoted cell spans several lines is reported at its first line.
- A control character (U+0000–U+001F, except a tab) in any text column (`entity`, `owner`, `product`, `spec`,
  `unit`, `price_type`, `region`, `source_row`, `omil_*`) rejects the row with `invalid_text`. That includes a line
  break inside a quoted cell.
- The key of a row is its date, entity, product, spec, unit and price type, plus its resolved region when the row
  gives one.
  - The spec is compared without spaces or punctuation ("2.5 %" = "2,5%"). A decimal separator between digits is
    kept, so "2,5" never equals "25". The verbatim spec stays the label.
  - The same seller's price in two regions is two observations, never a duplicate or a conflict. A row without a
    region keeps the six-part key.
  - **Exact duplicate:** the same key with the same price. The later row is rejected (`invalid_row`), and the first
    is kept.
  - **Conflicting prices ("Zid narx"):** the same key with different prices. Every row of that key is rejected, the
    first included, with `conflicting_price` and a message naming the other lines ("Zid narx: 12, 47-qatorlar bilan
    bir kalit, narxlar farq qiladi"). No price of a contradictory key reaches a snapshot.
  - Surveillance's verify-upload parses with the same function, so both exclude exactly the same rows.
- The run is `succeeded` when every row passed, `partially_succeeded` when some rows were rejected, and `failed` when
  the file was rejected.
- Uploading the same bytes again is a no-op: the file is stored once per sha256, and the repeat is recorded as a
  succeeded run with `skipped: 1`.

## In the snapshot

Accepted rows go to `obs.price_observations` (and `obs.entities`, `norm.product_keys`) in the next snapshot, with the
file's class, `freq` `day`, the file and line of every row for lineage, and a trading calendar with basis
`weekday_rule` (Mon–Fri plus any day with an observation; holidays are not marked).

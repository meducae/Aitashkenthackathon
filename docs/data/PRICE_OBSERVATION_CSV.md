# Price observation CSV v1

The upload format for price observations from a judge, an analyst or a partner. The header is fixed by the lead and
does not change within v1. The validator is `server/src/xray/modules/sources/adapters/price_csv.py`; the upload goes
through source `price_observation_csv` (`POST /api/v1/sources/price_observation_csv/files`, or
`xray sources ingest FILE --source price_observation_csv --data-class CLASS`).

Examples:

- `data/reference/uzex-shakar-2024.v1.csv`: 508 real uzex.uz rows (daily minimum and maximum sugar prices of two
  sellers), upload with class `observed_public`;
- `data/reference/examples/price-observations-v1.csv`: five illustrative rows showing every column.

## File

- UTF-8 (a BOM is accepted), comma-separated, `"` quoting, one header row. XLSX is accepted and read from its first
  sheet with the same header.
- Header, exactly and in this order:

```
date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row
```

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

The market of a row follows from its price type: shelf, receipt and market-average types are `retail`; `range_min`,
`range_max`, `initial_offered` and `exchange_quote` exist only on an exchange (`exchange`); `listed`,
`avg_transaction`, `executed` and `weighted_avg` are recorded as `wholesale`, because v1 does not state the market.

## Validation and errors

- A wrong header rejects the whole file (error `header` on line 1).
- Every other problem rejects only its row. Line numbers count the header as line 1, so the first data row is line 2.
  Each rejected row is stored in `src.ingestion_errors` with the line, a code (`invalid_date`, `invalid_entity`,
  `invalid_product`, `invalid_unit`, `invalid_price_type`, `invalid_price`, `invalid_quantity`, `invalid_region`,
  `invalid_source_row`, `invalid_row`, `row_width`), the message listing every problem of that row, and an excerpt.
- Two rows with the same date, entity, product, spec, unit and price type are a duplicate: the later one is rejected.
- The run is `succeeded` when every row passed, `partially_succeeded` when some rows were rejected, and `failed` when
  the file was rejected.
- Uploading the same bytes again is a no-op: the file is stored once per sha256, and the repeat is recorded as a
  succeeded run with `skipped: 1`.

## In the snapshot

Accepted rows go to `obs.price_observations` (and `obs.entities`, `norm.product_keys`) in the next snapshot, with the
file's class, `freq` `day`, the file and line of every row for lineage, and a trading calendar with basis
`weekday_rule` (Mon–Fri plus any day with an observation; holidays are not marked).

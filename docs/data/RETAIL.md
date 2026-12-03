# Retail shelf prices: authorized exports (`retail_export v1`)

Directive 09 §6. No Uzbek retail source permits automated collection (research in `data/reference/SOURCES.md`), so
retail data enters only as **exports a retailer authorizes** and an analyst uploads (option A: no web collector).
Until the snapshot holds one, `/chakana` shows the labelled synthetic sample (*Namuna ma’lumot*, decision 53,
dataset `demo_retail`, class `synthetic_evaluation`). The sample and the exports are never mixed in one analysis.

**Final round.** `/chakana` is visible in the «Bozor ma’lumotlari» group (user, 2026-12-04 00:25, confirmed «Ko‘rinib
qolsin»); decision 72. It shows only the synthetic sample, under the «Namuna ma’lumot» banner. Next stages:
- an authorized retailer export (none exists yet);
- the legal discount test: the promotion engine compares a discount with the 30-day *mean* of observed prices
  (`retail/promotion.py`). The Uzbek rule as the press reports it uses the 30-day *minimum*, and no official text of it
  was verified, so that test is not built.

The served contract is `GET /api/v1/retail/contract`; this page explains it.

## File

UTF-8, comma-separated, a header row. One file is one retailer's listing for one day (`retailer_id` must be the same
on every row and match the code the uploader enters). The uploader states whether the file is the **complete
listing**: only then does a product missing from the file count as `NOT_LISTED`; otherwise its absence is `UNKNOWN`.

| Column | Required | Meaning |
|---|---|---|
| `observed_at` | yes | When the price and availability were observed (ISO date, or a time with `+05:00`) |
| `retailer_id` | yes | Retailer code (one per file) |
| `source_sku` | yes | The retailer's own product code |
| `product_name` | yes | The retailer's name, verbatim (Uzbek Latin, Uzbek Cyrillic or Russian) |
| `geographic_scope` | yes | `branch` (a branch's price), `chain` (the chain catalogue) or `region` (a regional catalogue) |
| `currency` | yes | `UZS` |
| `availability_status` | yes | As stated by the source: `AVAILABLE`, `UNAVAILABLE`, `LIMITED_AVAILABILITY`, `UNKNOWN` |
| `owner_id` | no | The independent economic owner, when the export states it |
| `branch_id` | for `branch` | Branch code |
| `region_id` | for `region` | Region code |
| `gtin` | no | Barcode (GTIN-8/12/13/14); the check digit is verified |
| `brand` | no | Brand |
| `package_quantity`, `package_unit` | no | Pack size (`kg`, `g`, `l`, `ml`, `dona`); otherwise read from the name when unambiguous |
| `regular_price` | no | Regular shelf price, so‘m |
| `promotional_price` | no | Promotion price, so‘m (not above the regular price) |
| `promotion_start`, `promotion_end` | no | Promotion dates (`YYYY-MM-DD`) |
| `source_reference` | no | A link or document reference at the source |
| `collected_at` | no | When the export was produced (ISO with `+05:00`) |

Columns outside the contract are **never stored**; they only count towards the layout fingerprint (a changed layout
is flagged on the run).

## What the server does with a file

- **Rows.** Each row is checked; a rejected row is listed with its line and reason (missing value, unknown scope,
  branch or region missing, currency, unreadable or non-positive price, promotion above the regular price, dates,
  unreadable pack, timezone, another retailer). Two different rows for one product, branch and day are both dropped.
- **Runs.** Every upload is a collection run: `complete`, `partial` (rows rejected, so not a complete listing) or
  `failed` (not UTF-8, empty, required columns missing, several retailers, no accepted row). A failed file is kept as
  a failed attempt and may be retried; the same file is accepted once.
- **Availability.** `NOT_LISTED` and `COLLECTION_FAILED` never come from the file: they are derived from the runs.
  On a failed attempt the retailer's expected listings are `COLLECTION_FAILED` (a gap in the data, never "unavailable");
  on a complete listing an absent product is `NOT_LISTED`; otherwise `UNKNOWN`. Gaps are not counted as stockouts.
- **Scope.** A chain or regional catalogue price stays the chain's or region's: it is never assigned to branches.
  Listed (shelf) prices are kept apart from transaction prices (fiscal receipts are a separate dataset).
- **Identity.** A valid GTIN with a consistent pack is an exact match across retailers; otherwise name, pack and unit
  rules propose a comparable-unit-price link to the one catalogue, and an ambiguous name gets no guess. Nothing enters
  a price series until a link is confirmed by a reviewer (`entities.review`) with a reason; reviewers may also link a
  catalogue product by hand. Precision is reported per method on the reviewed links only (Wilson 95% interval).
- **Snapshot.** The retail layer (`retail.collection_runs`, `source_products`, `listings`, `identity_links`,
  `substitutes`) and the `retail_shelf` rows of `obs.price_observations` are written at the next snapshot build
  (`xray.modules.retail.snapshot.gather`/`write`), as dataset `retail_authorized_export`
  (`observed_authorized`). Prices are per normalized unit (t, l, pcs); `/chakana` shows them per kg, l or piece.

## Permissions

Reading: `market.read`. Upload: `observations.submit` or `sources.manage` (audited `retail.upload`; digit runs in
file names are masked in the audit). Identity decisions and manual links: `entities.review` (audited).

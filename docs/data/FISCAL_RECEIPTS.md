# Fiscal receipts: connector, format and integrity

Module `server/src/xray/modules/fiscal` (REST under `/api/v1/fiscal`, screen `/cheklar`). Two paths bring receipts
in. They are two sources and two datasets, so two data classes, and are never mixed in one analysis.

**Final round.** `/cheklar` is visible in the «Bozor ma’lumotlari» group (user, 2026-12-04 00:25, confirmed «Ko‘rinib
qolsin»); decision 72. Its receipts stay labelled as analyst-entered samples, because no authorized receipt data exists.
Next stage: the authorized Soliq export, once a data-sharing agreement exists.

| Path | Source | Dataset | Class | State |
|---|---|---|---|---|
| (a) authorized export | `soliq_fiscal` | `fiscal_authorized_export` | `observed_authorized` | **awaiting access**: the import works and is tested, but no data-sharing agreement with Soliq exists, so no real export has been imported. |
| (b) public receipt check | `soliq_receipt_check` | `fiscal_receipt_check` | `observed_public` | manual entry by analysts. The label everywhere is "analyst-submitted sample, not a census". |

No receipt is ever invented. The only hand-written receipts are the test fixtures in `server/tests/fiscal/fixtures/`.
Every row of those carries the `test_fixture` marker, and the import refuses a marked file outside `XRAY_ENV=test`.

## 1. Canonical model

**Receipt** (`fiscal.receipts`):
- identity: the fiscal module (FM / terminal id, QR `t`), the receipt number (`r`) and the fiscal sign (`s`);
- kind: `sale` (Xarid), `refund` (Qaytarish), `advance` (Bo‘nak), `credit` (Kredit) or `correction`;
- time: `purchased_at`, a timezone-aware timestamp (a naive value is read as Tashkent time);
- merchant: a keyed pseudonym of the TIN (`fiscal.merchants.tin_pseudonym`), shown as the code `M-xxxxxxxx`;
- seller kind: `legal_entity`, `individual_entrepreneur` or `unknown`. A 14-digit TIN is a sole proprietor's personal
  ID, so it is only ever stored as the keyed hash;
- the key: `XRAY_PSEUDONYM_KEY`. Outside the test suite, every fiscal write (manual entry, export upload) is refused
  with 503 `pseudonym_key_missing` until it is set (`paths.pseudonym_key`). The development fallback key is printed in
  the repository, and a TIN (10^9 values) or a structured personal ID hashed under it can be recovered by
  enumeration. **No re-key:** clear TINs are never stored, so pseudonyms cannot be recomputed. Set the key once,
  before the first real receipt. Changing it later gives every merchant a second code, so a key change starts a new
  data epoch, recorded as one, and is never mixed silently;
- branch (`fiscal.merchant_branches`: branch code, region, district);
- amounts: the total (JAMI), the receipt discount, the VAT included in the total, and cash / card / other payments;
- for a refund or correction, the original receipt's identity.

**Line** (`fiscal.receipt_lines`): line number, MXIK (IKPU) code, GTIN, printed name, quantity, unit, line amount
(VAT included), the given unit price, the line discount, the VAT rate and amount as given, and the committent's keyed
pseudonym for commission goods.

**Never stored.** A TIN in clear, cashier names, consumer phone numbers, card numbers, personal IDs and every cashback
field or claim record are never stored. These columns and keys are dropped at import and only counted
(`dropped_never_stored` in the run's stats):
- personal: `cashier`, `cashier_name`, `kassir`, `buyer_phone`, `phone`, `phone_number`, `claimant`, `claimant_id`,
  `consumer_id`, `buyer_id`, `buyer_tin`, `buyer_pinfl`, `pinfl`, `card_number`, `card_pan`, `email`;
- cashback: `claim_ref`, `claim_status`, `claimed_at`, `cashback_amount`, `cashback_status`, `claim_channel`, and
  JSONL records of type `claim` / `cashback_claim`.

The DSX receipt explainer picture the user provided on 2026-12-02 was used only as a reference for receipt field
names (Xarid, JAMI, QQS, chegirma, MXIK, ShT kod, FM). It was never used as data. The code never assumes a VAT rate:
the VAT check uses only the rate given on the record.

**Derivations**:
- unit price = line amount / quantity, rounded half-even to 0.01, unless the export gives one. A given unit price is
  only checked by FV03;
- effective unit price: the receipt-level discount is allocated to lines pro rata to their amounts. Each share is
  rounded half-even to 0.01, and the rounding remainder goes to the largest line (the first one on a tie). Shares
  always add up to the discount exactly;
- units (`canon.UNITS`, Latin and Cyrillic spellings): kg→t ×0.001, g→t ×0.000001, t, l, ml→l ×0.001,
  dona / D. / шт→pcs, m. Any other unit is FV09, and its price is not compared with others.

## 2. Path (a): authorized export, `fiscal_export v1`

Upload: `POST /api/v1/fiscal/imports` (multipart; permission `fiscal.import`; capped at `XRAY_MAX_UPLOAD_MB`). The
contract is at `GET /api/v1/fiscal/contract`.

**The delivered file is never stored.** It carries clear TINs and may carry cashier names, phones or cashback data.
The upload is parsed in memory (`paths.stage_export`). Only its canonical, pseudonymised form is stored, as
`src.source_files` kind `fiscal_export_v1_staged`. That form holds:
- the canonical receipts and verifications;
- the line-numbered record errors;
- the original's name, sha256, size, format, record count, safe column names (`^[a-z][a-z0-9_]{0,63}$` only, so a
  data row read as a header never stores its values) and dropped-field counts.

The original's name is stored and audited with every run of 9 or more digits masked (`*`), so a TIN or personal
ID in a file name never reaches the database or the audit log.

**Temporary spool.** The server's multipart parser (Starlette) keeps an upload up to 1 MB in memory and spools a
larger one to a temporary file in the system temp directory, deleted when the request ends. While the request is
running, a clear export over 1 MB is on the server's disk. Before real exports arrive, that directory must be on
encrypted or memory-backed storage, or the upload must change to a streaming body. This is recorded as a deployment
requirement, not solved in code.

**Access.** For now `fiscal.read` covers the receipts of both paths, shown as merchant codes (lead decision,
2026-12-02). No authorized data exists yet. When access is granted, the data-sharing terms set the access model,
possibly with a separate permission for export receipts.

The staged form is deterministic, so the same export again is the same stored file and a duplicate run. The import job
(`fiscal.import`, `paths.import_export`) reads only the staged form. A file marked `test_fixture` is refused outside
tests before anything is stored.

### CSV (UTF-8, one row per receipt line; the receipt fields repeat on every line of the receipt)

| Column | Required | Meaning |
|---|---|---|
| `fiscal_module_id` | yes | FM / terminal id (QR `t`) |
| `receipt_number` | yes | receipt number (QR `r`) |
| `fiscal_sign` | yes | fiscal sign (QR `s`) |
| `receipt_kind` | yes | `sale`, `refund`, `advance`, `credit` or `correction`; only `sale` yields prices |
| `purchased_at` | yes | ISO 8601; without an offset it is read as Tashkent time |
| `merchant_tin` | yes | 9 or 14 digits; replaced by a keyed pseudonym at import |
| `seller_kind` | no | `legal_entity` or `individual_entrepreneur`; 14 digits is always `individual_entrepreneur` |
| `branch_code`, `region_id`, `district` | no | point of sale; the region is resolved against `norm.regions` |
| `total_amount` | yes | JAMI, VAT included |
| `discount_amount`, `vat_amount` | no | receipt discount; VAT included in the total |
| `cash_amount`, `card_amount`, `other_amount` | no | payments |
| `original_fiscal_module_id`, `original_receipt_number`, `original_fiscal_sign` | for refunds and corrections | all three or none |
| `line_no` | yes | positive integer, unique within the receipt |
| `mxik_code`, `gtin` | no | classification code and barcode |
| `product_name` | yes | printed name |
| `quantity`, `unit`, `line_amount` | yes | quantity, unit as printed, line amount |
| `unit_price`, `line_discount`, `vat_rate`, `line_vat_amount` | no | as given |
| `committent_tin` | no | replaced by a keyed pseudonym |
| `test_fixture` | test files only | `1` marks a hand-written fixture; refused outside tests |

Amounts are exact decimals written as text (`12500.00`). In JSONL a float is refused; integers are fine.

### JSONL (one JSON object per line, `record_type` decides)

- `receipt`: the receipt fields above plus `lines`, a list of line objects;
- `verification`: identity, `method` (`authority_lookup` or `fiscal_sign_check`), `result` (`valid`, `invalid`,
  `not_found`, `error` or `not_available`), `authority`, `checked_at`;
- `claim` / `cashback_claim`: dropped and counted, never stored;
- `test_fixture`: marks the file as a test fixture.

### Errors, duplicates, runs

- Each run is an `src.ingestion_runs` row with a checkpoint (the latest purchase time and file).
- Record errors are stored per record in `src.ingestion_errors` with the CSV line or JSONL line number in
  `record_ref`. A message names the field, never its value, and there is no excerpt: a shifted row can put a TIN or
  a name into any field. A record error rejects only that record.
- A missing required column is blocking schema drift: the whole file is rejected. Unknown extra columns are reported
  as drift.
- Duplicates inside one file:
  - the same CSV row repeated counts once (`duplicate_rows`);
  - the same line number with different content is `line_conflict`, and the whole receipt is held back;
  - the same receipt identical twice counts once (`identical_in_file`).
- The same file again (same sha256) is a no-op run.
- Re-delivery in a later file:
  - identical content adds an observation (`fiscal.receipt_observations`) and never a second receipt;
  - different content keeps the original values, stores the new delivery as an observation and raises FC01 with the
    changed fields.

## 3. Path (b): public receipt check (manual entry)

### What was checked (2026-12-02, generic User-Agent)

- `ofd.soliq.uz/robots.txt` and `new-ofd.soliq.uz/robots.txt` both return 404. Under RFC 9309 that means no
  restriction.
- No published terms of use were found (web search in Uzbek and Russian; nothing in the page bundle).
- The receipt page `https://ofd.soliq.uz/check?t=…&r=…&c=…&s=…` is a client-side application that renders nothing on
  the server. Its data comes from `POST new-ofd.soliq.uz/api/payment`, an undocumented endpoint. Its requests carry
  `X-Timestamp` / `X-Signature`, an HMAC that the page's JavaScript computes with a key embedded in the bundle.

### Decision

Reproducing that signature from our server or web client would circumvent an access control (directive 01) and call
an undocumented endpoint. So **the server never opens receipt pages**, and nothing crawls or enumerates receipts. The
lead and the supervisor approved this.

### How entry works

1. The analyst pastes the QR link. `POST /fiscal/receipt-checks/link` only parses it:
   - allowed: host `ofd.soliq.uz`, paths `/check` and `/epi`, safe tokens, no repeated parameters, no credentials;
   - `c` is read as the issue time when it is a 14-digit timestamp;
   - the response says whether this receipt was already submitted.
2. The analyst opens the official page in their own browser and enters the lines, then confirms every line
   (`confirmed: true`) and attests that the entry matches the page (`attested`).
3. `POST /fiscal/receipt-checks` (permission `fiscal.submit`):
   - the identity and the time come from the link; a fiscal sign typed in is accepted only when the link has none,
     and must match it otherwise;
   - only sale receipts are accepted;
   - the canonical transcription (pseudonyms only, never a TIN) is stored as an immutable `src.source_files` document
     with its sha256, and its `origin_ref` is the link;
   - a verification row records method `manual`, authority `analyst_attestation`, result `not_available` and the
     `attested` flag. It is the analyst's attestation, not an authority check: the server never contacted
     ofd.soliq.uz, so a manual receipt is never `verified`;
   - a time typed in that differs from the link's `c` time by more than a minute raises FV12 (high), so the receipt
     is `rejected` until reviewed.

The evidence is the link plus the stored transcription. Screenshots and PDFs of the page are not stored, because they
show the cashier's name. A transcribed receipt is at best `accepted_with_limitations`.

`/manbalar` and `GET /fiscal/sources` show, for each path, the real counts from the store. For the authorized export
the state is "awaiting access".

## 4. Integrity: rules, signals and states

Engine `fiscal-integrity-1` (`integrity.py`). There are three signal classes, kept separate: validation failures,
consistency conflicts and statistical anomalies.
- Signals are reasons for review. They are not findings of fraud, and a score is a rank, not a probability.
- Parameters: tolerance 1 so‘m; statistical peers need at least 8 lines with the same MXIK code and unit; outlier
  when the robust z (MAD × 1.4826) is over 5; quantity outlier at 50 times the median.
- Statistics use only receipts without validation failures.

| Rule | Class | Severity | Name | What it checks |
|---|---|---|---|---|
| FV01 | validation_failure | high | Miqdor noto‘g‘ri | Sotuv satrida miqdor nol yoki manfiy. |
| FV02 | validation_failure | high | Summa noto‘g‘ri | Sotuv satri summasi yoki chek jami nol yoki manfiy. |
| FV03 | validation_failure | medium | Satr arifmetikasi | Miqdor × berilgan birlik narxi satr summasiga teng emas. |
| FV04 | validation_failure | medium | Chek jami | Satr summalari yig‘indisi JAMI ga teng emas. |
| FV05 | validation_failure | low | To‘lovlar mosligi | Naqd, plastik va boshqa to‘lovlar JAMI dan chegirmalar ayirilganiga teng emas. |
| FV06 | validation_failure | medium | Chegirma summadan katta | Satr chegirmasi satr summasidan yoki chek chegirmasi jami summadan katta. |
| FV07 | validation_failure | low | Pul aniqligi | Summalar tiyindan (2 xona) yoki miqdor 3 xonadan ortiq aniqlikda berilgan. |
| FV08 | validation_failure | high | Vaqt kelajakda | Chek vaqti qabul qilingan vaqtdan keyin. |
| FV09 | validation_failure | medium | O‘lchov birligi noma’lum | Birlik dona, kg, g, l, ml, m dan biriga keltirilmaydi. |
| FV10 | validation_failure | low | QQS mos emas | QQS summasi berilgan stavka bo‘yicha summa ichidagi ulushga (summa × s / (100 + s)) teng emas; stavka faqat yozuvdan. |
| FV11 | validation_failure | low | MXIK kodi shakli | MXIK kodi faqat raqamlardan iborat emas. |
| FV12 | validation_failure | high | Havola bilan mos emas | Chek vaqti QR havoladagi vaqtdan bir daqiqadan ko‘proq farq qiladi. |
| FC01 | consistency_conflict | medium | Qayta yetkazishda boshqa mazmun | Bir xil identifikator boshqa mazmun bilan qayta kelgan (doimiy signal: qayta hisoblashda o‘chmaydi). |
| FC02 | consistency_conflict | high | Bir FM va raqam, boshqa fiskal belgi | Bir manbada bir xil FM va chek raqami turli fiskal belgilar bilan. |
| FC03 | consistency_conflict | medium | FM ikki sotuvchida | Bir fiskal modul ikki turli sotuvchi cheklarida. |
| FC04 | consistency_conflict | medium | Qaytarish asl chekdan katta | Qaytarishlar yig‘indisi asl chek jamidan katta. |
| FC05 | consistency_conflict | low | Asl chek topilmadi | Qaytarish yoki tuzatish ko‘rsatgan asl chek bu manbada yo‘q. |
| FS01 | statistical_anomaly | medium | Narx odatiydan uzoq | Birlik narxi shu MXIK va birlik medianasidan 5 robust z dan uzoq. Xato emas, tekshirish uchun belgi. |
| FS02 | statistical_anomaly | low | Miqdor odatiydan katta | Miqdor shu MXIK va birlik median miqdoridan 50 baravar katta. |

**Reliability state**, in order of precedence:
1. the analyst's latest review decision, with its rationale (`restore` withdraws it). A manual transcription is
   capped: `accept` on it gives `accepted_with_limitations` (reason `review_accept_manual`), never `accepted` or
   `verified`;
2. corrected by a later receipt → `corrected`; refunds covering the total → `reversed`;
3. a high-severity validation failure → `rejected`;
4. a medium validation failure, or a medium or high consistency conflict → `quarantined`;
5. any other signal, a partial refund or a manual transcription → `accepted_with_limitations`;
6. a valid authority lookup or fiscal-sign check → `verified`;
7. otherwise `accepted`.

Each change is a row in the append-only `fiscal.reliability_history`, with the reason, and with the actor and
rationale when a review caused it. Decisions are stored in the append-only `fiscal.review_decisions`
(`POST /fiscal/receipts/{id}/review`, permission `fiscal.review`).

**Contamination rule.** A line enters market analytics only when its receipt is a **sale** in an eligible state
(`verified`, `accepted` or `accepted_with_limitations`). An unusual but valid price stays eligible, with a
limitation. `GET /fiscal/impact` shows the median and mean price per SKU over three sets: verified only, eligible, and
all sale lines. The differences show how much the exclusions change the result.

## 5. MXIK → registry goods

Mappings live in `ref.product_mappings` under the dataset `fiscal_mxik`. `raw_key` holds the code or code prefix and
the `product_key` column holds the registry product id. Each mapping carries its evidence:
- `manual`: an analyst mapped a code printed on a real receipt line to a Registry A or B good. The evidence is the
  receipt link, the line number and the printed name. Only goods with a live entry in Registry A or B are allowed.
- A code already mapped to another good is a conflict and is never overwritten.

A line resolves by its exact code first, then by the longest confirmed prefix. Unmapped lines stay in the receipt and
in `fiscal.line_items`, but never enter the product series. The code length and catalogue prefixes have not yet been
verified against tasnif.soliq.uz, so no catalogue mapping is seeded: every mapping today comes from a real receipt
line (`GET /fiscal/mxik`). This is a stated limitation. Before tasnif.soliq.uz is used as a reference, its robots and
terms are checked and recorded here.

### Product identity of a receipt line (directive 09, sections 6.2 and 6.3)

- **Price class.** A receipt line is an executed transaction price (`price_type = receipt_line`): what a buyer paid
  at a till for one product on one receipt. It is never put in one series with a listed price (a shelf, catalogue or
  promotion price); the retail engine keeps listed prices apart.
- **Identifiers, deterministic first.** A line can carry a GTIN (the "ShT kod" of the authorized export) and an MXIK
  code. The printed name is kept exactly as printed and is never used to match.
- **Relationship to a registry good.** The goods of Registries A and B are commodity classes ("Shakar"), not SKUs.
  - A confirmed MXIK mapping (the `manual` mapping above, with its receipt evidence) puts a line in that class. It is
    compared with other lines of the class per normalized unit (so‘m/kg, so‘m/l, so‘m/dona): **COMPARABLE_UNIT_PRICE**,
    never an exact product match. Different brands and pack sizes of sugar are comparable per kilogram; they are not
    the same product.
  - A line without a confirmed mapping is **UNRESOLVED_MATCH**. It stays in its receipt and never enters a series.
- **Exact matches.** **EXACT_PRODUCT_MATCH** between two lines needs the same GTIN with a valid GS1 check digit.
  - The GTIN is not validated yet. That check comes with the retail identity engine (`modules/retail`), which owns the
    relationship types and their review queue.
  - Equal MXIK codes are not treated as an exact match until the catalogue's structure is verified against
    tasnif.soliq.uz (see the limitation above).

## 6. Series in the snapshot

`snapshot.py` (`gather` / `write`; called by the snapshot builder) writes, per dataset:
- `meta.datasets`: rows = sale lines, with the receipt count and the limitation in the notes;
- `meta.source_files`: each file with its sha256;
- `fiscal.line_items`: every sale line with its state and eligibility;
- `obs.entities`: one per branch, coded `M-xxxxxxxx/branch`, never a name;
- `norm.product_keys`;
- `obs.price_observations`:
  - `price_type receipt_line`, `market_type retail`, `freq day`;
  - entity = branch, owner = merchant code;
  - product key = `product_key(product_id, "<dataset> mxik:<code>", unit)`;
  - price per normalized unit (t, l, pcs, m): the printed unit price before discounts; only lines mapped to a
    registry good;
  - `promo`: `yes` or `unknown`, never `no` (below).

The projection is deterministic and is a no-op without fiscal files. Surveillance reads `receipt_line` daily series.
Retail synchronization reads `receipt_line` as its own run (xray-simulation, 758eac9), never mixed with
`retail_shelf`. Receipt-line prices are a different price type and are never relabelled as shelf prices.

### Promotion state (`promo`)

| On the receipt | `promo` |
|---|---|
| a discount printed on the line (`line_discount` > 0) or on the receipt (`discount_amount` > 0) | `yes` |
| no printed discount (zero or empty) | `unknown` |
| a negative discount (invalid, FV06) | `unknown` |

Reason: a printed discount is evidence that the sale was discounted, so a promotion is assumed. Its absence is not
evidence that no promotion was running. Nothing in the receipt format requires a promotion to be booked as a
discount: a promotion booked as a lowered unit price prints only that price. No field, in either path, marks a price
as promotional. So a receipt can omit a running promotion, and `no` would claim more than the receipt shows.
The rule is `snapshot.promo_state`.

Consequence (decided 2026-12-02 at xray-simulation's request through the lead): the detector leaves out of group
voting every pair that touches `yes` or `unknown`. Receipt runs therefore list their pairs as evidence but form no
cards. That is correct: a card needs a source that affirms "no promotion", and receipts do not carry one.

Receipt cards (lead decision, 2026-12-02):
- Deferred. The honest route is the analyst's own attestation at purchase, recorded per line with authority
  `analyst_attestation`, e.g. "javonda aksiya belgisi yo‘q edi" (no promotion tag on the shelf). Only an attested
  absence would give `no`.
- It needs a schema addition, so it waits until real receipts are being entered and receipt cards are requested.
- A temporary-reduction ("sale") filter in the detector is rejected: it would also guess.

Tests:
- `test_promo_state_printed_discount_is_yes_absence_is_unknown` (units);
- `test_printed_discount_is_promo_yes_and_its_absence_unknown` (manual entry: line discount, receipt discount, none);
- the projection test (the fixture prints no discount, so only `unknown`).

Results over the snapshot:
- `GET /fiscal/series`: daily min / median / max per branch and SKU, eligible lines only by default;
- `GET /fiscal/impact`;
- `GET /fiscal/sampling`: coverage by region, merchants, branches, days and SKUs, with the sampling-bias limitation.

## 7. The model provider (decision 43)

`xray.modules.fiscal.privacy.model_safe(con, snapshot_id, dataset_id, period="week" | "month")` is the only fiscal data
that may go to an external model provider. In this version no analyst tool reads fiscal data: nothing outside the
fiscal module calls `model_safe`, and its rules are pinned by `server/tests/fiscal/test_fiscal_privacy.py`. A future
analyst tool may send fiscal data only through it. The engines and `/cheklar` keep reading the full data under
`fiscal.read`; this rule governs only what leaves for the provider.

- **Dataset.** Only the public receipt check (`fiscal_receipt_check`).
  - The authorized export returns an ineligible result with no table and no facts.
  - The synthetic sample (`demo_fiscal`, section 8) is refused the same way (decisions 43 and 53).
  - No sharing terms exist yet, and none are assumed to cover a third-party model provider.
- **Cells.** Eligible receipt lines mapped to a registry good, grouped by period and product key.
  - The period is an ISO week (from Monday) or a calendar month.
  - A cell is shown when it holds at least 5 lines from at least 3 receipts and 2 merchants.
  - Smaller cells are only counted (`cells_suppressed`), never shown.
- **Prices.** The 25th percentile, median and 75th percentile per normalized unit (so‘m/kg, so‘m/l, so‘m/dona).
  - The minimum and maximum are not given, because each one is a single receipt's price.
  - The line minimum keeps the quartiles from giving prices back. With 3 lines, p25, median and p75 would give back
    all three prices. With 5 or more, the quartiles interpolate between interior prices only, so the cheapest and
    dearest lines never enter what is shown (tested by `test_a_cell_never_gives_back_its_prices`).
- **Allowlist.**
  - Columns (`MODEL_SAFE_COLUMNS`): `period_start`, `product_key`, `product_label` (the registry good's name),
    `price_unit`, `receipts`, `merchants`, `lines`, `price_p25`, `price_median`, `price_p75`, `discounted_lines`.
  - Facts: `cells_shown`, `cells_suppressed`, `min_receipts`, `min_merchants`, `min_lines`.
- **Never sent.**
  - Receipt lines and receipt identity: FM number, receipt number, fiscal sign, QR link, purchase time.
  - STIR, JSHSHIR and their keyed codes: merchant `M-…`, branch and entity codes.
  - Printed product names, payments, the district, and source file references.
  - The MXIK code. The product is named by its registry good, which keeps the scan's digit rule strict.
- **Residual risk.** The size rule is the usual minimum in statistical disclosure control, not a guarantee. Someone
  who already knows most of a cell's prices can narrow down the rest from the quartiles. Raising the thresholds is a
  one-line change (`MIN_LINES`, `MIN_RECEIPTS`, `MIN_MERCHANTS`) if the sample grows.
- **Payload scan.** `find_fiscal_identifiers(payload)` finds three things: receipt links (`*.soliq.uz/…`), merchant
  codes, and runs of 9 or more digits (STIR, fiscal sign, JSHSHIR, FM digits).
  - `find_identifiers_in(value)` runs the same scan over a decoded JSON payload. It scans every string and key,
    with UUIDs taken out first. JSON numbers are measures (amounts, values per tonne, counts) and are not scanned,
    so an exchange deal total does not trip the digit rule, while the same digits as a string do.
  - The analyst's provider-payload test runs it over every payload.
- **Structural guard.** `FISCAL_DATASETS` names every fiscal dataset id of the snapshot (`fiscal_receipt_check`,
  `fiscal_authorized_export`, `demo_fiscal`). A tool that reads the snapshot by dataset id refuses these, so fiscal
  data reaches the provider only through `model_safe`; the payload scan is the backstop.

Tests: `server/tests/fiscal/test_fiscal_privacy.py`.

## 8. Namuna ma’lumot: the synthetic sample (decision 53)

A path that holds no receipts does not show an empty state. /cheklar shows the same workspace over a synthetic sample,
under a banner that says it is synthetic and not real. The real entry action stays beside it (on the export path, the
awaited access is stated instead). The first real receipt of the path replaces the sample.

- **Source.** `xray.modules.fiscal.demo`, served by `GET /fiscal/demo` (fiscal.read): source and dataset
  `demo_fiscal`, class `synthetic_evaluation` on every record and result, generator version 1, seed 20261201.
- **What is real is the processing.** The generator builds canonical receipts. Then the real code runs on them:
  - the integrity engine (`integrity.evaluate`, `state_for`) gives the signals and states;
  - the integrity summary comes from the same builder as for stored receipts (`service.integrity_result`);
  - `snapshot.write` projects the sale lines into an in-memory DuckDB snapshot of their own;
  - the fiscal analytics (`series`, `sampling`, `impact`) compute the price band from that snapshot.
- **Never mixed, never sent.**
  - Nothing is written to `fiscal.*`, the object store or the shared analytical snapshot.
  - The router's dataset pattern keeps `demo_fiscal` off the shared snapshot's endpoints.
  - The dataset is not in `MODEL_SAFE_DATASETS`, so nothing of it reaches the model provider (decision 43).
- **Plainly synthetic identifiers.**
  - Merchant, terminal (FM), receipt number and fiscal sign start with `NAMUNA-`, and printed names start with `NAMUNA`.
  - No shown identifier holds 9 or more digits in a row.
  - The MXIK codes are six-digit placeholders starting with `000`, not catalogue codes.
  - There are no QR links, tax numbers or VAT figures.
- **Planted cases, each found by the real engine.**
  - FV04, JAMI differs from the lines: quarantined.
  - FV08, purchased after delivery: rejected.
  - FC02, one FM and number with two signs: both quarantined.
  - FS01, a sugar price far off the rest: accepted with limitations.
  - FS02, a 50 kg bag among 1–2 kg packs: accepted with limitations.
  - A full refund reverses its sale.
  - A three-day printed promotion on one seller's sunflower oil gives `promo = yes`.
  - A receipt-level discount separates the effective unit price from the printed one.
- **Web.** The same hooks serve the sample under the view source `demo_fiscal` (one cached request, read through
  `select`).
  - The inspector is read-only for sample receipts.
  - The MXIK panel, which shows real mappings, is hidden over the sample.
- **Tests.** `server/tests/fiscal/test_fiscal_demo.py` and the sample tests in `web/src/features/fiscal/FiscalPage.test.tsx`.

## 9. Directive status (GAPS)

| Item | Status | Evidence |
|---|---|---|
| 01.F7 Fiscal Receipt Integrity | implemented for path (b) and the authorized-export format; authorized data still awaits access | this document; `server/tests/fiscal/` |
| 01.D1 Validation rules | receipt rules FV01–FV12 with line-numbered record errors | `integrity.py`, `parse.py`, `test_fiscal_store.py` |
| 01.D2 Duplicate resolution | in-file rows and receipts, the same file, re-delivery (FC01), FM+number with another sign (FC02) | `parse.merge_duplicates`, `store.put_receipt` |
| 01.D3 Integrity anomaly detection | three signal classes with reason codes, robust-z price and quantity outliers, review history | `integrity.py`, `fiscal.integrity_signals` |
| 01.D4 Reliability states, immutable history | eight states, append-only history and decisions | `store.evaluate_source`, `store.review` |
| 01.D5 Contamination-resistant analytics | eligible-only projection plus the verified / eligible / all comparison | `snapshot.py`, `analytics.impact` |
| 01.D6 Cashback sampling bias | cashback data is not stored by decision; `/fiscal/sampling` states the bias of a submitted sample; no cashback-specific estimate | `analytics.sampling` |

# Session `fiscal`: fiscal receipt connector and receipt integrity (directive 01; user context of 2026-12-02)

Read `docs/sessions/_common.md` first. The lead session is `competition-xrayai-d2`.

## Why this exists

The user (verbatim, via the supervisor): "Biz qilayotgan loyiha hozir davlatda quyidagicha ishlamoqda ular avval
aytganimdek soliq ilovasidan olmoqda narxlarni". The government process we are replacing takes its retail prices from
the Soliq app, that is, from fiscal receipts. Fiscal receipts are therefore the real production input for retail prices.
A "documented prerequisite" is no longer enough.

Two rules hold throughout:
- never fabricate receipts;
- never claim an integration we do not have (directive 04).

## Read first

- `docs/directives/01-master-directive.md`: `fiscal_receipt_intelligence` and `data_integrity_engine`.
- `docs/directives/04-…md`: the data classes.
- `docs/directives/GAPS.md`: rows 01.F7 and 01.D1–D6.
- `server/src/xray/contracts/fiscal.py` and `server/src/xray/db/schema/fiscal.py`, which already exist.
- `server/src/xray/modules/sources/**`, session data's module. Reuse its PoliteClient, robots, sha256 object store and
  ingestion patterns; don't copy them.

## You own

- `server/src/xray/modules/fiscal/**` (the module `fiscal` is already listed in app_modules) and `server/tests/fiscal/**`.
- `docs/data/FISCAL_RECEIPTS.md`.
- `web/src/features/fiscal/**`: the `/cheklar` screen, ready=false until verified.
- Lead-owned; send changes to the lead:
  - contract changes (`contracts/fiscal.py`);
  - schema changes (`fiscal.*`, through a lead migration);
  - new dependencies.
- The `soliq_fiscal` source row on /manbalar belongs to session data. Ask it for the state changes below.

## Build

1. **Canonical model (01).**
   - Receipt: fiscal sign or receipt id, terminal or FM id, merchant TIN, branch, region, timestamp.
   - Item: MXIK/IKPU code, name, quantity, unit, unit price, discount, VAT, total.
   - Merchant TINs are shown as keyed codes, the same way as the registry. Store no personal data (for example, cashier names).
2. **Integrity (01 `data_integrity_engine`).**
   - Schema validation, with per-record errors and line numbers.
   - Duplicate resolution (the same fiscal sign, re-submissions).
   - Reliability states and the contamination rules, applied to receipts.
   - A MXIK-to-product mapping for the Registry A and B goods, each with its evidence.
3. **Series.** Daily per-branch and per-SKU price series in `obs.*`. They feed the retail synchronization detector and
   surveillance.
   - An authorized export is `observed_authorized`.
   - A public receipt check is `observed_public`, with an explicit limitation: an analyst-submitted sample, not a census.
4. **Input path (a): authorized export.**
   - An import of CSV or JSON in a versioned schema, documented in `docs/data/FISCAL_RECEIPTS.md`.
   - Ready for the day access is granted.
   - Tested on a hand-written fixture marked as a test fixture only. It never enters a production dataset.
5. **Input path (b): public receipt check.**
   - A receipt's QR link opens its public page on the tax service. An analyst submits receipt links (and, if you add
     decoding, QR images). The server reads the public page into line items: real, current, provable, and each price
     linked to its official receipt page.
   - **First check that host's terms and robots.txt** and record what you found in FISCAL_RECEIPTS.md.
   - If automated reading is not allowed, the path becomes manual entry from the receipt, with the link stored as evidence.
   - Never bulk-crawl. Read only analyst-submitted links, rate-limited, with the generic User-Agent, storing each raw page
     with its sha256.
6. **/manbalar status.**
   - "authorized export: awaiting access" until real access exists.
   - The receipt-check path shows its real receipt count.
7. **GAPS.md.** Send the lead updated status and evidence for 01.F7 and 01.D1–D6. The lead commits the file.

## Done

Tests, the full checks (`_common.md`, Commits) and a browser check of /cheklar at 1440, 768 and 390 with real submitted
receipts, if the host allows reading them. Then message the lead: commits, what works, what doesn't, the terms and
robots findings, and any contract, schema or dependency requests.

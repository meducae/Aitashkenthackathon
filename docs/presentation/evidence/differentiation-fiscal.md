# Evidence: differentiation, the Uzbek and retail references (directive 12 §19)

Owner: xray-fiscal. This is the companion to xray-intl's [`differentiation.md`](differentiation.md), which covers the
HCC platform, Nasdaq, cartel screening and the integrated workflow. Read both. This file covers:
- NarxStat;
- FAIR PRICE;
- PosoKanei and Keyvoto;
- our own retail-price and fiscal-receipt capabilities.

Checked on 2026-12-03 between 14:10 and 14:27 (the live retail figures after round 2 at 14:27):
- the code: platform/v1 at `e2f47c3`, read-only (the cited files are identical on session/fiscal `ffc5b60`);
- the live server: https://xray.86-106-181-114.sslip.io, read-only, signed in as the judge persona "Tahlilchi (hakam)";
- the sources: web search on 2026-12-03, and `docs/research/posokanei-keyvoto.md` (retrieved earlier the same day).

Nothing here was tested hands-on in another product.

## Marks

The marks are xray-intl's, so the deck reads one format.
- **C**, confirmed: the organisation's own page or document says it.
- **NV**, not publicly verified: no official statement found either way. It never means "they lack it".
- **OV**, ours verified: in our code, with a test, an endpoint or a file:line.
- **OP**, ours planned or externally dependent.

How each source was read:
- **[X]**: an official page, read through search-engine extracts only. Re-read it before a slide quotes it.
- **[P]**: press.
- **[T]**: a third-party open-source README.

Press and third-party sources never make a C.

## 1. NarxStat: narx.stat.uz, the National Statistics Committee (Uzbekistan)

What it is, per the press:
- **NV [P]**: the Committee launched narx.stat.uz as an open-data platform for price statistics on 13 Nov 2026
  ([daryo.uz](https://daryo.uz/2026/11/13/ozbekistonda-narxlar-statistikasi-boyicha-narxstat-platformasi-ishga-tushirildi/),
  [spot.uz](https://www.spot.uz/oz/2026/11/13/stats-platform/)).
- **NV [P]**: the press lists its contents as:
  - the CPI;
  - weekly average prices of staple foods and fuel by region and district;
  - a housing price index and the industrial PPI;
  - CSV and JSON download, and an API without registration.

  This comes from xray-intl's search; we found no stat.uz page that states it.
- **NV [P]**: narxtahlil.uz is a separate Central Bank platform (April 2026, per daryo.uz).

What we read ourselves, from data's notes:
- **C**: the site serves "To‘liq narx to‘plami": average prices of 37 products for the 14 regions and their districts
  (`docs/data/NARXSTAT.md`, xray-data, checked 02.12.2026).
- **C**: its `/api/` is closed to bots by robots.txt, so a person downloads each week's file.

How it relates to us. NarxStat is a **source, not a competitor**.
- **OV**: we ingest its weekly file as `narxstat_weekly`, class `aggregated_observations`. These are statistical
  averages and are never shown as sellers.
- It arrives through the manual path (`manual_upload`); xray-data's evidence file has the counts.
- NarxStat publishes official averages. We use them as one input to screening, and publish no official statistics.

## 2. FAIR PRICE (Uzbekistan)

- **NV**: we found **no official page for a product named "FAIR PRICE"**. We searched raqobat.gov.uz, soliq.uz, gov.uz
  and lex.uz on 2026-12-03.
  - Directive 01 lists it next to FAIR TECH, Product Info and Pharm Info.
  - We describe no capability of FAIR PRICE itself. A slide must not either.
- **C [X]**: the nearest documented system is the Competition Committee's **FAIR TECH** unified information system,
  together with a receipt check in the Soliq app: "Since May 1, 2023, if scanning a QR code through the 'Soliq'
  mobile application reveals an overstatement of markups on medicines' established retail prices, a message is sent
  automatically to the Competition Committee" ([raqobat.gov.uz/en/?p=26023](https://raqobat.gov.uz/en/?p=26023), read
  through a search extract).
  - Whether "FAIR PRICE" is this module is NV.
- **C [X]**: the Committee sought IT companies to develop and implement FAIR TECH, per IT Park's notice
  ([it-park.uz](https://www.it-park.uz/index.php/en/itpark/news/uvazhaemye-rezidenty-7)). Its live scope is NV.
- **NV [P]**: under a Cabinet of Ministers resolution of 21 Oct 2025, the "old price" in a discount must be the lowest
  price of the preceding 30 days. Agricultural products are excluded. Sellers keep 30 days of price records.
  - Sources: [kun.uz, 23 Oct 2025](https://kun.uz/en/news/2025/10/23/uzbekistan-tightens-rules-to-prevent-fake-discounts-in-retail-trade)
    and [zamin.uz](https://zamin.uz/en/society/164637-discount-and-promotion-rules-have-been-revised-in-uzbekistan.html).
  - The press sources differ on when the 30 days start. The lex.uz text was not read.
- **NV [P]**: in October 2026 the Committee *proposed* that shoppers scan a QR code next to a product to see its
  earlier prices ([kun.uz, 27 Oct 2026](https://kun.uz/en/news/2026/10/27/competition-committee-proposes-digital-tracking-of-prices-and-discounts-after-finding-misleading-promotions-58143)).
  This is a proposal, not in force.

How it relates to us:
- **OP**: we have **no Soliq or FAIR PRICE connection**. Live `GET /api/v1/fiscal/status` (14:17) returns
  `integration_state: awaiting_authorization`, `receipts: 0`, `authorized_sources: []`.
  - The import format (`fiscal_export v1`) is built and tested.
  - The condition is a data-exchange agreement and API access.
- **OV**: one receipt at a time, an analyst can enter a receipt they read on the official public receipt page.
  - The server only parses the link and **never opens it** (`server/src/xray/modules/fiscal/router.py:126-129`).
  - Live `GET /api/v1/fiscal/sources` (14:17): path `receipt_check`, state `manual_upload`, 0 receipts.
- **OV, with a stated gap**: our promotion engine flags two things.
  - `inflated_reference`: the stated regular price is above every regular price observed in the 30 days before the
    promotion.
  - `discount_not_below_reference`: the promotion price is not below the 30-day mean of observed prices.
  - Code: `server/src/xray/modules/retail/promotion.py:6-15` and `:89-121`.
- **OP**: the legal test as the press describes it (old price = the 30-day *minimum*) is stricter, and it is **not
  implemented**.
  - A stated old price between the 30-day minimum and maximum passes our check.
  - Our signals are leads for an analyst, never a legal finding.

## 3. PosoKanei and Keyvoto (Greece)

Source: `docs/research/posokanei-keyvoto.md`.
- `posokanei.gov.gr` answered HTTP 403 and was not retried.
- `keyvoto.com` is a script shell with no readable text.

So every statement about them is **NV**: press [P] or third-party [T].

| Capability | Them | Source | Ours | Our proof |
|---|---|---|---|---|
| Official government price-comparison app for supermarket chains | NV [P] | S1 newsit.gr | **Not ours.** We are an analyst tool with no consumer app and no retailer feed | n/a |
| Exact comparison: same brand, package and quantity; private label left out | NV [P] | S2 protothema.gr | **OV**: an exact match needs a valid GS1 GTIN; brand, package and quantity without an identifier goes to review, never an automatic exact match | `retail/gtin.py:3,35`, `retail/identity.py:4-14,104-110` |
| A 30-day mean that includes promotions as the comparison basis | NV [P] | S1, S2 | **OV**: the same 30-day mean of observed days, with the count of observed days stated and no missing day filled | `retail/promotion.py:6-7,89-95` |
| Two months of price history | NV [P] | S2 | **OV (sample only)**: history from the first successful collection, gaps left empty | `/chakana?bolim=tarix` |
| Public read-only API, daily price history, `has_discount` filter | NV [T] | T1, T2 | **OV**: GET endpoints for history, promotions, availability and identity; promotion is a field, never inferred from a price drop | `GET /api/v1/retail/{history,promotions,availability,identity}` |
| EU price comparison (20 products, VAT excluded, "not a representative basket") | NV [P] | S1 | **OV (namuna) / OP (real)**: xray-intl's benchmark runs live on its labelled demo dataset only; the real foreign side (stat.gov.kz files) is not ingested on the server; see `differentiation.md` §4 | xray-intl, `e8308e0` |
| Keyvoto ACI and Promo ACI: online prices, availability and promotions in real time | NV [P], self-reported | S3–S5 | **OV for the method, OP for the data**: availability states that tell a failed collection (`COLLECTION_FAILED`) from a stockout; no live retailer feed | `retail/availability.py:4-5,21` |
| Retailer and supplier data exchange through an API (Keyvoto PXM) | NV [P], self-reported | S4 | **OV**: authorized retailer export upload (`retail_export v1`), every attempt stored, including failed ones | `POST /api/v1/retail/uploads`, `GET /api/v1/retail/contract` |
| Measured matching quality | NV (not found) | n/a | **OV**: precision per method on reviewed links, with a Wilson 95% interval | `retail/identity.py:187-220`, `GET /api/v1/retail/precision` |

Not verified, and must not appear on a slide (research note "Not verified"):
- PosoKanei's legal basis;
- how it collects prices;
- how many chains it covers, and how often it updates;
- whether it matches by barcode.

## 4. Our retail and fiscal capabilities: what is verified, and on what data

| Capability | Mark | Proof | On the server |
|---|---|---|---|
| Retail export upload: line-level validation, a run per attempt (failed kept), layout fingerprint | OV | `retail/exports.py`, `retail/store.py`; `tests/retail/` | Built. A judge's upload is a dry run ("hakam rejimi: sinov, saqlanmadi") |
| Identity engine: GTIN check digit, exact and comparable-unit-price links, a review queue with reasons, manual links, precision | OV | `retail/identity.py`, `retail/gtin.py`; `GET /retail/review`, `/retail/precision` | On the sample |
| Availability intelligence: a failed collection is never a stockout; a decline before an increase is shown | OV | `retail/availability.py:4-21`; `GET /retail/availability` | On the sample |
| Promotion intelligence: episodes, a return against a structural rise, an inflated reference, a discount against the 30-day mean | OV, with the legal-minimum gap in §2 | `retail/promotion.py`; `GET /retail/promotions` | On the sample |
| Substitution: relationships kept apart from similarity; the twin uses stated substitution shares, never ours | OV | `retail/substitution.py`; `GET /retail/substitutes` | On the sample |
| Fiscal receipts: canonical model, validation FV01–FV12, duplicates FC01/FC02, integrity signals, reliability states with append-only history, MXIK mapping | OV (code and tests) | `fiscal/integrity.py:53-81,365`, `docs/data/FISCAL_RECEIPTS.md` | 0 receipts. `/cheklar` shows the labelled sample (`demo_fiscal`, never in the shared snapshot) |
| Only eligible receipts enter analytics, with a verified / eligible / all comparison | OV | `fiscal/snapshot.py:18-19`; `GET /api/v1/fiscal/impact` | No real receipts |
| Real retailer prices | **OP** | No retailer has given an export, and no source permits collection (`data/reference/SOURCES.md`) | None |

Tests:
- 149 passed in `tests/iam`, `tests/retail` and `tests/fiscal` under the gate lock (2026-12-03 12:08, commit `d8b783b`).
- 40 passed in web `src/features/fiscal` (13:13 and 13:16).

### The retail sample on the server (labelled, never real)

Dataset `demo_retail`:
- class `synthetic_evaluation`, label "Namuna ma’lumot: sintetik chakana tarmoqlar (haqiqiy emas)";
- generator `fiscal.retail_demo` v1, seed `retail-demo-1`.

Counts from xray-data's check build of `73d69ab` (reported by xray-data):
- 1,660 price observations from 2026-10-05 to 2026-12-03;
- `retail.collection_runs` 180, `listings` 2,100, `source_products` 19, `identity_links` 29, `substitutes` 10.

My isolated production build (13:50) gave the same 1,660 observations, 2,100 listings and 19 products.

**Live after round 2** (14:27, `GET /api/v1/retail/overview?dataset_id=demo_retail` as "Tahlilchi (hakam)"):
- snapshot `snp_20261203T092100_4b0329`, coverage 2026-10-05 to 2026-12-03, 3 retailers;
- 19 source products: 11 exact (GTIN), 3 comparable by unit price, 5 unresolved (in review);
- 1,660 price observations in the series;
- 7 failed collections, 6 stated unavailable by the source, 8 not listed in a complete listing.

The 14:17 read returned no facts, because the snapshot then (`snp_20261203T082107_8e42ed`) predated the demo stage.
The period ends at the snapshot's anchor date, so after a rebuild the dates can move: re-read before a slide quotes
them.

## 5. Screenshot states (phase B)

**Not for the deck.** In the final, `/cheklar` and `/chakana` are hidden from the navigation (`ready = false`,
docs/PRODUCT.md, 2026-12-03) and are next stages. Don't capture them for slides. The states below stay for a juror who
asks to see the retail engines by URL; the §1–§4 facts are unchanged.

Sign in at `/kirish` with the judge persona "Tahlilchi (hakam)" (one tap). Every retail state shows the
"Namuna ma’lumot" banner, and every screenshot must keep it visible.

1. `/chakana?bolim=aksiyalar`: promotion episodes, with price changes in up and down colours.
2. `/chakana?bolim=mavjudlik`: availability states as badges, with `COLLECTION_FAILED` shown apart from "Mavjud emas".
3. `/chakana?bolim=identifikatsiya`: the review queue and precision per method.
4. `/chakana?bolim=tarix`: one product's price history across chains, gaps empty.
5. `/cheklar`: the fiscal integration state ("awaiting authorization") and the labelled sample.

## 6. What a juror could ask

- **"Are these real retail prices?"** No. The retail page runs on a labelled synthetic sample.
  - No Uzbek retailer has given us an export.
  - No source permits automated collection.
  - Real exports go through the same engines once uploaded.
- **"Do you use Soliq or FAIR PRICE data?"** No. The integration is `awaiting_authorization`; the format is ready.
- **"How is this different from FAIR PRICE?"** We could not find an official FAIR PRICE product page. The documented
  FAIR TECH module checks medicine receipts against set retail prices. We screen prices across sources for
  analysts, and we run no consumer-facing receipt check.
- **"Does your discount check match the law?"** Not fully. Ours compares against the 30-day mean and flags a stated
  price above the 30-day maximum. The legal minimum-price test is planned.
- **"PosoKanei already does this."** PosoKanei, as reported, is a consumer comparison app with chain prices.
  - Our retail part is the analyst side: matching quality we measure, failed collections that are never stockouts,
    and promotion tests.
  - It feeds the screening workflow in `differentiation.md`.
  - We hold no comparable retailer data today.

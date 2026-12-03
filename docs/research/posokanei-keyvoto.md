# Reference audit: PosoKanei and Keyvoto (directive 09 §3)

By session fiscal (retail and fiscal intelligence, decision 40), retrieved 2026-12-03. This audit feeds §6 of
directive 09 (the retail engine in `modules/retail`).

Each statement is marked by how it was verified:
- **[S]** secondary: a press article or an official registry entry that quotes or describes the product. Greek quotes
  are translated.
- **[T]** third-party: an independent open-source project's description of the public API. It is not official
  documentation.
- **[I]** our inference.

Neither official site could be read:
- `posokanei.gov.gr` answers automated fetches with HTTP 403. It was not retried, and no access control was worked
  around.
- `keyvoto.com` serves a script-rendered shell with no readable text ("Keyvoto - PXM").

Nothing below is verified against an official PosoKanei or Keyvoto document. Do not cite a capability of either
product beyond what is written here.

## Sources

| Id | Source | URL |
|---|---|---|
| S1 | newsit.gr, 22 Nov 2026: PosoKanei's comparison of Greek and EU prices | https://www.newsit.gr/oikonomia/xristika/posokanei-poso-plironoume-stin-ellada-gia-ta-idia-proionta-se-sxesi-me-tin-eyropi-ti-deixnei-i-sygkrisi-timon/4828495/ |
| S2 | protothema.gr: PosoKanei shows the price gap between chains | https://www.protothema.gr/economy/article/1911094/souper-market-to-posokanei-apokaluptei-hasma-timon-metaxu-alusidon-eos-114-akrivotero-to-idio-kalathi-proiodon/ |
| S3 | liberal.gr: "Keyvoto: the startup behind Posokanei" | https://www.liberal.gr/epiheiriseis/keyvoto-i-startup-piso-apo-posokanei |
| S4 | Elevate Greece national startup registry: Keyvoto (self-reported) | https://registry.elevategreece.gov.gr/company/keyvoto/ |
| S5 | Supermarket Awards 2025 entry: KEYVOTO PXM (self-reported) | https://supermarketawards.boussiasevents.gr/winners_2025-99/ |
| T1 | spyrosavl/posokanei: a daily archive of the public API (README) | https://github.com/spyrosavl/posokanei |
| T2 | orestislef/poso-kanei: an app on the public API (README; "not affiliated with the data provider") | https://github.com/orestislef/poso-kanei |

## What PosoKanei is

- **[S]** It is the "official platform and application of Gov.gr" for comparing consumer product prices at
  supermarket chains (S1).
- **[S]** Keyvoto is "the technology partner behind the Posokanei application", built "on behalf of the State". The
  company describes talks with the Ministry of Digital Governance and the Ministry of Development (S3).
- **[S]** Product codes change constantly, so the platform needs ongoing maintenance (S3).
- **[S]** It shows a two-month price history (S2).
- **[S]** Its chain comparison uses a basket of branded products "with the same brand, package and quantity" and
  leaves out private-label products (S2).
- **[S]** The comparison basis is the arithmetic mean of daily prices over 30 days, and promotional discounts are
  included in that mean (S1, S2).
- **[S]** The EU comparison (S1):
  - It covers 20 everyday products, with prices excluding VAT.
  - It compares the Greek 30-day mean with the average of the available prices in 6–8 EU countries per product.
  - It uses "the same branded products".
  - It states that the selection "is not a representative consumption basket".
- **[T]** The public API at `api.posokanei.gov.gr` is read-only, according to T1 and T2. It exposes products,
  retailers, categories, a per-product daily price history (`/products/{id}/history`) and a `has_discount` filter.
- **[T]** It does not paginate past 10,000 results and caps the reported total at that limit (T1).
- **[T]** T1's daily archive has a gap from 2026-07-31 to 2026-08-19 (T1).
- **[T]** The app computes €/kg and €/l itself (T2). Whether the API supplies a unit price is not stated.

## What Keyvoto is

- **[S]** A product experience management (PXM) platform in which suppliers and retailers share product information
  (S4, S5).
- **[S]** "Suppliers can now easily connect with retailers through an integrated API" (S4).
- **[S]** ACI (launched June 2022) and Promo ACI track "prices, availability and promotional activity" at
  e-commerce retailers in real time (S4, S5). S3 describes the same tracking: online prices, product availability
  and presence on the digital shelf.
- **[S]** It claims a presence in 90% of the FMCG market. This is self-reported in an award entry (S5).

## Decisions for the retail engine (directive 09 §6)

1. **An exact comparison needs the same product, not a similar one.** PosoKanei compares only the same brand, package
   and quantity, and leaves private label out (S2).
   - Ours: EXACT_PRODUCT_MATCH requires the same GTIN with a valid GS1 check digit, or a verified product code.
   - Brand, package and quantity without an identifier is a candidate for review, never an automatic exact match.
   - A private-label product is matched only to itself.
   - Basis: [S] S2, plus the lead's identity rule for §6.
2. **The reference price is a stated 30-day mean of observed days.** PosoKanei's 30-day mean includes promotions (S1,
   S2).
   - Ours: the promotion engine compares a price with the mean of the observed daily prices over the previous 30
     days. It states how many of the 30 days were observed, and never fills a missing day.
   - A promotion's end is a return to that reference. A structural rise is a new level above it that persists
     without a promotion.
   - Basis: [S] S1 and S2 for the reference; the rule for telling the two apart is [I].
3. **The promotion state is a field of the observation**, as `has_discount` is a filter of the API (T2).
   - Ours: `promotion_status` and the regular and promotional prices are separate fields of the canonical
     observation (§6.2).
   - The state is never inferred from a price drop alone.
   - Basis: [T] T2 and directive 09 §6.5.
4. **A truncated collection is not an absence.** The public API stops at 10,000 results (T1).
   - Ours: every collection run records the expected total, the count collected and whether it completed.
   - A product missing from an incomplete run is UNKNOWN or COLLECTION_FAILED, never NOT_LISTED or UNAVAILABLE.
   - Basis: [T] T1 and directive 09 §6.4; the rule is [I].
5. **Gaps stay gaps.** Even the third-party archive has a 20-day hole (T1).
   - Ours: history starts at the first successful collection (decision 40), and missing days are left empty in
     every series and chart.
   - Basis: [T] T1 and decision 40.
6. **Product codes drift, so identity is maintained, not computed once** (S3).
   - Ours: a source SKU's mapping to a catalogue product is a stored, reviewable relationship with its evidence and
     reviewer.
   - A source that changes a SKU's identifiers sends that SKU back to the review queue.
   - Basis: [S] S3 and directive 09 §6.3.
7. **The unit price is ours to compute and to refuse.** The third-party app computes €/kg itself (T2).
   - Ours: `normalized_unit_price` comes from the package quantity and unit, through the same unit normalization as
     receipts.
   - When the package cannot be read, the unit price is left empty and the observation is not comparable by unit.
   - Basis: [T] T2; the refusal rule is [I].
8. **Online availability is online availability.** Keyvoto's ACI tracks availability at e-commerce retailers (S4,
   S5).
   - Ours: availability from a website is labelled as listed online, never as physical inventory (§6.4).
   - Basis: [S] S4 and S5, and directive 09 §6.4.
9. **Feeds from retailers come before scraping.** Keyvoto connects suppliers and retailers through an API (S4).
   - Ours: an authorized retailer export uploaded by an analyst, or a documented API, comes before any web
     collection (decision 40).
   - Each source records its permission evidence in `data/reference/SOURCES.md` before an adapter exists.
   - Basis: [S] S4 and decision 40.
10. **Foreign comparisons state VAT, product identity and representativeness.** PosoKanei's EU comparison excludes
    VAT, uses the same branded products and says the basket is not representative (S1).
    - Ours (decision 48): a benchmark appears only with verified, accessible foreign data and an exact product match.
      It states VAT treatment, the observation dates and the currency conversion.
    - A domestic price is never called excessive because a foreign one is lower.
    - Basis: [S] S1 and decision 48.

## Not verified

- PosoKanei's legal basis, or any obligation for retailers to send prices.
- How PosoKanei collects prices (retailer submission or collection), its chain count and its update frequency.
- Whether PosoKanei matches products by barcode (GTIN or EAN).
- Availability or stock status on PosoKanei.
- How any "cheaper alternative" function chooses its alternatives.
- The API's official documentation, terms, rate limits and field schema.
- Keyvoto's role beyond S3's description, and its client figures, which are self-reported.

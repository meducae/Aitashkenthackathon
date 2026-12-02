# NEXUS design language

Owner: MAX side, frontend. Written 8 Nov 2026 for the NEXUS 2.0 redesign. It replaces the visual rules of
[design-system.md](design-system.md); the behaviour rules there (fields, confirmations, freshness, private values) still
hold. Token names keep the `--tz-` prefix so the screens built before the redesign followed without edits.

## 0. Superseded: see DESIGN_SYSTEM.md

On 8 November 2026 the visual language was rebuilt from the official UZEX brandbook. The new language uses:
- blue #002C7D and green #00874F;
- a light interface;
- Onest;
- the official logo;
- an Ozon-order header with search and catalogue;
- Go Invest tables and charts.

The rules are in [`docs/DESIGN_SYSTEM.md`](../DESIGN_SYSTEM.md), the evidence in
[`docs/DESIGN_REFERENCE_AUDIT.md`](../DESIGN_REFERENCE_AUDIT.md) and the change log in
[`docs/UI_REDESIGN_AUDIT.md`](../UI_REDESIGN_AUDIT.md). The visual rules below (colour, type, geometry) describe earlier
iterations and no longer apply. The information architecture, data contracts and interaction states still hold.

## 1. Information architecture

Five experiences in the header, each with its own contextual bar. `navigation.ts` is the source.

| Experience | Route | Contextual bar | Audience |
|---|---|---|---|
| Market (Bozor) | `/app` | none | participant, pro |
| Terminal | `/terminal`, `/terminal/[id]` | none, full bleed | all; operators read only |
| Agents (Vakillar) | `/app/agents`, `/app/agents/[id]` | goals, agents, negotiations, agreements | participant, pro |
| Marketplace (Savdo) | `/marketplace` | catalog, opportunities, segments, selling | all |
| Brokers | `/brokers` | directory, my broker; desk for broker staff | all |
| Operations | `/operator` | market staff only | operator |

The phone bar carries the same experiences, so a phone reaches the same places as a desktop.

## 2. Screen compositions

- **Market Home.** An editorial front page. The biggest mover writes the headline, then one heavy search, then a black
  agent block. Below, a report in ruled columns: movers with one lead, a tile map of regions, openings, the tape. No two
  regions share a shape. When data is thin the page says what it knows: best quotes instead of moves.
- **Terminal.** One black panel of touching regions divided by hairlines: instruments, chart, ladder with depth, ticket,
  tape, orders. Desktop has no page scroll. Phones switch regions with a segmented control.
- **Negotiation cockpit.** Read left to right: who is in the field, how the price moves, who is winning, what needs a
  person. Goal, phase and the eight stages stay in the strip above.
- **Marketplace.** A price list set by a typographer: a product is a ruled line, a region is a row on it, and one axis
  shows every region's price. The quick-buy panel stays beside the list and opens as a sheet on phones.
- **Brokers.** A register. Every fact carries its source, and the profile separates registry, broker-provided, measured
  and unverified into columns. Accountability is a table of who answers for what.
- **Goal and mandate.** Say it on the left, watch it become a ticket on the right. The private limit sits beside the
  market price with one-press starting points.

## 3. Colour

White is white, black is black, and neutral grey marks wells and hover only. Tints are gone: `-soft` tokens are neutral
or white, and selection reads through a rule. Contrast is WCAG 2.2 relative luminance.

| Brief token | On white | On black | Decision |
|---|---|---|---|
| Exchange Blue `#1640FF` | 6.54 | 3.21 | Kept. Text on black uses `#7C96FF` (7.66); the fill stays, with a white label (6.54). |
| Signal Orange `#FF4D00` | 3.33 | 6.31 | Fill only, always with a black label. Text on white uses `#BF3900` (5.53). |
| Market Up `#00B85C` | 2.62 | 8.01 | Fill and black surfaces. Text on white uses `#007A3D` (5.45). |
| Market Down `#F12642` | 4.12 | 5.10 | Fill and black surfaces. Text on white uses `#D30F2C` (5.42). |
| Neutral Border `#D9D9D9` | 1.41 | | Decorative rules only. Control boundaries are ink (`#000`, or `#7A7A7A` on black at 4.89). |
| Secondary Text `#555555` | 7.46 | | Kept. On black it becomes `#9A9A9A` (7.46). |

Saturated fills carry black labels; only blue and solid critical carry white. On black, `#141414` and `#1F1F1F` are the
only surface steps. Set `data-surface="exchange"` on a subtree and every component inside re-themes.

Roles: blue acts, orange marks agent activity and opportunities, green and red mean market direction and always come
with an arrow or a word. BOR is ink and KERAK is blue.

## 4. Typography and icons

- **Manrope** for all text, **JetBrains Mono** for every financial figure, **Unbounded** for the brand and public display
  lines only, never inside data. Faces, coverage, patches and licences: [`public/fonts/PROVENANCE.md`](../../web/public/fonts/PROVENANCE.md).
- JetBrains Mono won over IBM Plex Mono on a rendered specimen: taller figures at 12 px, and it is a variable font with no
  Reserved Font Name, so the one missing Uzbek mark could be mapped legally.
- Type roles are tokens: `--tz-type-display|h1|h2|h3|body|caption|table|button|numeric|numeric-lg`.
- **Remix Icon** through `@remixicon/react`, behind `icons/registry.ts`: names say what an icon means here, and `filled`
  switches to the solid form for the selected state. Phosphor is gone. Chosen over Phosphor for its squarer geometry and
  its line and fill pairs. Remix Icon License 1.0 allows use in products and forbids using an icon as a logo, so
  `BrandMark`, `AgentMark` and the product glyphs are drawn by hand. Figma was not used: the icons come from the
  official package.

## 5. Geometry

The mark is an N cut along its diagonal into the side that buys and the side that sells, with an orange node where they
cross. That cut is the system's one idea.

- Corners are nearly square (`--tz-radius-*`). A primary control has its bottom-right corner cut (`--tz-cut`), drawn with
  `corner-shape: bevel`; browsers without it round that corner instead.
- Trade actions cut deeper (`--tz-cut-lg`) and use market colour. Buy and sell meet on a slanted seam.
- Secondary buttons invert under the pointer. Disabled is a dashed outline, so it never reads as a quiet button.
- Tables have a heavy top rule, caption headers and no side borders. Dialogs have a heavy top edge.
- Status tags are solid rectangles with a glyph and a word.
- Densities: comfortable, compact and terminal, all tokens. Agents have three marks: left half on blue, right half on ink,
  and the Steward as the seam in an open frame, with no orange node because it does not trade.

## 6. Responsive behaviour

Breakpoints stay 360, 768, 1024, 1440, 1920. Terminal and cockpit become grids at 1180 px. The terminal then fills the
window with no page scroll; below that its regions switch by tab. Cockpit panels stack with the decision first. Marketplace
moves its panel into a sheet. All controls grow to 44 px on coarse pointers.

## 7. Data contracts

`shared/api/contract/{exchange,brokers,trades}.ts` follow the routes in issue #9 and were checked against a running
backend. Polling: book and tape 2 s, instruments 5 s; a poll with an unchanged `sequence` renders nothing. Nothing ticks
on its own: the mock book moves only when an order is placed, with real price-time matching.

A chart draws candles only when every priced bar has a real open, high and low; otherwise it draws a line and says why.
`model/series.test.ts` covers this. Thin markets get weekly or monthly candles aggregated from the real day bars
(first open, highest high, lowest low, last close, summed volume, volume-weighted VWAP), chosen by how many days in
view actually traded; the viewer can switch to Day, Week or Month.

Registry history (`/marketdata/.../bars`, `/marketdata/flows`) is the organizers' fictitious registry when a backend has
loaded it (`UZEX_DATASET_DIR`). A registry price is a past day's print, so the UI shows its day and never ranks a print
more than 14 days behind the market as a mover or as the cheapest region. The mock adapter is fitted to aggregates of
the same registry (`web/scripts/calibrate-mock.py` writes `registry-calibration.json`: monthly statistics per
instrument and yearly totals per pair of regions, no deal, company or broker); the raw files are never committed.

## 8. Interaction states

Every region has loading, error with retry, empty and permission states. Values marked UNAVAILABLE or UNAUTHORIZED render
no number. Stale data dims. Simulated market data always shows SIMULATED MARKET. Binding actions keep their confirmation
and step-up. Private limits stay out of every view but their owner's.

Forms gave way to controls drawn for the job: the limit price sits on its band, quantity has lot presets and shows its
share of the book, regions are visible chips, the side is a seam, status is a timeline, and a broker is compared, not
picked from a list.

## 9. References

Live capture on 8 Nov worked for chatgpt.com only: the other sites timed out or came back blank in headless Chromium,
and the screenshots mentioned in the brief were not attached. The rows below rest on the 7 Nov audit
([frontend-reference-audit.md](../frontend-reference-audit.md), which inspected Nasdaq, NYSE, Euronext, CME and Nord Pool
live) and on general product knowledge. They were not re-verified against the current sites.

| Source | Adopted | Transformed | Rejected |
|---|---|---|---|
| Exchange sites | Instrument header, ladder, tape, delayed-data labels | Dense tables became one ruled panel | Dark navy, gradient heroes |
| TradingView | Lightweight Charts, crosshair, timeframes | Toolbar reduced to what daily data supports | Its layout and drawing tools |
| Ozon, Uzum | Search first, categories, region filter | Product cards became ruled price lines | Cards, discount badges |
| ChatGPT, Gemini, DeepSeek | One sentence starts the work | The reply is a structured ticket | Chat column, centred composer, giant greeting |

## 10. Known limits

- Market history needs the organisers' dataset: set `UZEX_DATASET_DIR` and reset. Without it the chart shows its empty
  state on a live backend.
- `/operator/*` beyond the overview, settings, notifications and support pages are still unbuilt, so the menus hide them.
- `ru` is translated by hand; `uz-Cyrl` is generated from `uz` by `web/scripts/transliterate-uz.py`, so after any Uzbek
  change run it again. Tests fail on a missing key, a dropped ICU argument, or Latin words left in a Cyrillic catalog.
- Steward signals, benchmark, integrations, value, Data+ and certification screens are being wired by the backend
  session in their own folders.
- Still in the older page composition: the agreement review (a long document with the decision at the end), the
  fulfilment tracker, the opportunities list, "my broker" and the operator overview. The broker desk works but leaves
  much of the page empty with few handoffs.
- `/dev/components` does not show the newest components yet.

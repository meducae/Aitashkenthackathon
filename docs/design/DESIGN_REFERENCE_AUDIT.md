# Design reference audit

Evidence behind the November 2026 redesign of the NEXUS web app, gathered on 8 November 2026 before the design system was
rebuilt. Every number here was read from a source file or from computed styles in a live browser. Where something could
not be inspected, this document says so. The rules that came out of it are in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md); what
changed in the code is in [UI_REDESIGN_AUDIT.md](UI_REDESIGN_AUDIT.md).

## 0. Method and limits

| Source | How it was inspected | Limits |
|---|---|---|
| UZEX brandbook `brendbookforuzex.pdf` (33 pages, CorelDRAW X6, 7 Feb 2013) | Downloaded from the official link on [uzex.uz/Home/CorporateStyle](https://uzex.uz/Home/CorporateStyle). Text extracted and every page rendered with PyMuPDF. Colours read from the PDF's vector fills, not from screenshots. | Written for print (stationery, signage). It names no digital colours beyond the logo's RGB sample and gives no values for the additional colours. |
| Official logo files | The four "Yuklab olish" links on the same page: `logoapproved_1.jpg` (842×595, CMYK), `logoapproved_2.png` (287×69, RGBA), `logoapproved_3.jpg` (595×842, CMYK). The vector logo used by the site itself: `uzex.uz/images/assets/logo.svg` (248×59.553). | The JPEGs are CMYK, so their pixel colours are not usable as screen values. |
| uzex.uz (home page) | Computed styles of every element, counted by frequency, in Chrome at 1509 px. | Covers the site's implementation, not the brand standard. |
| ozon.uz (home page) | Computed styles of the header, search, catalogue button, section panels, product tiles and prices, in the user's Chrome at 1509 px. Also the two screenshots the user attached. | Measured on the home page. A product page and the filter sidebar were not measured. Ozon's face (Ozon Sans VF) is proprietary. |
| market.goinvest.uz | The stock catalogue (`/market/stocks`) and the dashboard, signed in, in the user's Chrome at 1509 px. The chart (`/market/168/graph`) was measured by the audit agent at 1440×900: TradingView widget state, computed styles and canvas pixels. | Only the stock pages. GoInvest branding (yellow, logo) is not used anywhere. |
| NEXUS itself | A three-agent audit: 17 desktop routes, 8 phone routes, the public pages at both sizes, and a code sweep. 12 high, 48 medium and 36 low findings, with file and line. | Run against the build before this redesign. |

## 1. Official UZEX identity, verified from source

### Colours

| Role in the brandbook | Print | Screen (brandbook p.6, sample 2: "для электронной версии") | Status |
|---|---|---|---|
| Green: the "UZ" half of the mark | PANTONE 347 C, C100 M20 Y100 K10 | R0 G135 B79, **#00874F** | Official |
| Blue: the "EX" half of the mark | PANTONE 2945 C, C100 M80 Y0 K20 | R0 G44 B125, **#002C7D** | Official |
| White | | #FFFFFF | Official (p.9, rule 3: blue, green and white are the primary colours) |
| One-colour logo | K-70 and K-100 on white, K-70 and K-90 on dark | | Official |
| Grey (additional colour, p.9 rule 4) | not given | #D9DADA, read from the vector fill of the p.9 panel | Read from the artwork; the brandbook prints no number |
| Light blue (additional colour, p.9 rule 4) | not given | #4F6EB4, the lower page band on every page | Read from the artwork; the brandbook prints no number |
| Green tint | not given | #6EBC84, the upper page band on every page | Read from the artwork |

Brandbook p.6 assigns sample 1 (CMYK) to offset printing and sample 2 (RGB) to the electronic version. Small deviations
need the approval of the methodology department. The CMYK sample renders as #007B38 and #0F377F in the PDF; those are
print values and are not used on screen.

### Rules that constrain a digital product

- p.9, rule 2: "Синий и зеленые цвета в чистом виде никогда не могут использоваться как фон." Pure blue and green are
  never a plain background. A brand-blue header band or a green hero would break it; buttons, marks and thin rules do not.
- p.9, rule 5: white is as important as blue and green, and gives the brand its modern, light character.
- p.7: never stretch the logo, never move the sign against the text, never set the logo on a complex background.
- p.8: the corporate face is Arial (regular and bold, captions in italic), with Corbel and Calibri as alternatives.
  The minimum text size for the internet is 11 pt (about 14.7 px).

### Logo

The logo is a rounded-rectangle mark ("UZ" on green over "EX" on blue, with a white keyline) followed by the wordmark
"UZBEK COMMODITY EXCHANGE". Its first line is set in green and its second in blue. The site's vector file draws exactly
this geometry. Its fills are #023F87 and #008346, a slight drift from the brandbook's electronic values.

### The website versus the brandbook

| | uzex.uz (observed) | Brandbook (standard) |
|---|---|---|
| Text faces | Open Sans (2 548 elements) and Arial (2 604) | Arial; Corbel and Calibri as alternatives |
| Green | #34A946 in the UI (235 text uses, 75 fills), #008346 in the logo | #00874F |
| Blue | #023F87 (66 uses and the logo) | #002C7D |
| Ticker | #008000 up, #FF0000 down | not defined |

The previous NEXUS palette copied the website column. This redesign follows the brandbook column, because the brief
names the corporate style page as the primary source and the brandbook states the electronic values outright.

## 2. Ozon: marketplace patterns (measured)

| Element | Measured |
|---|---|
| Page canvas | #F5F7FA. Sections are white panels with **32 px** corners. The header is white with 32 px bottom corners. |
| Ink | #001A34, a dark navy rather than black. Secondary text is the same navy at 60%. |
| Body text | 14/18 px; section titles 24/30 px, weight 700. |
| Catalogue button | 126×44 px, **12 px** radius, brand fill (#005BFF), white 14 px label, 10/16 px padding. |
| Search | One field 44 px high, **2 px brand border**, 12 px radius; the search button is joined to its right end. Input text 16/24 px. |
| Header actions | Icon above a 12/14 px label, weight 500 ("Войти", "Заказы", "Избранное", "Корзина"). |
| Category row | Under the header: 14/18 px links in 60% ink, each with a small glyph. Location and language sit at the right end ("Ташкент • Укажите адрес"). |
| Product tile | 210×280 image (3:4), **14–16 px** corners on the picture, 5 px gutter. A heart sits top-right (24×24, 8 px radius) and a deal badge bottom-left (24 px high, 8 px radius). |
| Price | **20/24 px, weight 700**: the strongest line of the card. The old price is struck through, followed by a discount percentage. |
| Title | 16/24 px, weight 400, 60% ink, clamped to two lines. Then "N ед осталось" (stock left) and a rating. |
| "Ещё" | A grey pill 32 px high, 12 px radius, on rgba(0,48,120,0.04). |

What it teaches: a single strong search, an obvious catalogue entry, white sections on a cool grey canvas, the picture
first, and the price as the strongest line. A card that sells shows how many units are left.

## 3. Go Invest: financial patterns (measured)

| Element | Measured |
|---|---|
| Face | Inter |
| Page title | 18/28 px, weight 700, #1F1F24 |
| Filter button | White, 1 px #D2D6DB border, **12 px** radius, 38 px high, 14/20 px weight 500 |
| Secondary button | Fill #F6F7FB, 12 px radius, 38 px high |
| Search | 36 px high, 1 px #D0D5DD border, 12 px radius |
| Table frame | **12 px** radius, 1 px #E3E8EF border |
| Table head | 37 px row on #FCFCFD; labels 12/16 px weight 500 in #8F96A8 |
| Rows | 49 px, 1 px #F0F2F5 divider |
| Ticker chip | #F6F7FB, **6 px** radius, 14/20 px weight 700 |
| Company name | 14/20 px #8F96A8 (3.0:1 on white, below AA) |
| Price | 14/20 px weight 500, "3 710.02 uzs" |
| Day change | A % pill: #F6F7FB fill, **8 px** radius, 12/16 px weight 600 |
| Sidebar | Dark graphite, active item 48 px high with 12 px radius in the GoInvest yellow |
| Main panel | White, 12 px corners |

Chart (measured by the audit agent):
- A white card with a 1 px #E5E7EB border and 20 px corners.
- Area series by default: a 2 px line and a fill that fades from 30% to 0%.
- Light #E1E1E1 grid, price scale on the right, a dotted last-price line with a filled label.
- Volume in its own pane at a 2:1 split, with half-transparent up and down colours.
- An OHLC legend overlay, interval chips 32 px high with 8 px radius, a full-screen button, and four period-return tiles (7 days, 1 month, 6 months, year to date).

What it teaches: restraint. One radius family (6 / 8 / 12), grey chips for codes and percentages, hairline tables,
tabular figures, no elevation. The names column fails AA contrast, so that value is not copied.

## 4. Problems in the NEXUS interface before this redesign

| Problem | Evidence |
|---|---|
| Colours came from the website, not the brandbook. | The tokens used #34A946 / #023F87, plus #1D8338, a derived green made to reach AA. |
| The typeface carried no brand meaning. | Inter, the default face of generated interfaces. The brandbook names Arial; no decision for digital was recorded. |
| The official logo was absent. | The header used a hand-drawn "N" mark and the word NEXUS. |
| The shell was a generic dashboard. | A floating dark sidebar, a white sheet inside the canvas, and bordered panels inside the sheet: three nested containers before any content. The large dark surface had no basis in the brandbook. |
| Dark panels were scattered through light pages. | Thirteen `data-surface="exchange"` subtrees (terminal, cockpit, ticket asides, hero). The audit found white-on-white selected chips and navy strokes at 1.6:1 inside them. |
| Marketplace discovery was thin. | No header search, no price filter, no availability filter, no sorting, no active-filter chips, no product page. Cards lacked min. lot, supply, trading state and seller count. |
| The phone catalogue was one card per row. | 31 cards made a 15 100 px page. |
| The agent dock covered content. | KUBI stood 148 px above a 171 px composer. The purchase panel's main button, table columns and headings sat under it (audit, high). |
| Text leaked through untranslated. | 'SIMULATED MARKET' in English capitals, raw codes (CLASS_3, enums), English captions on the Uzbek value page, uppercase strings in the message files. |
| Geometry was inconsistent. | Square corners, chamfers and an octagon marker were left over from the previous language. Radii 6/8/10/12/16/20 had no component mapping. |
| Overflow and layout bugs. | The home market board clipped names to 31 px, the stage rail overflowed phones by 55 px, value cards overflowed phones, and the terminal had about 800 px of empty scroll. |

The full list is in the audit report the three agents returned (96 findings). The fixes are recorded in
[UI_REDESIGN_AUDIT.md](UI_REDESIGN_AUDIT.md).

## 5. Decisions

| Decision | Reason | Reference |
|---|---|---|
| Brand blue #002C7D leads: primary buttons, links, focus, selection, the catalogue button and the search. | The brandbook's electronic blue. White on it is 12.7:1. | Brandbook p.6, p.9 |
| Brand green #00874F buys: product-card actions, buy fills, rising prices. | The brandbook's electronic green. White on it is 4.59:1, so the derived #1D8338 is no longer needed. | Brandbook p.6 |
| No blue or green background areas. Light canvas #F4F6F9, white panels. | Rules 2 and 5 of p.9. The brief also asks for a light interface. | Brandbook p.9; Ozon #F5F7FA canvas |
| A proposed semantic layer (ink #0F1A2E, secondary #5B6577, borders, status red #C8102E, amber #9A5200). | The brandbook defines none of these. Each is derived from the brand blue or chosen for AA contrast, and marked "proposed". | DESIGN_SYSTEM.md |
| The official logo in the header, with "NEXUS" as a separate product label behind a hairline. | The brand must be recognisable. The logo is used as drawn (site SVG geometry) in the brandbook's electronic colours, never altered or crowded. | uzex.uz logo.svg; brandbook p.6–7 |
| Onest for all text; Arial as the metric-matched fallback. | Coverage was measured with fontTools. Onest is the only OFL candidate with Uzbek Latin ʻ ʼ, Uzbek Cyrillic Ў Қ Ғ Ҳ, Russian and `tnum`; Manrope lacks ʻ ʼ Қ Ғ Ҳ, Golos Text lacks U+02BB. Arial is the brand face but cannot be self-hosted, so it is the fallback. | public/fonts/PROVENANCE.md; brandbook p.8 |
| Radii 6 / 8 / 12 / 16 / 24, each mapped to components. | 6, 8 and 12 match Go Invest's codes, pills, buttons and frames. 16 matches Ozon's pictures. 24 is Ozon's 32 px panel brought down so tables nest inside. | Sections 2 and 3 |
| Header: logo, catalogue, one search, account; then a section row. | Ozon's order, which buyers already know. It replaces the dark sidebar and removes a nesting level. | Section 2 |
| Product cards show the price first, then product, region, standard, supply, min. lot, sellers and delivery, and one green action. | Ozon's proportions with exchange facts in place of ratings. Nothing that is not in the API. | Section 2 |
| Tables and the terminal follow Go Invest's table and chart. | Financial density without elevation, with tabular figures. | Section 3 |
| Commodity pictures are labelled illustrations, not lot photographs. | The renders were generated (Google Flow). Showing them as inventory would mislead, so the product page says what they are. | Brief, product cards |
| Icons: the Iconsax set exported from the user's Figma file "7000 FREE UI ICONS" stays. | It was exported through the Figma plugin API from that file. It is one coherent family (1.5 stroke, round caps, linear and bold pairs). | DESIGN_SYSTEM.md, icons |

# NEXUS design system

The rules every NEXUS screen follows since the redesign of 8 November 2026. The evidence and reasoning behind each rule
are in [DESIGN_REFERENCE_AUDIT.md](DESIGN_REFERENCE_AUDIT.md). The values live in one file,
[`web/src/shared/design-system/tokens.css`](../web/src/shared/design-system/tokens.css). Components read tokens and never
hold raw colours, sizes or durations.

## 1. Principles

1. **UZEX first.** Brand values come from the official brandbook and nowhere else. Anything the brandbook does not
   define is marked "proposed" and is derived from the brand colours.
2. **Light and flat.** White panels on a cool grey canvas. Layers are separated by colour and hairlines. There are no
   shadows, glows, blur or decorative gradients.
3. **One geometry.** Five radii, each mapped to components. 44 px controls.
4. **The data leads.** Prices are the strongest line, figures are tabular, and nothing is shown that the API does not
   send.
5. **A marketplace and a trading desk in one system.** The catalogue is easy to read; the terminal and tables are dense
   and precise. Both share the tokens.

## 2. Colour

### Brand (official, verified)

| Token | Value | Source |
|---|---|---|
| `--tz-brand-blue` | #002C7D | Brandbook p.6, RGB 0/44/125 (PANTONE 2945 C) |
| `--tz-brand-green` | #00874F | Brandbook p.6, RGB 0/135/79 (PANTONE 347 C) |
| `--tz-brand-white` | #FFFFFF | Brandbook p.9: blue, green and white are primary |
| `--tz-brand-grey` | #D9DADA | Brandbook p.9 panel; read from the vector fill |
| `--tz-brand-blue-tint`, `--tz-brand-green-tint` | #4F6EB4, #6EBC84 | Brandbook page bands; read from the vector fills |

### Semantic (the roles the interface asks for)

| Token | Value | Status | Contrast |
|---|---|---|---|
| `--tz-brand-primary` | brand blue | official | white on it 12.7:1 |
| `--tz-brand-secondary` | brand green | official | white on it 4.59:1 |
| `--tz-brand-hover` / `--tz-brand-pressed` | #00236A / #001B52 | proposed | |
| `--tz-brand-subtle` | #EBEFF7 | proposed (blue at 8%) | blue on it 11.2:1 |
| `--tz-surface-primary` | #FFFFFF | official white | |
| `--tz-surface-secondary` | #F4F6F9 | proposed (page canvas) | |
| `--tz-surface-elevated` | #FFFFFF with a border | proposed | |
| `--tz-text-primary` | #0F1A2E | proposed (ink tinted toward the brand blue) | 17.6:1 |
| `--tz-text-secondary` | #5B6577 | proposed | 5.88:1 on white, 5.42:1 on canvas |
| `--tz-border-default` / `--tz-border-strong` | #E4E7EC / #C9CED6 | proposed | |
| `--tz-status-positive` | #00774A | proposed (brand green one step darker, for text) | 5.61:1 |
| `--tz-status-negative` | #C8102E | proposed (exchange red) | 5.88:1 |
| `--tz-status-warning` | #9A5200 | proposed | 5.87:1 |
| `--tz-status-neutral` | #5B6577 | proposed | 5.88:1 |

### Use

- **The brand blue leads.** It is used for primary buttons, links, focus, the selected state of chips, tabs and rows,
  the catalogue button, the search, and agent marks.
- **The brand green buys.** It is used for the commercial action on product cards and the product page, buy (KERAK)
  fills, and rising prices in charts. Text uses `--tz-status-positive` so it stays readable on tints.
- **Red sells or falls.** It is used for sell (BOR) fills, falling prices, and critical states.
- **No blue or green background areas.** Brandbook p.9, rule 2: no headers, heroes or sidebars in a brand colour.
  The only exception is the brand stripe, `--tz-gradient-brand`: a flat green-over-blue band, at most 4 px thick, used
  on tickets.
- **Status is never colour alone.** It always comes with an icon and a word.
- **The terminal keeps the same light surfaces.** The dark `[data-surface='exchange']` subtree remains in `tokens.css`
  for a future night mode, but no screen uses it.

## 3. Typography

The face is **Onest** (OFL, variable 100–900, self-hosted), with **Arial**, the brandbook's corporate face, as the
metric-matched fallback. Onest was chosen by measured coverage: it is the only OFL candidate with Uzbek Latin ʻ ʼ, Uzbek
Cyrillic Ў Қ Ғ Ҳ, Russian and `tnum` ([PROVENANCE.md](../web/public/fonts/PROVENANCE.md)). JetBrains Mono appears only
for hashes and identifiers. Tabular digits are on for the whole page (`font-variant-numeric: tabular-nums`).

| Role | Token | Size / line / weight | Used for |
|---|---|---|---|
| Display | `--tz-type-display` | 40/44, 700 | Public hero only |
| Page heading | `--tz-type-h1` | 28/34, 700 (32 on desktop where the page leads) | The single h1 |
| Section heading | `--tz-type-h2` | 20/26, 700 | Panel titles |
| Panel title | `--tz-type-h3` | 16/22, 600 | Card and group titles |
| Navigation | `--tz-type-nav` | 14/20, 500 | Section row, tabs |
| Product title | `--tz-type-product` | 15/20, 500 | Card titles |
| Category label | `--tz-type-category` | 13/17, 500 | Category tiles, eyebrows |
| Price | `--tz-type-price` | 20/24, 700, tabular | Card prices (Ozon's measured size) |
| Large figure | `--tz-type-numeric-lg` | 32/35, 700 | Product price, KPIs |
| Statistic | `--tz-type-stat` | 24/28, 700 | Stat tiles |
| Table | `--tz-type-table` | 14/20, 500 | Cells (Go Invest's measured size) |
| Table head | `--tz-type-table-head` | 12/16, 500, secondary ink | Column heads |
| Button | `--tz-type-button` | 14/20, 600 | All buttons |
| Caption | `--tz-type-caption` | 13/18, 400 | Metadata, notes |
| Label | `--tz-type-label` | 12/16, 500 | Badges, tags |

Rules:
- No uppercase labels and no caps letter-spacing.
- No text under 12 px. Body text is at least 14 px (the brandbook's web minimum is 11 pt).
- Prices print with their unit ("905 029 soʻm/t").

## 4. Geometry

| Radius | Value | Components |
|---|---|---|
| `--tz-radius-xs` | 6 | Code and ticker chips, standard tags |
| `--tz-radius-sm` (`-tag`) | 8 | Badges, % pills, 32 px buttons, region chips, tooltips |
| `--tz-radius-md` (`-button`, `-input`, `-search`, `-chip`, `-popover`) | 12 | Buttons, fields, search, filter chips, menus, table frames |
| `--tz-radius-lg` (`-card`, `-widget`) | 16 | Product cards and their pictures, category tiles, market widgets |
| `--tz-radius-xl` (`-panel`, `-dialog`) | 24 | Section panels, dialogs, drawers, the product gallery |
| `--tz-radius-composer` | 28 | The agent composer only: a pill |
| `--tz-radius-none` | 0 | Deliberately square: flat sections, frameless stacked rows |
| `--tz-radius-round` (`-pill`) | 999 | Circles and pills: switch thumbs, step dots, avatars, round icons |

- Borders are 1 px. Controls use `--tz-border-strong`, dividers `--tz-border-default`, and table rows
  `--tz-color-border-subtle`.
- There is no elevation. A floating element (dock, menu, suggestions) gets a strong hairline instead of a shadow.
- Controls are 44 px high (the header, cards, filters). Compact controls are 36 px, and grow back to 44 px on coarse
  pointers.

## 5. Space and grid

- 4 px base: `--tz-space-1` … `--tz-space-20`.
- The gutter is 16 px on phones, 24 px from 768 px and 32 px from 1440 px. The shell's content is at most 1440 px
  (`--tz-content-max`); reading pages are at most 960 px.
- Catalogue: 2 columns on a phone (Ozon), then `repeat(auto-fill, minmax(13.5rem, 1fr))`. From 1024 px a 16.5rem filter
  panel sits beside the results.
- Product page: gallery and summary at 5:6 from 1024 px, then full-width panels, then terms and specification in two
  columns.

## 6. Icons

- **Source.** 113 icons from the Figma Community file "7000 FREE UI ICONS" (Iconsax style). They were exported with
  the Figma plugin API from the file the user connected (linear style by default, bold for the selected state) into
  [`icons/iconsax.tsx`](../web/src/shared/design-system/icons/iconsax.tsx). The file is published under the Figma
  Community licence; the glyph style is Iconsax by Vuesax. No icon package is installed.
- **Style.** A 24-unit grid, 1.5 stroke, round caps and joins, `currentColor`. Sizes are 12, 14, 16, 20, 24, 32 and 40.
- **Product glyphs.** `bor`, `kerak`, `vakil`, `vakolat`, `guard` and `tarozi` are drawn in-house on the same grid
  (`product-glyphs.tsx`) because no library has them.
- **Accessibility.** Icon-only controls carry an `aria-label`. Decorative icons are `aria-hidden`.

| Meaning | Icon |
|---|---|
| Exchange trading | `trade`, `chart`, `exchange` |
| Commodities | `box2`, `package`; on cards and tiles, the commodity render |
| Construction materials | `building` (cement uses its render) |
| Agriculture | the wheat and flour renders; the set has no wheat glyph |
| Logistics | `truck`, `route`, `warehouse` |
| Analytics | `chart-bars`, `graph`, `diagram` |
| Brokers | `team` |
| Sellers | `store` |
| Orders | `receipt` |
| Filters | `sliders`, `filter` |
| Search | `search` |
| Location | `location`, `map-pin` |
| Price history | `history`, `chart2` |
| Contracts | `document`, `signature` |
| Petroleum, metals | Not traded in the NEXUS catalogue yet, so no category is shown for them and no icon is shipped. |

## 7. Imagery

- **Commodity pictures.** 3D renders generated in Google Flow (Nano Banana Pro), one per commodity. They sit on flat
  tinted tiles (`--tz-tile-*`) with `mix-blend-mode: multiply`. They are category illustrations: the product page says
  so beside the picture, and no card presents one as a photograph of a lot.
- **Section illustrations.** Pools, brokers, steward, integrations, value and the empty state. Each is decorative,
  `alt=""`, and shown only from 768 px.
- **The logo.** The official UZEX logo (`public/brand/uzex-logo.svg`, geometry from uzex.uz, brandbook electronic
  colours) is shown unaltered, at least 32 px high. "NEXUS" stands beside it as a product name, behind a hairline,
  never inside the lockup.

## 8. Components

- **Header.**
  - Logo, the catalogue button (brand blue, 44 px, 12 px corners), one search, then help, language and account.
  - The search is a combobox with suggestions from the catalogue API: products by name, grade or standard, and regions.
  - The header is sticky under the environment band.
- **Section row.**
  - Every experience with its glyph. The current one is in the brand blue with a 2 px rule underneath.
  - The delivery region picker and the environment chip sit at the right.
  - Phones use the bottom bar instead.
- **Sub-section tabs.** Bordered 36 px chips at the top of the page. The current tab is filled brand blue.
- **Buttons.**
  - Primary: brand blue.
  - Commercial: brand green (Buy).
  - Secondary: white with the strong border.
  - Tertiary: text in the brand blue.
  - Disabled: the sunken grey with secondary ink.
- **Fields.** 44 px, 12 px corners, strong border, brand-blue border on focus.
- **Filter chips.**
  - Active filters appear above the results as brand-subtle chips, each with a close glyph.
  - "Hammasini tozalash" clears them all.
  - Every filter is also in the URL.
- **Product card.** In this order:
  - the picture tile, with the trading state at top-left and "Eng arzon" at bottom-left;
  - the price per unit with its change;
  - the product;
  - region and standard;
  - supply, min. lot, sellers and delivery;
  - one green action;
  - the title, which links to the product page.
- **Tables (Go Invest).**
  - A 12 px frame with a hairline.
  - Head row on the sunken grey at 12/16 px.
  - 48 px rows with faint dividers, figures right-aligned.
  - Codes in 6 px chips.
  - The current row on brand-subtle.
  - On phones the frame scrolls sideways inside the panel.
- **Panels.** White, 24 px corners, 20–24 px padding, an h2 at the top.
- **Dialogs and drawers.** A white sheet with 24 px corners over a navy scrim. Confirmations carry a round emblem.
- **States.** Every region has loading (skeletons the size of the content), error with retry, empty with one real
  action, and permission states.
- **Agent dock.**
  - A floating pill (`--tz-radius-composer`) with KUBI on its top edge.
  - It stays one line until the text field is focused.
  - The move handle drags it, or a press steps it home, right, then left.
  - The fold button turns it into KUBI in a round button at the corner.
  - Its place and folded state are remembered per viewer.

## 9. Responsive behaviour

The design is checked at 1440, 1280, 768, 390 and 360 px.

| Width | Behaviour |
|---|---|
| < 768 | Compact header (mark, search, language, account), no section row, bottom bar, 2-column catalogue, filters in a drawer, product tables scroll sideways. |
| 768–1023 | Catalogue button (icon only), section row, filters still in a drawer. |
| ≥ 1024 | Full logo, catalogue label, filter panel beside the results, KUBI at full size. |
| ≥ 1280 | Header labels for help and account. |

## 10. Motion and accessibility

- **Motion.** Durations are 100, 160 and 240 ms, used only for hover, state and process. Reduced motion (OS setting or
  the user's preference) sets them to zero.
- **Contrast.** WCAG 2.2 AA throughout. The e2e suite runs axe on every journey.
- **Focus.** A 2 px brand-blue outline with a 2 px offset.
- **Touch.** Targets are at least 44 px on coarse pointers.
- **Keyboard.**
  - Every control is reachable.
  - The search follows the ARIA combobox pattern with a listbox.
  - Menus close on Esc and return focus.
  - Dragging always has a single-pointer alternative (WCAG 2.5.7).

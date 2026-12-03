# NEXUS design system

The rules every NEXUS screen follows since the redesign of 8 November 2026. The evidence and reasoning behind each rule
are in [DESIGN_REFERENCE_AUDIT.md](DESIGN_REFERENCE_AUDIT.md). The values live in one file,
[`web/src/design-system/tokens.css`](../../web/src/design-system/tokens.css). Components read tokens and never hold raw
colours, sizes or durations.

**Directive 08 (2026-12-02) retunes the values; section 0 below supersedes sections 2 and 4 where they disagree.** The
`--tz-*` names are unchanged (README decisions 27–29, 36).

## 0. Directive 08 retune

### Palette source

The palette is derived from the FairTech hackathon site, inspected live: **https://hackaton.fairtech.uz/** (HTTP 200,
title "AI Competition & Consumer Protection Challenge 2026 — Respublika Hakatoni", face Montserrat), light theme
retrieved **2026-12-02T15:56:20Z** and again 20:18:42Z, dark theme **2026-12-02T20:18:30Z**. The site is a small SPA
shell; it sets `html[data-theme]` from `prefers-color-scheme` (stored as `acc-theme`), so with no preference it opens
**dark**. It declares no CSS custom properties; its colours were read as computed styles in Chrome (Playwright,
`colorScheme` dark, light and no-preference) from text, backgrounds, borders and gradients, weighted by text length and
area. It is a source of tone, not a template: no layout, imagery or type is copied. The organiser's announcement is on
raqobat.gov.uz; the product is not presented as theirs.

The workspace uses the light theme's values for the analytical canvas (directive 08: clean light surfaces) and the
dark theme's values for the navy shell.

**Decision 56 (2026-12-03).** The user's order: shapes and corner radii from UZEX-final (the team's earlier project,
`~/Desktop/UZEX-final/web/src/shared/design-system/tokens.css`, read only), learn its colours, no excess text or
shapes. Taken from it: the radius scale (6 tags, 8 badges and tooltips, 12 controls and popovers, 16 cards, 24 panels
and dialogs, 28 the composer), now used in the workspace too; the neutral system (grey hairlines #E4E7EC and #EEF0F3,
ink #0F1A2E, secondary text #5B6577, ink-2 #344054, canvas #F4F6F9, sunken #F6F7FB, hovers, scrim); caution #9A5200
with its soft #FFF4E5 and amber fill #F2A531; the success and rise softs #EBF5F0; AI and info marked in the primary.
Not taken: its brand blue #002C7D and CTA green #00874F, which are the UZEX brandbook colours (`--tz-ref-uzex-*`); the
product never reads as UZEX, so the primary stays the cobalt (decision 39) and the call to action is the primary. Its
control edge #C9CED6 (1.58:1) is darkened to #7D8696 (3.67:1) for WCAG 1.4.11. tokens.test.ts asserts the scale, the
absence of workspace radius overrides and that no identity role resolves to a UZEX brandbook colour.

| Site colour (computed) | Where the site uses it | Token it informs |
|---|---|---|
| #05152B rgb(5,21,43) | dark: page | (reference; the rail uses the panel fill) |
| #081E3A rgb(8,30,58) | dark: panels | `--tz-brand-navy-deep`, `--tz-shell-bg` |
| #11315A → #091F3C | dark: surface gradient | `--tz-shell-hover` (its start) |
| #EEF5FF / #AEC6E6 rgb(174,198,230) | dark: text / secondary text | `--tz-shell-text-2`, `--tz-color-on-inverse-2` |
| #A3CBFF rgb(163,203,255) | dark: accent text | `--tz-shell-accent` |
| #274975 rgb(39,73,117) | dark: hairlines | `--tz-shell-rule` |
| #93C2FF → #A2CAFF → #F6C6A4 | dark: highlight gradient | not used (decorative) |
| #122C4D rgb(18,44,77) | page ink | `--tz-brand-navy`, `--tz-text-primary` |
| #4B6586 rgb(75,101,134) | secondary text | `--tz-text-secondary` |
| #1D3F6B rgb(29,63,107) | deep headings | `--tz-brand-blue-deep` |
| #1F63B8 rgb(31,99,184) | accent text | `--tz-brand-blue-text`, `--tz-color-info` |
| #1F4FD0 → #005CA9 | primary gradient | `--tz-brand-blue` (cobalt), `--tz-brand-blue-institutional` |
| #A9541F rgb(169,84,31) | highlight | `--tz-brand-copper`, caution only |
| #F6FAFF, #F1F6FC | page and alternate bands | `--tz-surface-secondary` (canvas), `--tz-color-surface-sunken` |
| #D6E3F3 | hairlines | `--tz-border-default` |

### Tokens and contrast (WCAG 2.2 relative luminance)

| Token | Value | Basis | Contrast |
|---|---|---|---|
| `--tz-text-primary` | #0F1A2E | UZEX-final | 17.39:1 on white, 16.06:1 on the canvas, 15.59:1 on the simulation tint |
| `--tz-color-ink-2` | #344054 | UZEX-final | 10.46:1 on white |
| `--tz-text-secondary` (`--tz-color-ink-3`) | #5B6577 | UZEX-final | 5.88:1 on white, 5.43:1 on the canvas, 5.49:1 sunken, 5.27:1 on the simulation tint |
| `--tz-brand-primary` (`--tz-brand-blue`) | #1F4FD0 | site | white on it 6.80:1; on white 6.80:1, on the canvas 6.28:1 |
| `--tz-brand-hover` / `--tz-brand-pressed` | #1A43B3 / #163A9C | derived | white on them 8.41:1 / 9.91:1 |
| `--tz-brand-subtle` (`--tz-color-primary-soft`) | #EAF0FC | derived | the primary on it 5.95:1 |
| `--tz-brand-secondary` | #005CA9 | site | white on it 6.77:1 |
| `--tz-color-info` (the primary) | #1F4FD0 | decision 56 | 6.80:1 on white, 5.95:1 on its soft |
| `--tz-color-ai` (the primary) | #1F4FD0 | decision 56 | 6.80:1 on white, 5.95:1 on `--tz-color-ai-soft` (the subtle #EAF0FC) |
| `--tz-color-warning` | #9A5200 | UZEX-final | 5.86:1 on white, 5.40:1 on `--tz-color-warning-soft` #FFF4E5 |
| `--tz-color-warning-fill` | #F2A531 | UZEX-final | chart bands and dots only, never text |
| `--tz-color-critical` (`--tz-status-negative`) | #C8102E | kept | 5.88:1 on white, 5.18:1 on its soft #FCEDEF |
| `--tz-status-positive` | #00774A | kept | 5.62:1 on white, 5.04:1 on its soft #EBF5F0 |
| `--tz-surface-secondary` (canvas) | #F4F6F9 | UZEX-final | |
| `--tz-color-surface-sunken` | #F6F7FB | UZEX-final | |
| `--tz-border-default` | #E4E7EC | UZEX-final | hairlines (non-text, decorative) |
| `--tz-border-strong` | #7D8696 | derived (UZEX-final grey, darkened) | 3.67:1 on white, 3.39:1 on the canvas, 3.43:1 sunken (WCAG 1.4.11 for control edges); hover #5B6577 |
| `--tz-color-sim-surface` / `-border` / `-text` | #F4F1FB / #CFC4EA / #5B3FA0 | derived | label 7.07:1 and ink 12.61:1 on the tint |
| `--tz-chart-sim` | #6E4FC4 | derived | 5.87:1 on white; simulated series, always dashed |
| `--tz-shell-bg` (`--tz-brand-navy-deep`) | #081E3A | site, dark | white on it 16.70:1, `--tz-shell-text-2` #AEC6E6 9.56:1, `--tz-shell-accent` #A3CBFF 9.98:1 |
| `--tz-shell-hover` / `--tz-shell-active` | #11315A / #1B3D6B | site, dark / derived | white 13.04:1 / 10.90:1; secondary 7.46:1 / 6.24:1 |

Roles (decision 29, retuned by 56): red marks genuine alerts only; amber caution and unresolved states; blue the
action, selection, active analysis and the analyst; violet only simulation output; green rises and supporting evidence.
The call to action is the primary blue (it was the UZEX green). The UZEX brandbook colours stay in `tokens.css` as
`--tz-ref-uzex-*` reference values; `--tz-brand-green` remains for the rising chart line.

### Workspace geometry and surfaces

- Radii (decision 56, superseding decision 28's flattening): the workspace uses the same scale as the rest of the
  product, learned from UZEX-final: 6 px tags, 8 px badges and tooltips, 12 px buttons, fields, popovers and table
  frames, 16 px cards, 24 px panels, dialogs and sheets, 28 px the composer. Circles keep `--tz-radius-round`.
- Four flat panel levels, by fill and rule, never shadow (`--tz-panel-*`): **primary** (the dominant analysis, white),
  **secondary** (supporting, #FBFDFF on a subtle hairline), **utility** (filters, toolbars, strips: the sunken fill, no
  frame) and **inspector** (evidence beside the analysis: white with a 2 px navy top rule).
- Simulation output sits on the violet simulation surface with a visible "Simulyatsiya" tag (`<Panel simulated>`), and
  simulated chart series (`role: 'scenario'`) draw dashed in `--tz-chart-sim`.
- Demo data (decision 53): where a feature has no real data it runs on a labelled synthetic demo dataset through the
  same services, marked by one small neutral badge, "Namuna maʼlumot" with a flask glyph (`<DemoBadge>` in
  components; `<Panel demo>` puts it in a panel head, `<Kpi demo>` under a figure). It sits beside the data class
  badge, never replaces it, and a panel shows real or demo data, never both.
- Less text (decision 56): a page header has its title and one short description line; longer copy goes behind the
  header's "Batafsil" toggle (`PageHeader details`), never as a paragraph under the heading. The rail shows section
  names only, no status tags.
- Chart axes: every x axis thins its labels to the chart's width, about one date per 88 px (`charts/axisLabels.ts`;
  `Chart` passes its size to the option builder), keeps edge dates inside the plot and hides any label that would
  still collide; time axes carry no axis name.
- The shell: a deep navy rail (`--tz-shell-*`) beside the light canvas; a 48 px top bar (`--tz-ws-topbar-height`). The
  phone drawer uses the same navy and the same navigation.
- The rail is a line instrument (decision 58): each workflow group of `nav.ts` is a 1 px spine (`--tz-shell-rule`) on
  one x, with a 4 px tick per destination and its name in mono capitals; the current destination carries one accent
  marker on the spine (2 × 16 px plus its tick) that travels between destinations (Motion shared layout, `control`
  timing); a page inside a section adds a branch tick and `aria-current="true"` (the section's own page is
  `aria-current="page"`). No pills, fills, glows or magnification: hover brightens the name and lengthens the tick.
  It folds from 15rem to 3.5rem on its icon axis (`panel` timing; labels clipped and faded, names in tooltips on
  hover and keyboard focus), and the choice is kept (`xray.rail.collapsed`). On simulated markets the group's spine is
  dashed and says «Simulyatsiya — kuzatuv emas» («SIM» folded): shape and text, never colour alone (decision 59).

### Type for analysis

`--tz-type-headline` (28/32, 600) for a screen's key headline or figure, `--tz-type-kpi` (24/26, 600, tabular) for KPI
values, `--tz-type-kpi-label` (12, 500), `--tz-type-panel-title` (14, 600) and `--tz-type-meta` (12, 400) for as-of
dates, sources and counts. Tabular figures are set on the whole workspace surface, dialogs and toasts included.

### Layout primitives (`web/src/design-system/layout`)

| Primitive | Use |
|---|---|
| `PageGrid` + `Region span rows fill` | 12 columns from 1024 px (6 from 768, 1 below). Unequal spans (8 + 4, 9 + 3, 7 + 5) give each screen one dominant region; heights follow content. |
| `Panel level title meta actions footer flush simulated demo` | The dense panel: a 44 px head, a hairline, the content; `flush` for edge-to-edge tables and charts; `demo` adds the demo badge. |
| `KpiStrip` + `Kpi` | Key figures in one hairline strip: label, value with unit, a worded trend with an arrow, a meta line; `loading` and `unavailable` states, never an invented value; `alert` adds a red leading rule; `demo` adds the demo badge. |
| `WithInspector` + `Inspector` | The evidence inspector beside the analysis from 1280 px (sticky, its own scroll), after it below that. |
| `Drawer` | Detail on demand: a side sheet, a bottom sheet under 768 px (re-exported from components). |

## 1. Principles

1. **A recorded palette.** Since directive 08 the values come from the FairTech site as inspected live (§0), and
   nowhere else; every derived value says so. The UZEX brandbook colours remain as reference values only.
2. **Light and flat.** White panels on a cool grey canvas. Layers are separated by colour and hairlines. There are no
   shadows, glows, blur or decorative gradients.
3. **One geometry per surface.** The workspace uses 6/8/12 px (§0); the public pages keep the radii in §4. 44 px
   controls, 36 px in compact density.
4. **The data leads.** Prices are the strongest line, figures are tabular, and nothing is shown that the API does not
   send.
5. **A marketplace and a trading desk in one system.** The catalogue is easy to read; the terminal and tables are dense
   and precise. Both share the tokens.

## 2. Colour (before directive 08: superseded by §0, kept as the record of the UZEX-brandbook values)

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

## 4. Geometry (public pages; the workspace uses §0)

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

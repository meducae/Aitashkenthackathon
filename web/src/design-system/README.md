# Design kit (from UZEX-final)

Copied on 2026-12-02 from `UZEX-final/web/src/shared/design-system` and `UZEX-final/web/public/fonts`.
The rules behind these values are in [docs/design/DESIGN_SYSTEM.md](../../../docs/design/DESIGN_SYSTEM.md).
Browse everything on the `/dizayn` page of the dev server.

| File | What it is |
|---|---|
| `tokens.css` | All `--tz-*` variables: colour, type, radius, space, motion. Imported globally in `main.tsx`; names do not clash with the intro's own variables in `index.css`. |
| `fonts.css` | `@font-face` for Onest (interface text, covers Uzbek ʻ ʼ and Cyrillic Ў Қ Ғ Ҳ) and JetBrains Mono, served from `public/fonts` (licences there). |
| `cx.ts` | Joins CSS-module class names. |
| `icons/Icon.tsx` | `<Icon name="chart" size={20} filled? label?>`, the 111 Iconsax-style glyphs in `iconsax.tsx` (24 grid, 1.5 stroke, `currentColor`). |
| `icons/ProductIcon.tsx` | UZEX product glyphs (`bor`, `kerak`, `vakil`, `vakolat`, `guard`, `tarozi`). |
| `icons/statusIcons.ts` | One icon per status tone, so status is never colour alone. |

Notes:
- The **brand layer** in `tokens.css` (`--tz-brand-blue`, `--tz-brand-green`, ...) is the UZEX brandbook palette.
  If this product gets its own palette, change only that layer; the semantic and component layers follow.
- Not copied: UZEX components built on react-aria-components, `base.css` (global resets that would restyle the dark
  intro page), and the UZEX logo (`BrandMark`): it is UZEX's mark, not this product's.
- The intro page keeps its own dark theme and IBM Plex fonts (`index.css`); the kit is light and is meant for the
  application screens.

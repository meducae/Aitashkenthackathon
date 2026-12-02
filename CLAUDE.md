# COMPETITION-XRAYAI

Team project for the **AI Digital for Markets** hackathon. Product working title: *Narxlar skriningi* (AI-11 task:
price screening and competition analysis). Site copy is Uzbek Latin.

## Layout

| Path | What |
|---|---|
| `web/` | Vite 8 + React 19 + TypeScript site. Started from `~/Desktop/IntroGerib` (the State Emblem WebGL intro). |
| `web/src/intro/` | The 7.4 s intro: `timeline.ts` is the single timeline, `engine/` is the lazy three.js chunk. Behaviour and URL overrides: `web/README.md`. |
| `web/src/content.ts` | All site copy and `PRODUCT_NAME`. |
| `web/src/design-system/` | Tokens, fonts and icons from `~/Desktop/UZEX-final` (see its README). Browse at `/dizayn`. |
| `docs/design/` | Design rules and reference screenshots from UZEX-final. |

## Commands (run in `web/`)

```sh
npm run dev        # http://localhost:5173  (?intro=replay to see the intro again)
npm run typecheck
npm run lint
npm test           # vitest
npm run build
```

## Rules

- New UI uses the `--tz-*` tokens and `<Icon>`; no raw colours or icon packages. Rules: `docs/design/DESIGN_SYSTEM.md`.
- The intro keeps its own dark theme in `index.css`; change it through `timeline.ts` and keep its tests green.
- The State Emblem may be displayed only as national context; confirm permission before public deployment
  (`web/assets-src/emblem/SOURCE.md`). The footer disclaimer stays.
- Do not present the product as a UZEX or state service.

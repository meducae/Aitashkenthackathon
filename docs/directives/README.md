# Product directives

The user's requirements, saved verbatim on 2026-12-02. Read them in order, then the decisions below, which
override the directive text where the two conflict.

| File | What it covers |
|---|---|
| `01-master-directive.md` | The whole platform: data, analytics, backend, security, frontend areas, verification. |
| `02-motion-and-generative-analytics.md` | Motion system, landing page, dashboard motion, generative analytics UI. |
| `03-claude-ai-market-analyst.md` | The standalone Claude-powered AI Market Analyst (`/ai-analyst`). |

## User decisions that override the directives

1. **Intro: the IntroGerib animation, unchanged.** `web/src/intro`, `web/public/emblem`, `web/assets-src` and
   `web/scripts` are the team's own finished work (byte-identical to `~/Desktop/IntroGerib`). The parts of 01
   (`<signature_intro>`) and 02 (section 1: coin.flip, ASCII renderer) that ask to build or reinterpret an intro are
   already met by it and are **not** to be implemented again. Allowed: integration around it (hero copy in
   `content.ts`, routes into the product, header and footer). Its tests stay green.
2. **Design after the intro: learned from UZEX-final.** Rules, real component code and screenshots in
   `~/Desktop/UZEX-final` (read-only; copies in `docs/design/`). Icons from `web/src/design-system/icons`, more from
   UZEX-final if needed, no icon packages. No UZEX logo and no UZEX or state identity.
3. **Radii.** The operational workspace (dashboard, AI Analyst) uses compact radii through the token system under
   `data-density="compact"` (controls and analytical surfaces 4–8 px, dialogs at most 12 px). Public pages keep the
   comfortable radii.
4. **Git.** Work integrates on `platform/v1`. Nothing is pushed to GitHub and nothing merges into `main` without
   the user's OK.

## Library decisions (from evaluating the references in 02)

| Responsibility | Choice | Not used, and why |
|---|---|---|
| Analytical charts | Apache ECharts (Apache-2.0), modular imports, one `<Chart>` wrapper themed from `--tz-*` | A second chart library |
| UI motion | `motion` (motion.dev, MIT): layout, panels, tabs, dialogs, sliding numbers | GSAP: the only cinematic timeline is the intro, which has its own engine |
| Generative UI | Own typed, versioned block protocol and component registry | a2ui and AI SDK Elements as code (other protocol, Tailwind and AI SDK); their interaction patterns are fine |
| Streaming text | Structured blocks rendered as text | streamdown (responses are not free markdown) |
| Reveals | Motion or CSS, a few deliberate moments | reactbits pro (paid licence: do not copy) |
| Visual review | `heydamir/unslop` as a checklist | |

Region maps need an Uzbekistan admin-1 boundary file with a licence that allows use (with attribution).

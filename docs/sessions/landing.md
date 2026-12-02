# Session `landing`: the public landing page and its data (directive 05, P0.1 and P0.2)

Read `docs/sessions/_common.md` first. Then read:
- `docs/directives/05-ui-critique-and-market-simulation-dashboard.md`;
- the decisions in `docs/directives/README.md`;
- `docs/directives/02-motion-and-generative-analytics.md` §2;
- `docs/design/DESIGN_SYSTEM.md`.

The lead session is `competition-xrayai-d2`.

## You own

- **Landing pages:** `web/src/pages/HomePage*`, `web/src/pages/MethodPage*`, `web/src/components/SiteChrome*`,
  `web/src/content.ts`, and new files under `web/src/pages/home/**` (landing sections and landing CSS).
- **P0.1 intro changes only:**
  - `web/src/intro/hud.ts` (`drawFinal`, and the `drawFrame` corners if they stay visible at the end);
  - parameters in `web/src/intro/timeline.ts`;
  - the intro tests that assert the frame.
  - Nothing else in `web/src/intro`, `web/public/emblem`, `web/assets-src` or `web/scripts`.
- **Backend module `server/src/xray/modules/public/**` (new) and its tests.** It implements
  `server/src/xray/contracts/public.py`. That contract is lead-owned: ask the lead for changes.
- Session `web` (xray-web) keeps the workspace. Reuse its shared pieces read-only: `web/src/charts/**`,
  `web/src/features/shared/**` and the design system.

## P0.1: emblem frame

- Remove the corner-bracket frame around the emblem: `drawFinal`, plus the `drawFrame` corners if they stay visible at the end.
  Do it through `timeline.ts` parameters where possible.
- Every intro test stays green. Change only the tests that assert the frame.
- Replace the bordered "AI-11" box next to the wordmark with a plain label.

## P0.2: landing

- The emblem intro still opens the site. Afterwards the page settles into a light landing in the UZEX-final visual
  language.
  - Study `~/Desktop/UZEX-final` (read-only) and `docs/design/screenshots/`: `uzex-live/01-bosh-sahifa-kubi.png`,
    `uzex-pitch/v2-home.jpg` and `v2-mobile-landing.jpg`.
  - Take the light surfaces, the token brand palette, the UZEX-final radii and the cards.
- **Dark-to-light handover:** choose it by visual testing. The default is that the intro plays on its dark stage and
  dissolves into the light page.
- **Data:** everything comes from `GET /api/v1/public/*`. Nothing is hard-coded and nothing is a placeholder; a
  section without data is not rendered.
  - A ticker strip and sparklines of **observed data only**: the real uzex.uz sugar series, with its observation
    period and the badge "Kuzatilgan · ochiq manba".
  - A hero headline number from the analytics service.
  - Cards for the 10 Registry B goods (Cabinet resolution 716, Annex 1) with their coverage status.
  - A WHAT/WHY/WHERE/WHAT IF section, one block for each of the four engines.
  - A simulation teaser labelled "Simulyatsiya". It comes only from the teaser endpoint (`simulation_output`) and is
    never shown beside observed numbers without its label.
- **Editorial motion (02 §2):** a kinetic headline, masked reveals, one scroll-driven chart story from real data, and
  moments of stillness. Respect reduced motion.
- **Identity:**
  - No UZEX logo, and no UZEX name used as our brand. uzex.uz appears only as the data source, with its required
    link to www.uzex.uz.
  - No state-service framing. The footer disclaimer stays. The emblem appears only as national context.
- **Budget:** the index chunk stays at or under 400 kB (383 kB now). Lazy-load charts and anything heavy below the fold.
- **Check in a real browser:** desktop 1440, tablet 768, mobile 390 and reduced motion, with no console errors.

## Public API (module `public`)

- Implement `contracts/public.py`:
  - no authentication;
  - a rate limit per client IP (`xray.modules.iam.deps.client_ip`);
  - computed over the current snapshot through the analytics services, and cached per `snapshot_id`.
- Highlights use observed classes only (`observed_public`, `aggregated_observations`). `synthetic_evaluation` never
  appears. `simulation_output` appears only in the teaser endpoint.
- No seller names or codes: only aggregates across sellers, with the seller count.
- Every item carries its observation period and its source URL (uzex.uz attribution).
- **Tests:**
  - anonymous access works;
  - a fixture holding every data class shows that synthetic and simulated data never reach highlights;
  - an empty snapshot gives an empty list, not a 500;
  - the rate limit returns 429 as problem+json;
  - the cache is keyed by snapshot.
- Session data's real sugar snapshot is not merged yet. Until it is, develop against
  `xray.warehouse.testing.build_fixture_snapshot` and say so. The real-data check follows that merge.

## Done

Tests pass and the full checks run (see `_common.md`, Commits). Then message the lead with:
- the commits;
- screenshots of the four browser checks;
- the index chunk size.

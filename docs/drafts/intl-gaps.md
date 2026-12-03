# intl: draft lines for docs/directives/GAPS.md and docs/PROGRESS.md (final round F1)

Session xray-intl. The supervisor merges every session's drafts in one go; nothing here edits GAPS.md or PROGRESS.md.

## For docs/directives/GAPS.md: next stage

- **International price benchmark** (directive 09 §6.7, decision 52): built and tested, hidden in the final (decision 72). It is listed as open in the F2 report.
  - **The real Kazakhstan comparison** needs one code change and then three steps on the server:
    1. register the source:
       - `catalog.SOURCES` (data's `server/src/xray/modules/sources/catalog.py`) must list `SOURCE_SPECS` from `server/src/xray/modules/intl/sources.py`;
       - nothing does today, although the comment at line 112 there says it does;
       - until then, ingestion stops with «Manba topilmadi»;
    2. ingest the three committed stat.gov.kz files, `data/reference/intl/kz-stat-t15-03-m-2026-{08,09,10}.xlsx`, with `xray sources ingest <file> --source kz_stat_retail`;
    3. load the CBU KZT rates for those months;
    4. rebuild the snapshot.

    The matches, VAT rates and PPP factors are already seeded (`xray intl seed`).
  - **Kyrgyzstan, Russia and Tajikistan:** no real source yet. Kyrgyzstan's data is licensed CC BY-NC-SA (non-commercial) and waits on the user's decision.
  - **A benchmark screen:** none exists.
    - The API stays reachable by URL: `GET /api/v1/intl/benchmarks`, `/benchmarks/overview`, `/benchmarks/series` and `/matches`.
    - The market-watch "Xalqaro farq" column fills only from observed comparisons, so it stays hidden.
  - **The synthetic demo dataset `intl_demo`** (decision 53) is not generated in the final: data takes the `intl.benchmark_demo` entry out of `DEMO_GENERATORS`. Its generator stays in `server/src/xray/modules/intl/demo.py`.

## For docs/PROGRESS.md: done in F1

- **Market watch and heatmap** (intl's web panels on `/monitoring`, `/grafik` and `/issiqlik`):
  - the synthetic demo group is never shown. It is dropped on screen, so the request stays the one shared with the ticker;
  - the organizer sample shows only under the terminal's synthetic origin.
- **`TerminalMarketHeatmap`** (`web/src/features/intl/TerminalMarketHeatmap.tsx`), the `/issiqlik` canvas heatmap:
  - it follows the terminal's market and region;
  - it stays on observed prices, and says so in one line under the synthetic origin;
  - web wires it in.
- **The market-watch benchmark provider** returns at once when the layer holds no verified foreign price. Measured in the production-like test world (approved matches, the demo layer, no real foreign file), median per request:
  - the provider alone: 21.3 ms before, 0.6 ms after;
  - the whole read model: before, 26.0 ms with the provider against 3.2 ms without it; after, 4.5 ms with and without it (same machine, different load).

  The timing script ran the provider 30 times per measurement; the after run was in the full gate at 23:44–23:50 on `55d58ee`.
- **Intl web area cleanup:** removed the unused exports `LazyMarketWatchView` and `LazyTerminalMarketWatch`, and the market-watch panel's unused selection path.

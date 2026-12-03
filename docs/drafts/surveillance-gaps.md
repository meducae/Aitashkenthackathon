# Draft: GAPS rows from xray-surveillance (final round, 2026-12-03)

For the supervisor to merge into `docs/directives/GAPS.md` («Final status» table) and `docs/PROGRESS.md`. Each
unbuilt item is a next stage. The facts were checked against platform/v1 877b019 and the live demo on 2026-12-03.

| Area | Status | Built, and what is missing | Owner |
|---|---|---|---|
| 04.2 | done | Matrix, filters, episodes, red only for documented conditions, source inspection, Excel export with attribution, cases from signals, the episode jump `/uzex/davr`. `ready = true`; live on the uzex.uz open window (554 series). Signal cards and the evidence table name every key, value and flag in Uzbek. | surveillance |
| 04.5 | done | The link from surveillance alerts and episodes to `/narx-izohi` is built (a266fd2) and live on the series page and the episode jump. | dna, surveillance |
| 01.F6 | partial | Cases, members, evidence, notes, reports, case page, demo cases; history, dataset, product, rule and engine shown by name. Next stage: the case canvas on PriceChart with hypweb's blocks. | surveillance |
| 01.MG | partial | Ranking by tier and magnitude; case priority with contributors. Next stage: one combined queue across engines. | surveillance |
| 09.UZEX | partial | Engine, matrix, cell inspector, episode page, and `GET /surveillance/episode-context` for a stored episode (with its open case, if any). Next stage: the same context for an event that is not a stored episode. | surveillance |
| 09.CANVAS, 11.INV | not done | Next stage: the unified investigation canvas (case canvas, linked chart and evidence inspector). | surveillance, hypweb |
| 11.REPLAY | partial | `GET /surveillance/replay`: daily frames of stored observations, episodes as the data then showed them, and the signals a series decides alone (sudden, persistent). Next stage: steps per observation and annotations; peer and full-history rules are not replayed (the response says so). | surveillance, hypweb, atlas |
| 11.SHELL (/issiqlik) | partial | Next stage: enterprise cells in the `/issiqlik` heatmap (today product and region level). | surveillance, web |
| 01.MC (UI) | partial | The cartel screens (exchange_weekly_sync v2, repeated_parallel_movements v2, residual_correlation v2) run as an API and a job on the organizer sample only. Next stage: a UI page for them. | lead, surveillance |
| 04.AUC | not done | Next stage: the `/auksion` module. | surveillance |

Held back in the final, with the reason:

- The `price_episode` v3 rule description still names the modes by code (`strict`, `non_decreasing`, `flat_interrupted`).
  It is stored per rule version in `ana.monitoring_rules` and v3 is used by runs, so new text needs a v4 rule version.
  Signal titles, the method text and the legend use the Uzbek mode names.
- Signal and case titles stored before the round keep the dot decimal («25.62 %»). New runs write «25,62%». The demo
  cases TK-2026-0001..0003 keep their stored titles (the pitch is frozen on TK-2026-0003).

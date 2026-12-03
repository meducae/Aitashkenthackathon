# Audit of extreme displayed changes (directive 11 §20)

Directive 11 §20 asks, before market signals are shown prominently, for an audit of extreme displayed percentage
changes against twelve causes (units, kilograms versus tonnes, package sizes, currency scaling, contract
specifications, product grouping, price types, missing observations, zero values, denominators, duplicates,
synthetic contamination). Valid extremes stay visible; invalid or incomparable observations are quarantined through
a separate review workflow; an invalid observation is never read as market misconduct.

This audit speaks about **data**, never about sellers. A higher price is not evidence of misconduct, and neither is
a data error.

## How it runs

| Part | Where | What |
|---|---|---|
| Build feed | `server/src/xray/warehouse/build/audit.py` `findings()` | Registered in `quality.QUALITY_FEEDS` as `data.audit20`. Runs in every snapshot build on the cleaned rows (eligible only), after recorded decisions, and writes `meta.quality_findings` and `meta.quality_rules` (decision 69). |
| Report | `uv run python -m xray.warehouse.build.audit SNAPSHOT.duckdb OUT.json` | Reads a built snapshot (read-only): the §20 checklist as counts, every displayed market-watch change of at least 50 %, classified, every historical step a chart draws, and the regional map's latest changes. |
| Review | `POST /api/v1/sources/decisions` | A reviewer marks a queued record an artefact (`reject`, `keep_quarantined`) or a valid extreme (`accept`, `accept_with_limitations`). The next build applies the latest decision per record. |
| Change detail | `MarketWatchChange.missing_periods` | Every comparable change says how many periods of its frequency had no recorded value between its two ends (trading days on a calendar). |

### Rules of the build feed

| Rule | Class | Excludes | Finds |
|---|---|---|---|
| `audit20.stated_currency` | A (verified invalid) | yes | The source's own product text names a foreign currency (`AQSh dollar`, `dollar AQSH`, `USD`, `доллар`) while the row is stored in so‘m. `EVRO` in a fuel name is an emission standard and is not matched. |
| `audit20.power_of_ten` | B (suspicious) | no | Two consecutive observations of one series differ by ×10, ×100 or ×1000 (±3 %): kilogram against tonne, or a decimal slip. Stays visible until a reviewer decides. |
| `audit20.local_extreme` | B (suspicious) | no | Regional statistics only: one region or district moved at least ×2 between two consecutive periods while the median of the other units that publish both periods (at least 3) moved at most half as far. A product grouping or entry error, or a genuine local event. Stays visible until decided. |

Only the excluding rule holds a record back without a decision. Everything else is queued for review and stays on
every screen. Broad moves (the units' median moved) are never queued.

## Results on real data (check build `snp_d11_check2`, 2026-12-03 08:18 Tashkent)

Built with the current code from the shared development database (organizer registry not mounted, so the synthetic
evaluation data was absent from this build). Datasets: `uzex_monitoring` (1,804 lot price rows, 2026-11-05 to
2026-12-02), `uzex_weekly_quotes` (231, 2026-10-05 to 2026-11-16), `narxstat_weekly` (62,094 district and region
averages, 2026-09-28 to 2026-11-23), `siat_3780` (5,481 monthly Tashkent market prices, 2013-01 to 2026-10),
`cbu_rates` and `cbu_base_rate`.

### Displayed market-watch changes of at least 50 %

Five changes, all `narxstat_weekly`, interval 1M (2026-10-19 → 2026-11-23), all **broad market moves**: the median of
the 14 regions moved, not one unit. Late-autumn fresh vegetables; valid extremes, kept visible.

| Product | Change |
|---|---|
| Pomidor | +99.3 % |
| Bodring | +92.1 % |
| Piyoz | +81.4 % |
| Bulg‘or qalampiri | +56.6 % |
| Baqlajon | +50.9 % |

Before the queue, a sixth would have led the board: liquefied gas (import, forward) on `uzex_weekly_quotes`,
4,094,468.04 → 800.35 (−99.98 %). Its product text states US dollars, so both quotes are now held back as
`audit20.stated_currency` (below).

### The review queue after this build

| Rule | Dataset | Findings | Held back |
|---|---|---|---|
| `audit20.stated_currency` | `uzex_weekly_quotes` | 6 | 6 |
| `audit20.local_extreme` | `narxstat_weekly` | 14 | 0 |
| `audit20.power_of_ten` | — | 0 | 0 |
| `conflicting_price` | `uzex_monitoring` | 0 | 0 |

The six dollar-stated quotes: diesel EVRO K-4 import forward (1,201.00, 2026-10-19), diesel EVRO K-5 import forward
(1,455.00 on 2026-10-19 and 1,420.00 on 2026-11-02), liquefied gas import (820.00, 2026-11-16) and liquefied gas
import forward (4,094,468.04 on 2026-10-26 and 800.35 on 2026-11-09). The 2026-10-26 figure is on neither the dollar
scale of its neighbours nor a plausible so‘m scale for a tonne of gas; the build does not guess a conversion. A
reviewer may reject it; the others could later be ingested with `currency = USD` instead of being held back.

The fourteen local extremes are district averages in November 2026: bell pepper (Tayloq ×3.04, Angren ×2.38),
eggplant (Andijon tumani ×2.36, Pastdarg‘om ×2.19, Qo‘ng‘irot ×2.41, Ellikkala ×2.88), fish (Buvayda ×0.25), grapes
(Quva ×2.08, Andijon tumani ×2.60), lemons (Buloqboshi ×0.40, Nurobod ×0.41), tomatoes (Nurota ×2.49, Uchquduq
×2.74, Guliston ×2.53), each while the other 172 to 186 districts' median moved ×0.89 to ×1.17. They stay on the map
until a reviewer decides.

The Navoiyazot case (B-2) is closed by the per-contract rule: the seller's three urea contracts (40445, 40446, 40961)
are three series, each normalised per tonne and noted in the dataset notes. Before: one key and 88 quarantined rows;
now: three keys and 0 quarantined. Only a second price for the same contract, day and price type is a conflict.

### Every step a chart draws (at least 50 % between consecutive periods of one series)

| Dataset | Queued | Seasonal, recurring | Across missing periods | Other |
|---|---|---|---|---|
| `narxstat_weekly` | 14 | — | 2 | 245 |
| `siat_3780` | — | 283 | 13 | 67 |

Seasonal, recurring: a monthly series that moved the same way into the same calendar month in at least two other
years: eggplant 60, cucumbers 53, bell pepper 52, melon 31, tomatoes 27, watermelon 24 and five more products
with 5 to 11 each; 167 of the 283 fall in May to July and 86 in November to January. Across missing periods: the source
published nothing in between (for example `siat_3780` bell pepper 2016-12 → 2017-04). The 245 other weekly steps are
district averages of fresh produce moving ×1.5 to ×2 with no single-unit outlier; they are shown as published.

### The regional map's latest changes (GET /observations/regions)

6,888 region and district units have a change into their series' latest period. 65 of them are at least 50 %: 2 are
queued local extremes and 63 are below the queue's ×2 threshold. None comes from a broad move.

### The §20 checklist

| Item | Result |
|---|---|
| Measurement units | No product key carries more than one unit. 1,634 rows state no unit (1,440 `uzex_monitoring` lot prices, 194 `uzex_weekly_quotes`); they are lot prices, never shown as so‘m/t. |
| Kilograms versus tonnes | 0 power-of-ten steps. Products published in one unit by two observed datasets (32 pairs, `narxstat_weekly` and `siat_3780`): the latest medians differ by at most ×1.66 (wheat), never near ×1000. |
| Package sizes | 251 product keys are lot prices ("Bir lot narxi"): a lot's size is not stated, so they are compared only with themselves. |
| Currency scaling | 6 rows stated in US dollars (held back, above); 0 rows in another currency field. |
| Contract specifications | 3 per-contract keys (Navoiyazot); 0 conflicting prices. |
| Incorrect product grouping | 14 local extremes queued; 5 keys carry more than one source spelling (reviewed in the build's product notes). |
| Price type differences | 307 keys carry several price types (minimum and maximum of a range, offered and executed); a row is always one type, and a range is one band. |
| Missing observations | 1,325 cells the sources publish as empty are kept as missing, never zero; changes report `missing_periods`. |
| Zero values | 0 rows with a price at or below zero. |
| Incorrect denominators | A change divides by the starting period's value of the entities present in both periods; a zero start gives no change. |
| Duplicate observations | 0 duplicates per entity, key, price type and day. |
| Synthetic contamination | 0 datasets mix data classes. This build had 4 observed public and 3 aggregated datasets; the organizer registry, when mounted, is `synthetic_evaluation` and is never placed beside observed data. |

## Re-running

```sh
cd server
uv run xray snapshot build --wait
uv run python -m xray.warehouse.build.audit "$XRAY_VAR_DIR/snapshots/<snapshot_id>.duckdb" audit20.json
```

The report's numbers come from that snapshot; this page records the 2026-12-03 run and is updated when the audit is
run again on new data.

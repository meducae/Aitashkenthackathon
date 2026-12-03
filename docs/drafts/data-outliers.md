# Data: §7 outlier audit (draft, xray-data, 2026-12-04)

Directive 14 §7. Every current outlier, with an explicit data-quality status.

**How it was run.** `docs/drafts/data-outliers-audit.py <snapshot.duckdb>` was run on a check build of the 2026-12-03
evening data. That is the same raw files as live snapshot `snp_20261203T180222_370599`, whose findings match: 4
`power_of_ten` and 4 `scale_break` rows in uzex_monitoring (`GET /sources/datasets/uzex_monitoring/quality`). The
script only queries; the statuses below are the reviewer's judgement, with the evidence named.

**Statuses**
- **source error, flagged:** the source published it. It is kept with its record, flagged in the review queue
  (decision 69), and not compared until a reviewer decides.
- **source error, excluded:** an A-class rule quarantines it; it stays listed in the quarantine.
- **defect (ours):** fixed, with a regression test.
- **valid extreme:** a genuine move; kept, with its source records and method.
- **not comparable:** different units or price types, never combined.
- **clean:** the check found nothing.

| # | Check (§7) | Case | Evidence | Status |
|---|---|---|---|---|
| 1 | Currency scale / incorrect denominator | uzex.uz contract 467932 (wheat 3-class), min = max: 3705 (06.11), **365005** (01.12), 3650 (03.12). Shown as «Bug‘doy −99%» on /monitoring. | The stored page `monitoring_467932_2026-12-03.html` has the text «365005.00 сум»: the decimal point was lost at the source (3650.05). Findings: `audit20.power_of_ten` and `price_data_guard.scale_break`, 2 rows each, undecided. | **source error, flagged**. Market watch no longer compares or ranks a ≥5× change through an undecided scale-step record (cbec20a, `test_market_watch_scale_step.py`); 3705 → 3650 (−1,48%) is still compared. |
| 2 | Currency scale | 7 weekly-quote rows whose name states USD, e.g. «Suyultirilgan gaz (import) (AQSh dollar) (Forvard)»: 820 / 800,35 / 4 094 468,04 so‘m. | `audit20.stated_currency` (class A) | **source error, excluded**: quarantined, listed with reasons in `GET /sources/quarantine?dataset_id=uzex_weekly_quotes`. |
| 3 | Currency scale | The same LPG forward: 4 094 468,04 → 800,35 (×0.0002). | `price_data_guard.scale_break` | **source error, excluded** (the same quarantined rows as 2). |
| 4 | Extreme move | narx.stat.uz 1-month rises, 19.10 → 23.11: tomatoes +99%, cucumbers +92%, onions +81%, bell pepper +57%, eggplant +51%. | All 14 regions rise steadily week by week (tomatoes 8 075 → 8 369 → 10 296 → 12 817 → 14 672 → 16 094 so‘m/kg). SIAT shows the same autumn pattern a year earlier (tomatoes 7 941 → 17 687 so‘m/kg, Sep → Nov 2025). | **valid extreme** (seasonal): kept and compared. |
| 5 | Local extreme | 14 narx.stat.uz district rows that move ≥2× while their peers don't (e.g. ×2.60 in one district, peers' median ×1.03). | `audit20.local_extreme` (class B) | **source error, flagged**: in the review queue, kept until a reviewer decides. Market watch's overview uses region and product medians, so one district does not drive a row. |
| 6 | Kilograms against tonnes | Normalized levels of each product across datasets: every ratio is below 3 (beef 2.6, mutton 2.9: SIAT's median spans 2013–2026). | Audit section E | **clean** |
| 7 | Units, not comparable | LPG: narx.stat.uz retail per litre (7 920 so‘m/l) against the uzex.uz exchange per tonne (11.5 M so‘m/t), a ratio of 1 453. | Different stated units | **not comparable**: separate series, never combined. |
| 8 | Package size | Eggs: SIAT «Tuxum (10 dona)» and narx.stat.uz «Tuxum, 10 donasi» publish the price of 10 eggs; the adapters store the price of one egg (so‘m/dona), but the label still names the pack. | `adapters/public.py` `_SIAT_ITEM_UNIT`, `NARXSTAT_UNITS["10 dona"]` | **defect (ours, label)**: the value is right; the label will say «1 dona narxi (manba: 10 dona uchun)» (F2, approved). |
| 9 | Package size | uzex.uz contracts with no published unit (urea per 50 kg bag: «· shartnoma 473168», 920 363 so‘m; ammonium nitrate: 3.93 M so‘m). | `unit = unknown`, «so‘m (birlik ko‘rsatilmagan)» | **not comparable**: shown without a guessed unit, in their own per-contract keys. Never mixed with the per-tonne keys of the same product. |
| 10 | Enterprise grouping | uzex_monitoring seller «2% азота) Ф/х "Турон"». The contract name ends in a farm (Ф/х) the legal-form list lacks, so the parser split at the decimal comma of «46,2% азота» inside brackets. | Audit section K; `adapters/common.py` `split_seller` | **defect (ours), fixed** (258bcc4, `test_adapters.py::test_split_seller_never_splits_at_a_decimal_comma_or_inside_brackets`). The same cause gave cement «… 42,5 H CHINA ENERGY …» the seller «5 H CHINA ENERGY INTERNATIONAL GROUP SAMARKAND CEMENT». Both sellers are now unknown, not guessed; 2 of the 337 stored contract names change. Effective at the next snapshot build. |
| 11 | Zero prices, missing values | No price ≤ 0 or missing in any dataset. SIAT has 1 325 published cells that are empty: kept as missing in `ref.*` and never imputed. | Sections C | **clean** (missing cells stated) |
| 12 | Duplicate observations | No entity, key, price type and day appears twice. | Section D | **clean** |
| 13 | Minimum against maximum | No day where the minimum is above the maximum. Changes of a range are computed per bound, never averaged. | Section H | **clean** |
| 14 | Specification and contract differences | No product key mixes units or unit labels. uzex.uz contracts with their own unit or lot are their own keys («Alohida shartnoma qatori»). | Section I | **clean** |
| 15 | Initial against executed | The organizer sample (not in this check build) is read with `executed` as its primary price type; `initial_offered` is never its headline. Its own rules are in `warehouse/build/registry.py`. | `market_watch` primary type | **clean** (by design) |
| 16 | Synthetic contamination | No dataset carries more than one class. The only demo dataset is `demo_retail` (class synthetic_evaluation, listed in `meta.dataset_demo`). | Section L; `test_build.py::test_datasets_and_classes` | **clean** |
| 17 | Incompatible periods | Every change states its interval and basis. 1W and 1M take an observation within 7 or 14 days of the target date, or say that none exists. | `MarketWatchChange.missing_periods` and `reason` | **clean** (by design) |
| 18 | Kilograms against tonnes (retail units) | SIAT sugar shown as 12 211 000 so‘m/t (accept06's live walk). | The source line is data/reference/siat-3780-2026-11-16.csv:42 «073,Shakar», 2026-M10 = 12211.0, and the dataset states «1 kg so‘mda». Stored 12 211 000 so‘m/t is the exact ×1000 conversion to sugar's catalogue unit, and correctly labelled. Every SIAT and narx.stat.uz kg item follows the same rule (stored per t); litre and piece items keep l and dona. | **valid (value and label right)**, pinned by `test_build.py::test_siat_sugar_is_the_source_line_converted_to_its_catalogue_unit`. The open point is the presentation: retail rows read per tonne rather than in the source's own unit (directive 12 §5.3). A display conversion is proposed for F2b; stored values stay, because the explanation and calibration read them per t. |

**Open for F2:** #8 (the eggs label); #18's display unit (proposed for F2b).

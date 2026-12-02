# Ma’lumotlar inventari

`xray data report` tomonidan snp_20261202T085448_3bb0d7 snapshotidan yaratilgan (qurilgan: 2026-12-02 13:54 UTC, kod 0+47b3876, kontrakt 2.2.0). Qo‘lda tahrirlamang.

## Datasetlar

| Dataset | Nomi | Ma’lumot sinfi | Kuzatuv turi | Boshlanish | Tugash | Qatorlar | Kalendar |
|---|---|---|---|---|---|---|---|
| `cbu_base_rate` | MB asosiy stavkasi (% yillik) | observed_public (kuzatilgan, ochiq manba) | exchange_rates | 2020-01-01 | 2026-11-23 | 2 519 | — |
| `cbu_rates` | MB rasmiy kursi: USD/UZS | observed_public (kuzatilgan, ochiq manba) | exchange_rates | 2024-07-08 | 2024-07-10 | 3 | — |
| `narxtahlil_districts` | narxtahlil.uz: tuman o‘rtacha narxlari (haftalik) | aggregated_observations (agregatlangan kuzatuvlar) | district_retail_prices | 2026-11-09 | 2026-11-23 | 81 | — |
| `siat_3780` | SIAT: Toshkent bozorlaridagi o‘rtacha narxlar (oylik) | aggregated_observations (agregatlangan kuzatuvlar) | average_market_prices | 2013-01-01 | 2026-10-01 | 5 481 | — |
| `uzex_monitoring` | uzex.uz narx darajalari (shartnoma bo‘yicha min/maks) | observed_public (kuzatilgan, ochiq manba) | exchange_price_range | 2024-03-18 | 2024-12-26 | 508 | uzex_monitoring:weekdays |
| `uzex_registry_sample` | Sintetik baholash — tashkilotchi namunasi | synthetic_evaluation (sintetik baholash) | executed_transactions | 2022-01-03 | 2026-10-30 | 500 000 | uzex_registry_sample:observed |

Izohlar:

- `cbu_base_rate`: Manba: cbu.uz rasmiy jadvali (reg.reference_rates), sha256 meta.source_files da.
- `narxtahlil_districts`: Tuman o‘rtachasi; birlik ko‘rsatilmagan.
- `siat_3780`: O‘lchov birligi SIAT metama’lumotidan: '1 kg so‘mda'; nomida '(1 litr)' yoki '(10 dona)' yozilgan tovarlar o‘sha birlikda.
- `siat_3780`: Toifa o‘rtachasi: sotuvchi nazorat guruhi sifatida ishlatilmaydi.
- `uzex_monitoring`: Kunlik minimal va maksimal narx; bitim darajasidagi ma’lumot emas.
- `uzex_monitoring`: Manba: www.uzex.uz
- `uzex_monitoring`: Savdo kalendari (weekday_rule): dushanba–juma va kuzatuv e’lon qilingan har qanday boshqa kun (ko‘chirilgan ish shanbalari). Bayramlar belgilanmagan: tasdiqlangan birja jadvali saqlanmagan. Faqat bitta sotuvchi savdo qilgan shanba boshqa sotuvchi uchun yetishmayotgan savdo kuni sanaladi.
- `uzex_registry_sample`: Barcha yozuvlar o‘ylab topilgan (tashkilotchi README). Bozor yoki chakana narx emas.
- `uzex_registry_sample`: Eksport bitimlari reyestrning o‘z (sintetik) USD kurslari bilan so‘mga o‘girilgan, MB kursi bilan emas.

## Fayllar

| Dataset | Fayl | Qatorlar | Bayt | sha256 | Manba |
|---|---|---|---|---|---|
| `cbu_base_rate` | cbu-base-rate.xlsx | 9 | 21 101 | `59159d3025b920d0…` | https://cbu.uz/upload/medialibrary/687/nkagjt1llmks3i6spyzpfyfo3r96h9um/asosiy_stavka.xlsx |
| `cbu_rates` | usd-iyul-2024.csv | 3 | 308 | `3b1ce2ef27f65166…` | data/reference/usd-iyul-2024.csv |
| `narxtahlil_districts` | tuman-kuzatuv.csv | 81 | 10 090 | `4d1191576368e2e4…` | data/reference/tuman-kuzatuv.csv |
| `siat_3780` | siat-3780-2026-11-16.csv | 41 | 50 227 | `41c3d8390c9cae5a…` | data/reference/siat-3780-2026-11-16.csv |
| `uzex_monitoring` | uzex-shakar-2024.csv | 508 | 94 630 | `c340f7757b1fbc81…` | data/reference/uzex-shakar-2024.csv |
| `uzex_registry_sample` | brokers.csv | 120 | 7 403 | `eeca01d53319f663…` | XRAY_REGISTRY_DIR/brokers.csv |
| `uzex_registry_sample` | contracts.csv | 6 616 | 3 431 599 | `1a194df8bf054116…` | XRAY_REGISTRY_DIR/contracts.csv |
| `uzex_registry_sample` | deals_2022.csv | 84 299 | 25 742 129 | `2bbb6653e17ff725…` | XRAY_REGISTRY_DIR/deals_2022.csv |
| `uzex_registry_sample` | deals_2023.csv | 93 985 | 28 887 441 | `7b774317431b159f…` | XRAY_REGISTRY_DIR/deals_2023.csv |
| `uzex_registry_sample` | deals_2024.csv | 106 647 | 32 669 593 | `88a8415440eb7b92…` | XRAY_REGISTRY_DIR/deals_2024.csv |
| `uzex_registry_sample` | deals_2025.csv | 115 763 | 35 528 621 | `8dfa30e9c5b5b14f…` | XRAY_REGISTRY_DIR/deals_2025.csv |
| `uzex_registry_sample` | deals_2026.csv | 99 306 | 29 968 687 | `cc983823e1ecf721…` | XRAY_REGISTRY_DIR/deals_2026.csv |
| `uzex_registry_sample` | participants.csv | 14 392 | 1 788 200 | `c7f7234b2830c1e1…` | XRAY_REGISTRY_DIR/participants.csv |
| `uzex_registry_sample` | usd_rates.csv | 1 765 | 35 089 | `1517a35854552c17…` | XRAY_REGISTRY_DIR/usd_rates.csv |

## Jadvallar

| Jadval | Qatorlar |
|---|---|
| `meta.snapshot` | 1 |
| `meta.datasets` | 6 |
| `meta.source_files` | 14 |
| `meta.quality_rules` | 30 |
| `meta.quality_findings` | 22 487 |
| `meta.column_profiles` | 545 |
| `norm.regions` | 14 |
| `norm.products` | 75 |
| `norm.product_keys` | 173 |
| `norm.participants` | 14 392 |
| `norm.brokers` | 120 |
| `norm.contracts` | 6 616 |
| `norm.fx_rates` | 1 765 |
| `norm.deals` | 500 000 |
| `ana.market_day` | 90 299 |
| `ana.market_week` | 23 181 |
| `ana.market_month` | 5 647 |
| `ana.seller_week` | 65 721 |
| `ana.seller_week_returns` | 65 721 |
| `ana.region_month` | 15 914 |
| `ana.seller_quarter_share` | 7 928 |
| `ana.concentration_quarter` | 2 054 |
| `ana.market_activity_week` | 252 |
| `ref.series` | 72 |
| `ref.observations` | 7 395 |
| `ref.fx_rates` | 3 |
| `retail.observations` | 0 |
| `retail.quality` | 0 |
| `fiscal.line_items` | 0 |
| `obs.entities` | 398 |
| `obs.price_observations` | 938 632 |
| `obs.supply_observations` | 500 000 |
| `obs.factor_observations` | 4 287 |
| `obs.trading_calendar` | 2 046 |
| `obs.monitored_products` | 28 |

## Narx kuzatuvlari (obs.price_observations)

| Dataset | Sinf | Narx turi | Chastota | Birlik | Mahsulot kalitlari | Subyektlar | Qatorlar | Boshlanish | Tugash |
|---|---|---|---|---|---|---|---|---|---|
| `narxtahlil_districts` | aggregated_observations | district_average | week | so‘m (birlik ko‘rsatilmagan) | 9 | 3 | 81 | 2026-11-09 | 2026-11-23 |
| `siat_3780` | aggregated_observations | average_market | month | so‘m/t | 41 | 1 | 5 481 | 2013-01-01 | 2026-10-01 |
| `uzex_monitoring` | observed_public | range_max | day | so‘m/t | 1 | 2 | 254 | 2024-03-18 | 2024-12-26 |
| `uzex_monitoring` | observed_public | range_min | day | so‘m/t | 1 | 2 | 254 | 2024-03-18 | 2024-12-26 |
| `uzex_registry_sample` | synthetic_evaluation | executed | day | so‘m/t | 122 | 392 | 466 281 | 2022-01-03 | 2026-10-30 |
| `uzex_registry_sample` | synthetic_evaluation | initial_offered | day | so‘m/t | 122 | 392 | 466 281 | 2022-01-03 | 2026-10-30 |

## Omillar (obs.factor_observations)

| Omil | Dataset | Sinf | Birlik | Qatorlar | Boshlanish | Tugash |
|---|---|---|---|---|---|---|
| `cbu_base_rate` | `cbu_base_rate` | observed_public | % yillik | 2 519 | 2020-01-01 | 2026-11-23 |
| `usd_uzs` | `cbu_rates` | observed_public | UZS per USD | 3 | 2024-07-08 | 2024-07-10 |
| `usd_uzs` | `uzex_registry_sample` | synthetic_evaluation | UZS per USD | 1 765 | 2022-01-01 | 2026-10-31 |

## Savdo kalendarlari

| Kalendar | Asos | Kunlar | Savdo kunlari | Boshlanish | Tugash |
|---|---|---|---|---|---|
| uzex_monitoring:weekdays | weekday_rule | 284 | 206 | 2024-03-18 | 2024-12-26 |
| uzex_registry_sample:observed | observed_activity | 1 762 | 1 236 | 2022-01-03 | 2026-10-30 |

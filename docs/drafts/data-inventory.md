# Data: multi-source inventory (draft, xray-data; generated)

Directive 14 §4. Generated from the live snapshot `snp_20261203T180222_370599` (contract 2.6.0, built 2026-12-03 18:02 UTC) by `docs/drafts/data-inventory.py`, from `GET /sources/datasets`, `/observations/datasets`, `/sources/data-freshness` and `/sources`. Nothing is typed by hand; rerun it after a rebuild.

Data classes are never mixed: each row is one dataset with one class. An exchange rate is an explanatory factor, never a commodity price; a regional or city average is an aggregate, never an enterprise observation.

| Dataset | Source | Class | Price kind | Frequency | Geography | Unit | Coverage | Rows | Freshness | Provenance |
|---|---|---|---|---|---|---|---|---:|---|---|
| `cbu_base_rate` | O‘zbekiston Markaziy banki: asosiy stavka | kuzatilgan ochiq | iqtisodiy ko‘rsatkich: foiz stavkasi (izohlovchi omil, tovar narxi emas) | day | — | foiz | 2020-01-01 → 2026-12-03 | 2,529 | 1 kun | https://cbu.uz/uz/monetary-policy/refinancing-rate/; 1 fayl |
| `cbu_rates` | O‘zbekiston Markaziy banki: USD/UZS rasmiy kursi | kuzatilgan ochiq | iqtisodiy ko‘rsatkich: valyuta kursi (izohlovchi omil, tovar narxi emas) | day | — | so‘m / 1 USD | 2023-12-29 → 2026-12-03 | 729 | 1 kun | https://cbu.uz/uz/arkhiv-kursov-valyut/; 730 fayl |
| `uzex_monitoring` | uzex.uz: shartnoma bo‘yicha narx darajalari (monitoring) | kuzatilgan ochiq | birja; korxona darajasi; minimal–maksimal (narx oralig‘i) (asosiy); maksimal; minimal | day | national | birliklar har xil: har bir qator o‘z birligida | 2026-11-05 → 2026-12-03 | 3,842, 408 mahsulot kaliti | 1 kun | https://uzex.uz/home/monitoring; 459 fayl |
| `uzex_weekly_quotes` | uzex.uz: haftalik kotirovkalar (WeeklyQuotes) | kuzatilgan ochiq | birja; agregat (bozor yoki hudud); birja kotirovkasi (asosiy) | week | national | birliklar har xil: har bir qator o‘z birligida | 2026-10-05 → 2026-11-23 | 287, 113 mahsulot kaliti | 11 kun | https://uzex.uz/WeeklyQuotes; 69 fayl |
| `narxstat_weekly` | narx.stat.uz: hududlar bo‘yicha haftalik narxlar | kuzatilgan (agregat) | chakana; agregat (bozor yoki hudud); statistik o‘rtacha (asosiy); statistik o‘rtacha (tuman) | week | region | birliklar har xil: har bir qator o‘z birligida | 2026-09-28 → 2026-11-23 | 62,094, 37 mahsulot kaliti | 11 kun | https://narx.stat.uz/data; 9 fayl |
| `narxtahlil_districts` | narxtahlil.uz: Toshkent tumanlaridagi haftalik narxlar | kuzatilgan (agregat) | chakana; agregat (tuman); statistik o‘rtacha (bu snapshotda qator yo‘q) | — | — | — | — → — | 0 | kuzatuv yo‘q | https://www.narxtahlil.uz/; 1 fayl |
| `siat_3780` | SIAT 3780: Toshkent bozorlaridagi o‘rtacha narxlar | kuzatilgan (agregat) | chakana; agregat (bozor yoki hudud); statistik o‘rtacha (asosiy) | month | city | birliklar har xil: har bir qator o‘z birligida | 2013-01-01 → 2026-10-01 | 5,481, 41 mahsulot kaliti | 64 kun | https://siat.stat.uz/data/3780/; 1 fayl |
| `demo_retail` | demo:fiscal.retail_demo | sintetik baholash: generatsiya qilingan namuna («Namuna ma’lumot») | chakana; korxona darajasi; retail_shelf (asosiy) | day | — | birliklar har xil: har bir qator o‘z birligida | 2026-10-05 → 2026-12-03 | 1,660, 12 mahsulot kaliti | 1 kun | — |
| `intl_demo` | demo:intl.benchmark_demo | sintetik baholash: generatsiya qilingan namuna («Namuna ma’lumot») | xalqaro taqqoslash namunasi (narx) | — | — | — | 2025-12-01 → 2026-11-01 | 1,260 | 33 kun | — |
| `uzex_registry_sample` | Tashkilotchi namunasi: birja bitimlari reyestri (sintetik) | sintetik baholash: tashkilotchi namunasi (o‘ylab topilgan bitimlar) | birja; korxona darajasi; bitim narxi (asosiy); boshlang‘ich (taklif) | day | national | birliklar har xil: har bir qator o‘z birligida | 2022-01-03 → 2026-10-30 | 500,000, 178 mahsulot kaliti | 34 kun | —; 9 fayl |

`intl_demo` leaves at the next snapshot build: its generator was removed in F1 (6b3a746).

`cbu_base_rate` is a daily step series expanded from the CBU's rate decisions (`GET /regulatory/reference-rates`), not one observation per day.

Class totals (`/sources/data-freshness` → `classes`), never added together:

- kuzatilgan ochiq: 4 to‘plam, 7,387 qator, eng yangi kuzatuv 2026-12-03.
- kuzatilgan (agregat): 3 to‘plam, 67,575 qator, eng yangi kuzatuv 2026-11-23.
- sintetik baholash: 3 to‘plam, 502,920 qator, eng yangi kuzatuv 2026-12-03.

Sources registered without rows in this snapshot (`GET /sources`):

- `narxtahlil_districts` (narxtahlil.uz: Toshkent tumanlaridagi haftalik narxlar): manual_upload, Jonli yuklash yo‘q: narxtahlil.uz robots.txt /api/ yo‘lini taqiqlaydi (haftalik Excel shu yo‘lda). Faqat saqlangan nusxa o‘qiladi.
- `price_observation_csv` (Narx kuzatuvlari CSV v1 (yuklash)): manual_upload
- `soliq_fiscal` (Soliq: fiskal cheklar (FAIR PRICE, keshbek)): awaiting_authorization, Integratsiya yo‘q; ruxsatli eksportni qabul qilish formati tayyor, kirish kutilmoqda. Shart: Soliq bilan ma’lumot almashish kelishuvi va API kirish huquqi. Shu shartsiz fiskal cheklar yaxlitligi va keshbek namunasining siljishi baholanmaydi.
- `soliq_receipt_check` (Soliq ochiq chek tekshiruvi: tahlilchi yuborgan cheklar (namuna, to‘liq qamrov emas)): manual_upload, Server ofd.soliq.uz sahifalarini hech qachon ochmaydi: sahifa ma’lumoti hujjatlashtirilmagan, imzo bilan himoyalangan so‘rovdan keladi, uni takrorlash kirish nazoratini aylanib o‘tish bo‘lardi. Tahlilchi QR havolani joylaydi, sahifani o‘z brauzerida ochib satrlarni kiritadi va tasdiqlaydi; havola va saqlangan ko‘chirma dalil bo‘ladi (docs/data/FISCAL_RECEIPTS.md, 3-bo‘lim; fiscal moduli). Bunday chek hech qachon «tasdiqlangan» bo‘lmaydi: bu tahlilchining tasdig‘i, organ tekshiruvi emas.
- `uzex_contracts` (uzex.uz: shartnomalar ro‘yxati (ContractsSumNew) va bitimlar reyestri (Trade/List)): connected, robots.txt /Trade/ContractsSumNew va /Trade/List ga ruxsat beradi; sekundiga ko‘pi bilan 1 so‘rov.

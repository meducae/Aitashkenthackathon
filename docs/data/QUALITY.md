# Ma’lumotlar sifati

`xray data report` tomonidan snp_20261202T090010_712fea snapshotidan yaratilgan. Qo‘lda tahrirlamang.

Sinflar: A — tasdiqlangan xato (yozuv karantinga tushadi), C — qonuniy, lekin g‘ayrioddiy (yozuv qoladi, topilma qayd etiladi). Tahlilchi qarori (`src.record_decisions`) snapshot qurilishida qo‘llanadi.

## `uzex_registry_sample`

| Qoida | Tavsif | Sinf | Chiqaradimi | Buzilishlar | Izoh |
|---|---|---|---|---|---|
| `F01_usd_rate_present` | USD bitimi sanasi uchun reyestr kursi bor | A | ha | 0 | Kurs yo‘q bo‘lsa so‘mdagi qiymat eng yaqin oldingi kurs bilan hisoblanadi va bitim karantinga tushadi. |
| `L01_executed_full` | Исполнен = to‘liq yetkazilgan | A | ha | 0 | — |
| `L02_partial_part` | Исполнен(Частично) = qisman yetkazilgan | A | ha | 0 | — |
| `L03_annulled_no_dates` | Bekor qilingan bitimda to‘lov va yetkazish yo‘q | A | ha | 0 | — |
| `L04_date_order` | To‘lov bitimdan keyin, yetkazish to‘lovdan keyin | A | ha | 0 | — |
| `L05_within_contract` | Bitim sanasi shartnoma amal qilish oynasida | A | ha | 0 | — |
| `L06_payment_within_term` | To‘lov muddatida qilingan | A | ha | 0 | — |
| `L07_new_is_last_day` | Новый faqat snapshotning oxirgi kunida | A | ha | 0 | — |
| `L08_status_form` | Заключен faqat forvard/fyuchers, Ждёт оплату faqat spot | A | ha | 0 | — |
| `L09_no_future_dates` | Snapshot kunidan keyingi to‘lov yoki yetkazish yo‘q | A | ha | 0 | — |
| `R01_contract_seller_matches` | Bitim sotuvchisi shartnoma sotuvchisiga teng | A | ha | 0 | — |
| `R02_contract_attrs_match` | Lot, birlik, auksion, tur va shakl shartnomanikiga teng | A | ha | 0 | — |
| `R03_export_currency` | Eksport USD da, ichki bozor UZS da | A | ha | 0 | — |
| `R04_seller_role` | Sotuvchi sotuvchi rolida, xaridor xaridor rolida | A | ha | 0 | — |
| `R05_self_trade` | Xaridor sotuvchining o‘zi emas | A | ha | 0 | — |
| `R06_region_crosswalk` | Bitim hududi shartnoma va sotuvchi hududiga teng | A | ha | 0 | — |
| `S01_deal_id_format` | Bitim raqami faqat raqamlardan iborat | A | ha | 0 | — |
| `S02_amount_format` | Summa hujjatlashtirilgan formatda | A | ha | 0 | — |
| `S03_start_price_format` | Boshlang‘ich narx hujjatlashtirilgan formatda | A | ha | 0 | — |
| `S04_date_format` | Sana DD.MM.YYYY formatida | A | ha | 0 | — |
| `S05_file_year` | Bitim yili fayl yiliga teng | A | ha | 0 | — |
| `S06_inn_format` | Sotuvchi va xaridor STIR 9 raqam | A | ha | 0 | — |
| `S07_broker_format` | Broker kodi BK + 3 raqam | A | ha | 0 | — |
| `V01_positive_values` | Miqdor, summa va boshlang‘ich narx musbat | A | ha | 0 | — |
| `V02_english_direction` | Ingliz auksioni boshlang‘ich narxdan past yopilmaydi | A | ha | 0 | — |
| `V03_reverse_direction` | Teskari auksion boshlang‘ich narxdan yuqori yopilmaydi | A | ha | 0 | — |
| `V04_delivered_bounds` | Yetkazilgan lot sotib olingandan oshmaydi | A | ha | 0 | — |
| `U01_late_delivery` | Shartnoma muddatidan keyin yetkazilgan | C | yo‘q | 17 805 | Haqiqiy kechikish: barcha ko‘rsatkichlarda qoladi. |
| `U02_same_broker_both_sides` | Ikki tomonda bir broker | C | yo‘q | 4 562 | Bitim broker uchun bir marta sanaladi. |
| `U03_paid_delivery_overdue` | To‘langan, yetkazilmagan va muddat snapshotda o‘tgan | C | yo‘q | 120 | Snapshotdagi ochiq majburiyat; tuzilgan bitim sifatida sanaladi. |

### Moslashtirish (reconciliation)

Tashkilotchi dvigateli tasdiqlagan jami ko‘rsatkichlar va shu snapshotdagi qiymatlar. USD bitimlar reyestrning o‘z (fiktiv) kursi bilan, kasr yarimidan juftga yaxlitlab so‘mga o‘girilgan.

| Ko‘rsatkich | Tashkilotchi | Snapshot |
|---|---|---|
| Bitimlar | 500 000 | 500 000 |
| Bekor qilingan (Аннулирован) | 33 719 | 33 719 |
| USD dagi bitimlar | 6 590 | 6 590 |
| Summa, so‘m (hammasi) | ≈ 220,477 trln | 220 477 157 554 431.87 |
| Summa, so‘m (amalga oshgan) | ≈ 205,739 trln | 205 738 738 879 694.20 |
| A sinf qoidalari (27) buzilishlari | 0 | 0 |
| `U01_late_delivery` | 17 805 | 17 805 |
| `U02_same_broker_both_sides` | 4 562 | 4 562 |
| `U03_paid_delivery_overdue` | 120 | 120 |


Ishonchlilik holati (norm.deals):

| Holat | Bitimlar |
|---|---|
| accepted | 500 000 |

Tahlilchi qarorlari: yo‘q

## Manbadagi bo‘sh qiymatlar (ref.observations)

| Dataset | Bo‘sh (is_missing) | Jami |
|---|---|---|
| narxtahlil_districts | 0 | 81 |
| siat_3780 | 1 325 | 6 806 |
| uzex_monitoring | 0 | 508 |

Mahsulotga ishonchli bog‘lanmagan qatorlar faqat ref.* da qoladi, obs.* ga kirmaydi: yo‘q.

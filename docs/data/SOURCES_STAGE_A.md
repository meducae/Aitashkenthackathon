# Stage A source verification (2026-12-02)

Read from the live public pages on 2026-12-02. The regulatory module stores each legal text it parses with URL,
retrieval time, sha256 and edition date. The facts below are what the pages showed during the check; the registry module
recomputes them from stored text.

## Registry A: exchange-listed goods (PQ-3386)

- Source: [lex.uz/uz/docs/3409608](https://lex.uz/uz/docs/3409608). Presidential resolution PQ-3386 of 14.11.2017,
  in force from 15.11.2017.
- Editions listed: 15.11.2017 … 11.09.2024, 28.12.2024 (newest).
- Amendments cited:
  - PF-5370 (06.03.2018), PF-5497 (01.08.2018), PF-5755 (27.06.2019), PF-6010 (18.06.2020), PF-6075 (27.09.2020);
  - PF-139 (11.09.2024), which amends point 1(b) and the annex;
  - PF-229 (27.12.2024), under which annex item 13 expires on 01.01.2025.
- The single, unnumbered annex lists goods that monopolies and legal entities with at least 50% state ownership
  (and their affiliates) sell on the domestic market **only through exchange trading**, on market principles.
  - 38 numbered positions; position 13 is no longer shown (expired), so 37 names are in force.
  - No HS codes and no units are given.
  - Footnote `*` (items 23-27, cotton products) applies to all sellers regardless of legal form. Footnote `**` (item
    38, silver) is NKMK only.
- Items as published, in Uzbek Cyrillic:
  - 1 Автомобиль бензини · 2 Экстракцион бензин · 3 Дизель ёқилғиси · 4 Полипропилен · 5 Полиэтилен ·
    6 Поливинилхлорид (ПВХ) · 7 Техник олтингугурт · 8 Кўмир · 9 Минерал ўғитлар · 10 Катодли мис ·
    11 Мисли катанка · 12 Иккиламчи алюминий
  - 13 (expired 01.01.2025)
  - 14 Метал рух · 15 Цемент · 16 Цементли клинкер · 17 Шакар · 18 Этил спирти · 19 Буғдой · 20 Арпа (Ячмень) ·
    21 Пахта-толаси · 22 Пахта линти · 23 Ўсимлик ёғи (пахта)* · 24 Экстракция ёғи (пахта)* ·
    25 Пахта чигити шелухаси* · 26 Пахта чигити шроти* · 27 Техник чигит* · 28 Техник мойлар · 29 Ўчоқ мойи ·
    30 Буғдой уни · 31 Омухта ем · 32 Ёқилғи мазути · 33 Суюлтирилган газ · 34 Хўжалик совуни ·
    35 Нефть эриткичи · 36 Нефть битуми · 37 Мис купороси · 38 Кумуш**

## Registry B: socially significant goods (Cabinet of Ministers resolution No. 716)

- Source: [lex.uz/uz/mact/-6321693](https://lex.uz/uz/mact/-6321693). Cabinet of Ministers resolution No. 716 of
  19.12.2022, edition 29.03.2024 (amended by resolution No. 165 of 28.03.2024).
  - The page text was only partly retrieved (39,960 of 71,248 characters). Annex 1 and points 1-8 were fully visible;
    the later stages of Annex 2 and Annex 3 were not.
- Annex 1, "Ijtimoiy ahamiyatga ega mahsulotlar ro‘yxati", 10 goods, industrially produced or imported:
  - 1 Bug‘doy va un · 2 Qolipli non · 3 Mol go‘shti · 4 Parranda go‘shti · 5 Tuxum
  - 6 Paxta yog‘i · 7 Kungaboqar yog‘i · 8 Guruch · 9 Shakar · 10 Sut (qadoqlangan)
  - These match the team's list exactly, so Registry B is **verified from a legal source** (status
    `verified_from_source`), not only a team list.
- Monitoring provisions (corrected 2026-12-02 after an independent verbatim re-read; an earlier summary misplaced
  the definition):
  - Resolution point 8 says only that the competent authority analyses cases of sharp price swings or agiotage
    demand. It defines no window and no threshold.
  - **The definition is in point 3 of the Nizom (regulation) approved by the resolution.** A sharp price swing of
    socially significant goods is a rise over the last 30 days to a level equal to or above the Central Bank base rate
    ("Markaziy bankning asosiy stavkasi"). Cite it as "716-son qaror bilan tasdiqlangan Nizomning 3-bandi", with the
    Nizom's exact title taken from the stored page.
  - Other Nizom points:
    - Point 4: the Cabinet sets the sharp-swing period, up to 6 months.
    - Point 6: regular monitoring uses daily prices formed in markets, shopping complexes, retail chains and exchanges
      ("birjalarda kunlik shakllangan narxlar"), plus statistics, customs data and other lawful sources.
    - Point 18: artificial shortages.
    - Point 24: remedies, including putting goods onto exchange sales and not manipulating prices.
  - The competent authorities are the Competition Committee, its regional departments and the Consumer Rights
    Protection Agency.
  - **Analytical application:** the legal text speaks of the price of the goods; it gives no seller or region
    breakdown. Applying the 30-day rule to each enterprise-product series is the team's analytical application of a
    documented criterion. The signal's method text and the UI say so, and never claim that the law defines it per
    seller. The engine implements it as `sharp_price_swing` and needs the CBU base-rate history
    (`reg.reference_rates`, stored with source and date).
  - Edition verified (session `data`, 2026-12-02): the official Cyrillic page (lex.uz/uz/docs/6321693) lists
    21.12.2022, 29.03.2024 and **16.12.2025** (Cabinet resolution No. 791 of 15.12.2025, newest). No. 791 amends point
    18 of the second Nizom (Annex 2) only; the goods list and point 3 keep the No. 165 wording. The stored and verified
    edition is 16.12.2025, retrieved 2026-12-02 with sha256 (`data/reference/regulatory/manifest.json`).
  - Structure, read from the full text: the resolution's Annex 1 *is* the Nizom; the list of ten goods is **Annex 1 to
    that Nizom**. lex.uz has no Russian text of resolution 716.

## uzex.uz public data

- **robots.txt** (both hosts):
  - Allowed: `/WeeklyQuotes`, `/Home/Monitoring`, `/Servis`, `/Trade/ContractsSumNew`, `/Trade/List`.
  - Disallowed: `/Trade/Offer*`, `/Trade/OffersSum*`, `/Search/Index` and others. So the "Birja savdolariga qo‘yildi"
    lot pages (offered supply) must not be crawled.
- **Data use:** the footer says data used from the site must link to www.uzex.uz. Attribution is shown on every surface that uses it.
- **Price-level monitoring** `uzex.uz/home/monitoring?contractid=<id>&start=YYYY-MM-DD&end=YYYY-MM-DD` (exclusive end):
  - Per listing date: "Minimal narx" and "Maksimal narx" in UZEX, with the seller embedded in the contract name.
  - The source does not say whether these are transaction or offer bounds, so they are stored as price types
    `range_min` / `range_max` and are never averaged.
  - A public listing of contract ids exists: `/Trade/ContractsSumNew` (see the follow-up below). The monitoring page
    itself states no unit; the listing does.
  - Fuels, oils, polymers, cotton products and sugar have moved to the spot system (`spot.uzex.uz`, not yet checked).
  - Configured contracts: 17065 (Angren Shakar) and 2374 (Xorazm Shakar), TS-2 sugar in 50 kg bags.
  - Only the open 4-week window is used. The 2024 file fetched on 2026-12-02 left the repository on 2026-12-03
    (README decision 13, `data/reference/SOURCES.md`).
- **Weekly quotes** `uzex.uz/WeeklyQuotes`:
  - Product, current price, change and % change, per week, domestic and export; paginated, with a PDF per import.
  - The price unit is not stated in the table header.
  - Only the last 4 weeks are public. Longer history is a paid subscription (`/Servis`: 12, 24 months or all data).
- **Not available publicly:** per-seller offered and sold volumes (paid Servis templates) and start-versus-final auction
  prices. The surveillance engine computes these indicators only where such data exists, which today means only the
  synthetic registry in evaluation mode.

## Consequences for the plan

- Observed seller-level daily data today is two sugar sellers, 2024, as daily min and max. It is enough to run the
  daily matrix, the episodes and the 716 sharp-swing rule on real data. It is too few owners for a group screen, which
  needs at least three independent owners.
- More observed exchange series need contract ids from a legitimate public listing or from the analysts themselves.
  The adapter takes a list of contract ids as configuration, invents no ids and respects robots and attribution.
- `spot.uzex.uz` price ranges still need a check before an adapter is written (robots.txt answered 502 on three
  checks on 2026-12-02; the checklist is in `LIVE_REFRESH.md`).

## Follow-up checks (2026-12-02, data session)

Each item below was read from the live page or from a copy saved during the check; the adapters named are in
`server/src/xray/modules/sources/adapters/`.

- **Contract listing** `uzex.uz/Trade/ContractsSumNew?page=N&status=1&length=1000` (robots.txt allows it):
  - columns `Shartnoma raqami`, `Nomi`, `Lot`, `O'lchov birligi`, `Bazis narxi`, `Omborning joylashuvi`;
  - 1,000 rows per page; 10 pages were seen on 2026-12-02, but the collection of 2026-12-03 found more than 30
    (30,000 contracts); the seller is embedded in the name;
  - it is the only public statement of a contract's unit (`тонна`, `литр`, ...) and lot. A monitoring price is the
    price of one lot: it becomes a unit price only where the listing states both, and otherwise stays a lot price under
    its own contract, "birlik ko‘rsatilmagan" (`DAILY_COLLECTION.md`, "Monitoring prices are lot prices");
  - contract ids for monitoring are still chosen by analysts (`uzex_monitoring` config `contract_ids`); no id is
    derived automatically and none is invented. Adapter `parse_contracts_html`.
- **Weekly quotes** `uzex.uz/WeeklyQuotes?importId=N&page=P&length=L`:
  - the `ImportId` select lists the import periods, one per week and segment (`Внутренние`, `Экспортные`); page
    lengths 10, 25, 50 or 100;
  - columns `№`, `Tovar nomi`, `Joriy narx`, `Narx o'zgarishi`, `O'zgarish, %`, `Boshlanish sanasi`, `Tugash sanasi`;
  - **unit rule:** the table states no unit. A unit is taken only when the product name ends with one (`(litr)`,
    `(kg)`); every other row is stored as "birlik ko‘rsatilmagan" and is never converted. The sample page gave 10 rows,
    some in litres, the rest without a unit;
  - stored as price type `exchange_quote`, product level, never mixed with seller ranges. Adapter
    `parse_weekly_quotes_html`;
  - **name key:** a quoted name is keyed without spaces or punctuation (`spec_key_text`; a decimal separator between
    digits stays `.`), so a cosmetic respacing keeps one series. From 02.11.2026 uzex.uz wrote "Bug‘doy uni2 nаv" for
    "Bug‘doy uni 2 nаv" and "univitaminli" for "uni vitaminli" (1 nav, 1 nav Forvard, 2 nav). The label stays the
    verbatim name of each week.
- **spot.uzex.uz:** the home page and robots.txt both answered `502 Bad Gateway` (nginx) on two attempts, and robots.txt
  again at 15:33 (third check). No adapter is
  written; sugar and the other goods that moved there have no observed seller-level series after the move (contract
  17065 shows no monitoring rows for November 2026).
- **narxtahlil.uz:** robots.txt disallows `/api/`, which is where the weekly Excel files are served. They are not
  fetched; a stored copy is read (source `narxtahlil_districts`, manual upload). The files state no unit, so prices are
  stored as "birlik ko‘rsatilmagan".
- **SIAT dataset 3780:** the metadata page `siat.stat.uz/data/3780/` states "O‘lchov birligi: 1 kg so‘mda". Items whose
  name says `(1 litr)` or `(10 dona)` are in that unit. Empty and zero cells are missing values (1,325 cells), never
  prices. The CSV is fetched from `api.siat.stat.uz/media/uploads/sdmx/sdmx_data_3780.csv`.
- **CBU daily rate** `cbu.uz/uz/arkhiv-kursov-valyut/json/USD/YYYY-MM-DD/`: one object with keys `id`, `Code`, `Ccy`,
  `CcyNm_RU`, `CcyNm_UZ`, `CcyNm_UZC`, `CcyNm_EN`, `Nominal`, `Rate`, `Diff`, `Date`; for 2026-11-27 the rate was
  12002.10 UZS per USD. On a non-trading day the object carries the date of the rate in force.
- **robots.txt semantics:** uzex.uz's file has an `Allow: /` group before the `Disallow` group, both for `*`. Python's
  `urllib.robotparser` reads only the first `*` group and would allow `/Trade/OffersSum`; the client applies RFC 9309
  (groups merged, the longest rule wins) and never requests `/Trade/Offer*` whatever the file says.

# Daily collection of uzex.uz and CBU data (installed 2026-12-03)

uzex.uz keeps two kinds of page open for a short time only:
- the deal register (`/Trade/List`) for about one week;
- the price monitoring pages (`/home/monitoring`) for 28 days.

Older monitoring data is a paid subscription. Every day nobody collects these pages is a day of history lost
(Workflow B).

The application never schedules the collector itself. On 2026-12-03 the user installed a launchd agent that runs it
every day at 06:30 Tashkent time (see [Schedule](#schedule-installed-2026-12-03) below).

```sh
cd server
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily          # queue job source.daily (one queued or running)
XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily --wait   # collect in this process, print the result
uv run xray snapshot build --wait                                  # new data reaches screens via a snapshot
```

`xray sources daily` queues a collector unless one is already queued or running. If a collector failed or was
cancelled, it can be queued again the same day. A job collects for the Tashkent day on which it runs.

## What it runs

The collector runs `fetch.DAILY_SOURCES` in order, through one polite client, so the one-request-per-second limit
per host holds across all sources. Each source gets its own ingestion run, as `xray sources refresh` would create.

| Order | Source | Requests | When |
|---|---|---|---|
| 1 | `cbu_rates` | one JSON per day after the checkpoint | every day |
| 2 | `uzex_contracts`, listing | `/Trade/ContractsSumNew?page=N&status=1&length=1000` until a short page (at most `listing_max_pages`, 80) | when the last complete listing is at least `listing_every_days` (7) old |
| 2 | `uzex_contracts`, deal register | `/Trade/List?page=N&status=1&length=1000` until a short page (at most 15) | when the last complete register is at least `register_every_days` (3) old |
| 3 | `uzex_monitoring` | one page per contract, the open window only (`LIVE_REFRESH.md`) | every day |
| 4 | `uzex_weekly_quotes` | the `/WeeklyQuotes` index, then the pages of imports not fetched before | every day |

A pass is complete when pages 1..N were all stored and page N was short (checkpoint `listing_complete`,
`register_complete`). A pass with a missing page is repeated the next day.

Monitoring covers two groups of contracts:
- **Configured ids** (`contract_ids`): fetched every run.
- **Discovered ids:** published by the exchange in its deal register.
  - Each traded within the last 28 days (`discover_traded_within_days`).
  - Each grade maps to a product with a non-rejected mapping on an in-force entry of the current Registry A edition
    (`discover_registry` = `exchange_listed`). Expired position 13, rolled steel, is excluded.
  - Each is requested at most once per `refetch_days` (7). A failed request counts too, so an id without a monitoring
    page waits like the others instead of taking the cap every day. Ids never requested come first, then the oldest
    request, at most `max_discovered_per_run` (150) per run (checkpoint `attempted`; `fetched` is the last stored
    page).
  - Capacity:
    - Up to 150 × 7 = 1,050 contracts: each gets one page a week, and that page covers its whole 28-day window.
    - More contracts: the rotation slows to one page every ⌈N / 150⌉ days per contract. No price day is lost while
      that gap stays within 21 days (N ≤ 3,150): each page covers the open 28 days, back past the previous fetch
      with a week to spare.
    - 717 contracts qualified on 2026-12-03.

No contract id is invented: every id comes from the configuration or from a page the exchange published.

A source that fails is recorded: its ingestion run says `failed`, and the collector's result gives its status. The
next source still runs. Cancelling the job stops the collector. One refresh per source runs at a time, held by a
PostgreSQL session advisory lock:
- A source whose lock is held is reported `not_run` (`refresh_running`), and no run row is written.
- A manual `source.refresh` job that starts during the collector fails with `refresh_running` after the worker's two
  retries (15 s, 30 s). Run it again after the collector.

## Source and robots evidence (checked 2026-12-03)

- **robots.txt:** `https://uzex.uz/robots.txt`, HTTP 200, 382 bytes, sha256
  `09fbb2bc46c6c49f86b769a75d74cced14a0c240500ee1556d7ce6dbb7937f9c`.
  - It opens with `User-agent: *` / `Allow: /`.
  - Disallowed: `/Trade/Offer`, `/Servis/Cabinet`, `/Servis/CabinetOld`, `/Servis/CabinetAll`, `/Search/Index`,
    `/page`, `/Login`, `/Tps/TpsDetails`, `/Edit`, `/Delete`, `/Create`, `/id`, `/Account`, `/Trade/OffersSum`.
  - None of the collector's paths (`/Trade/List`, `/Trade/ContractsSumNew`, `/home/monitoring`, `/WeeklyQuotes`)
    starts with a disallowed prefix.
  - `?page=` is a query, not the `/page` path.
  - The client checks robots.txt again on every request and redirect hop.
  - `/Trade/Offer*` is refused in code, whatever robots.txt says.
- **Data use:** the uzex.uz footer requires a link to www.uzex.uz wherever its data is used. Every surface shows it.
- **Deal register**, measured at about 01:30 on 2026-12-03:
  - 8 pages of 1,000 rows, page 8 has 426 rows: 7,426 deals from 26.11, 27.11, 30.11, 01.12 and 02.12.2026
    (5 trading days).
  - 1,220 distinct contracts.
  - Page size about 1.0 MB, about 7.5 MB per full pass.
  - Parser findings: 88 rows have no grade (recorded as `invalid_record`). 79 rows use units outside the adapter's
    list (`грамм` 46, `декалитр` 32, `погонный метр` 1), recorded as `unknown_unit` and not guessed.
  - Contracts by mapped product: wheat 372, diesel 152, ammonium nitrate 72, cement 56, rebar 35, urea 31, LPG 29;
    copper cathode, feed, bitumen, gasoline and barley 1 each. 468 contracts map to no catalogue product.
  - Without rebar (expired position 13), 717 contracts qualify for discovery.
  - The value column is never read: the page does not say whether it is a unit price or a deal total.
- **Contract listing:** page 1 of `ContractsSumNew` (length 1000) has 1,000 rows, 0.9 MB.
  - The first collection (2026-12-03) stopped at the old cap of 30 pages with all 30,000 rows full, and the pager on
    page 30 shows pages up to 34. So the listing is longer than 30 pages. The cap is now `listing_max_pages` (80); a
    new key reaches sources seeded earlier, whose stored config keeps `max_pages`.
  - Only 27 of the 152 monitored contracts were among those 30,000 rows. The listing is the only open page that
    states a contract's lot, so the full pass matters for monitoring (below).
- **Monitoring prices are lot prices** (verified 2026-12-03 against the register's deal values, which are value and
  quantity):

  | Contract | Listing lot, unit | Deal value ÷ quantity | Monitoring price |
  |---|---|---|---|
  | 57080 urea | 1, тонна | 54 013 080 ÷ 12 t = 4 501 090 per t | 4 501 090 |
  | 54749 cement | 1, тонна | 315 449 500 ÷ 500 t = 630 899 per t | 630 899 |
  | 413682 cement (bulk) | not in the stored listing; register: тонна | 28 053 000 ÷ 55 t = 510 054.5 per t | 28 053 000 (one 55 t lot) |
  | 409213 urea | not in the stored listing; register: килограмм | 1 350 027 ÷ 300 kg = 4 500.09 per kg | 450 009 (100 kg) |
  | 97172 urea | not in the stored listing; register: килограмм | 27 610 902 ÷ 6 000 kg = 4 601.817 per kg | 460 181.70 (100 kg) |

  - Rule: a monitoring price becomes a price per unit only where the listing states both the unit and the lot
    (price ÷ (lot × unit factor)). Otherwise it stays the published lot price under a key of its own contract, with
    the unit "birlik ko‘rsatilmagan", and is never compared with another contract. No unit and no lot is assumed.
  - The register states the unit but no lot. A newer register row keeps the listing's lot only while the unit is the
    same.
  - Two contracts of one seller under one key with different prices on the same day are `conflicting_price`: both
    rows are quarantined and not eligible, never averaged.
  - Every build checks for consecutive observations of one series from two contracts that differ ten-fold or more,
    and notes them in the dataset (`mixed_contract_jumps`).
  - Before this rule, the kg contracts were read as per tonne at 450 million so‘m beside 4.5 million (Workflow B,
    snp_20261202T211902_36c47d: +10 126 % and +4 346 % "rises").
- **Sellers named before their legal form** (`..., "Navoiyazot" AJ`, `Пшеница 3-класс DJURAYEV DJURA BIZNES MCHJ`):
  - Until 2026-12-03 the seller was read as the bare form (`AJ`, `MCHJ`). Those fold to an empty entity key, so 14
    monitored contracts of 8 sellers (urea, cement, wheat, LPG) were one entity with an empty id.
  - Now the seller is the quoted name before the form, or the run of capitalised Latin words before it, with the form.
  - Where neither is there (a Cyrillic name, `Мега Лидер МЧЖ`), or nothing of the specification would be left, the
    seller is unknown and each contract is an entity of its own. Nothing is guessed.
  - Over the 26,285 stored contract names, 1,584 changed, all of them bare-form cases; 135 stay unknown. No product
    mapping changed.
- **Monitoring:** one page (wheat contract 60732, the open window) is about 73 KB and took 1.4 s.
- **Shared contract ids:** register and monitoring use the same contract numbers.
  - Register contract 60732, "Пшеница 3 класс" (deal on 26.11.2026), opens
    `/home/monitoring?contractid=60732` as "Пшеница 3-класс Инвест агро файз чорва ф/х", with prices on 16.11, 19.11
    and 26.11.2026.
  - The monitoring name adds the seller.
  - One contract was checked, not all.

## Terms of use (checked 2026-12-03)

Read-only checks, at most one request per second with a generic User-Agent, on 2026-12-03 between 01:54 and 01:56
Tashkent time.

The HTML pages carry dynamic markup, so a page's sha256 identifies the copy read here, not the page for all time.
Translations from Uzbek are ours.

| Document | URL | sha256 |
|---|---|---|
| Home page (the footer is on every page) | https://uzex.uz/ | `02c89186bc70a8ac3e07b90e9445b4252c2567ace4373c07d137be5509455b19` |
| "Axborot xizmatlari", the paid data product | https://uzex.uz/Servis | `285228213804905b8b19b138adbb04d13c47c50f839c6c89e3468d563bf84944` |
| Price monitoring index | https://uzex.uz/Home/Monitoring | `41717bf822aba8d7aa7bb113698656b192ba73676b79003996539c1baea6ca63` |
| Exchange trading rules, the edition amended per the Supervisory Board of 01.06.2026 (PDF, 55 pages, linked from https://uzex.uz/fr/pages/about-documents) | https://old.uzex.uz/files/uploads/биржа-савдолари-коидалари-01-06-2026-холатига-3.pdf | `8850905f88fb62d7fafb5b3e980eb522d2867211c33fce75c972d41065430dff` |
| Public offer for the exchange's platforms (PDF, linked from https://uzex.uz/fr/pages/clearing-public-offer) | https://old.uzex.uz/files/uploads/oferta-uzb.pdf | `f297f45299d5b5f75f7cb3ca92c05bac720445627d8356732252970b1ad8f8ab` |
| Information policy rules, 2016 (PDF, linked from https://uzex.uz/fr/pages/other-documents) | https://old.uzex.uz/files/uploads/збекистон-республика-товар-хомаш-биржасининг-ахборот-си-сати.pdf | `9d42ac410602bda36071ecb13ee3bb6e0d744111cb32f4792afba401635996c5` |

old.uzex.uz has no robots.txt (HTTP 404), so nothing there is disallowed. The footer's "Ommaviy oferta" link points
to `/pages/fr/clearing-public-offer`, which falls under the `/page` prefix that robots.txt disallows. The same page
was read at `/fr/pages/clearing-public-offer` instead.

What the documents say:

- **Attribution.**
  - Footer, every page: "Saytdagi ma'lumotlardan foydalanilganda www.uzex.uz veb-saytiga havola qilish majburiy."
    In English: "When the site's information is used, a link to the www.uzex.uz website is mandatory."
  - Information policy, item 14(ц), in its list of what the official site must carry: "ахборот материалларидан
    иборат бўлган жамият корпоратив веб-сайтининг бошқа шахслар томонидан фойдаланилганида, ушбу веб-сайтга
    маълумот учун мурожаат". In English: "when the company's corporate website, consisting of information materials,
    is used by other persons, a reference to this website".
- **Reuse of open information:** trading rules, section XIII "Биржа савдолари тўғрисидаги ахборотни ошкор этиш
  тартиби" (procedure for disclosing information on exchange trading).
  - 196: "Биржа биржа савдолари ва уларнинг натижалари бўйича ахборотни ошкор этилишини таъминлайди." In English:
    "The exchange ensures disclosure of information on exchange trading and its results."
  - 197: "Биржа ўзининг веб-сайти орқали очиқ ахборотдан эркин фойдаланиш имкониятини таъминлаши шарт." In English:
    "The exchange must provide the possibility of free use of open information through its website."
  - 198: "Биржа Бошқаруви биржа савдолари иштирокчилари, шунингдек, савдоларда иштирок этмайдиган ташкилотларга
    ахборот хизматини кўрсатишнинг шартлари ва тарифларини мустақил белгилайди." In English: "The exchange's
    Management Board independently sets the terms and tariffs of information services for trading participants and
    also for organisations that do not take part in trading."
  - 199: the exchange publicly discloses the quotation sheet (goods offered for trading), the weighted average prices
    of exchange goods, information on exchange members with contacts, and its tariffs.
  - 206: "Биржа битими тўғрисидаги ахборот (биржа товарининг миқдори, котировкаси (баҳоси), биржа битими тузилган
    санасидан ташкари) учинчи шахсларга ошкор қилинмайди." In English: "Information on an exchange deal (other than
    the quantity of the exchange good, its quotation (price) and the date the deal was concluded) is not disclosed to
    third parties."
    - 201 lists the deal content that is a commercial secret, except the product name, quantity, price, time and
      the members who concluded it.
    - The public deal register (`/Trade/List`) shows the deal date, deal and contract numbers, price, grade,
      quantity, unit, contract type and execution status. It names no member.
  - Interpretation: the rules' first page says disputes over interpretation follow the Russian text. The Uzbek
    Cyrillic text was read here.
- **The free 28-day window and the paid history.**
  - Monitoring index notice: "Eslatma Tovarlarning narx diapazoni bo‘yicha so‘nggi 4 haftalik ma’lumotlar barcha
    foydalanuvchilar uchun ochiq. 4 haftadan avvalgi ma’lumotlar pulli obuna asosida taqdim etiladi. Obuna bo‘lish
    uchun so‘rov yuboring. Mas’ul xodimlar Siz bilan bog‘lanib, shartnoma taqdim etadilar." In English: "Note: the
    last 4 weeks of data on goods' price ranges are open to all users. Data older than 4 weeks is provided on a paid
    subscription. Send a request to subscribe; the responsible staff will contact you and provide a contract."
  - `/Servis`: "Mazkur sahifada barcha foydalanuvchilar uchun 4 haftalik ma'lumotlar ochiq e'lon qilinadi. Bir oydan
    ko`p bo`lgan davr uchun maʼlumotlarni olish yuzasidan axborot xizmatiga obuna boʼlish uchun quyidagi havola orqali
    soʼrov yuborishingiz mumkin". In English: "On this page 4 weeks of data are published openly for all users. To
    obtain data for a period longer than one month, you may send a request to subscribe to the information service
    through the link below."
  - The products sold:
    - weekly quotations;
    - lowest and highest prices (by our reading, the range the monitoring pages show);
    - offered and sold quantities and average sale price by seller;
    - the deal register by seller name and region. The public `/Trade/List` names no seller, so the seller and
      region are only in the paid copy.
  - Tariffs, VAT included, each for 6 months of access:

    | Package | Data | Price |
    |---|---|---|
    | "Standart" | the last 12 months | 922 880 so‘m (USD 120 for non-residents) |
    | "Unversal" | the last 24 months | 1 845 760 so‘m (USD 240) |
    | "Premium" | all data | 3 691 520 so‘m (USD 500) |

  - The subscription's own terms were not found on the site. The monitoring notice says staff provide a contract
    on request.
- **Public offer:** a contract for "Ishtirokchi", a participant who accepts it.
  - Acceptance is by registering (for example `https://id.uzex.uz/register`) or by an ERI sign-up confirming
    consent, by sending an application, or by acts on a platform such as bidding (3.1).
  - The collector registers, signs and bids nowhere, so it is not a participant.
  - Among the exchange's rights (4.1) the offer lists the right to "statistik va analitik ma’lumotlarni umumlashtirish
    va e’lon qilish (maxfiy ma’lumotlarsiz)". In English: "to summarise and publish statistical and analytical data
    (without confidential data)".
  - Its confidentiality clause (8.1) binds the contracting parties.
- **Automated access:** nothing was found beyond robots.txt. No page or clause mentions crawling, scraping, request
  rates or automated clients.

Where else we looked, finding no terms of data use:
- `/fr/pages/download-files`, `/fr/pages/other-documents`, `/fr/pages/online-exchange-trades-tariff` (trading
  tariffs only);
- the footer and menu links of the home page;
- the deal register page (no data-use notice beyond the footer).

Not read: the site's Russian and English versions, and the other PDFs (clearing, listing, membership rules).

For the user's decision (not a legal conclusion):
- The collector keeps copies of pages that uzex.uz publishes openly to everyone. Rule 197 promises free use of open
  information through the website.
- The footer makes the link mandatory. The catalogue carries `Manba: www.uzex.uz` (`UZEX_ATTRIBUTION`) into the
  dataset notes and the results' `source_url`. Whether every surface and export shows it was not checked in this
  pass.
- Kept day after day, those copies become a history older than 4 weeks, which uzex.uz sells as a subscription.
  Rule 198 lets its Management Board set the terms and tariffs of that service.
- The 4-week notice is on the monitoring index and `/Servis`. The deal register (`/Trade/List`) and the quotation
  sheet (`/Trade/ContractsSumNew`) pages carry no such notice (copies of 2026-12-02 searched).
- No text found forbids keeping copies of open pages, and none expressly allows building that history.
- Options:
  - run the collector as prepared;
  - ask uzex.uz first, by phone (71) 207-00-33 or via the subscription request form;
  - subscribe;
  - keep only the open 28 days.

### Decision (2026-12-03)

The user's words, relayed verbatim by the supervisor session: "a — faqat oxirgi 28 kun biz tarihni ham ozimizda
saqlab qolishimiz mumkin buni yangi yechim sifatida berishimz mumkin loyiha hackathonda o'rin olsa unday kelishuvlar
keyin bo'ladi". In English: "a: only the last 28 days; we can keep the history ourselves too, and offer that as a
new capability; if the project places in the hackathon, agreements like that come later."

What follows from it (lead decision 54):
- The collector runs daily (installed, see below).
- Analyses and screens default to the open window, the last 28 days.
- Raw pages and observations older than 28 days are kept, not deleted. They are the platform's own accumulated
  history.
- "Manba: www.uzex.uz" with its link goes on every surface and export that shows uzex.uz data, as the footer
  requires.
- Permission or an agreement with uzex.uz is to be sought later, if the project places. Until then the clauses
  above stand as recorded.
- Not done yet: the 28-day default window in the analyses, and a check that every uzex.uz surface shows the link.

## Request budget

| Item | Requests | Data |
|---|---|---|
| `cbu_rates` | 1 a day | under 1 KB |
| deal register | 8–9 every third day | about 7.5 MB |
| contract listing | at least 35 a week (the length is known after the first complete pass) | at least 32 MB |
| monitoring, configured | 2 a day | about 0.15 MB |
| monitoring, discovered | 150 a day in the first 5 days, then about 717 / 7 ≈ 103 a day (cap 150) | at most about 11 MB a day |
| weekly quotes | 1 index a day, about 25 pages once a week (2 imports × 12–13 pages of 100) | small |

- **Busiest day:** about 230 requests. At one request per second plus the response time (0.6–1.4 s each), that is
  4–7 minutes.
- **Typical day:** about 110 requests.
- **Storage:** about 15 MB of raw pages a day on average, roughly 0.45 GB a month:
  - the register, 7.5 MB every third day;
  - the listing, at least 32 MB a week;
  - about 103 monitoring pages of 73 KB a day.

  Identical bytes are stored once, but a monitoring page gains rows every day, so its copies rarely match.
- **Snapshot build cost:** the build parses every stored `uzex_contracts` page for units, so build time grows slowly
  with the number of stored listing and register pages.

## Schedule (installed 2026-12-03)

The user installed the agent by hand on 2026-12-03. The session's own attempt to load it was refused by the
permission classifier, so the user ran the commands. The supervisor session checked that the installed file is
byte-identical to the one below, and that `launchctl print gui/$UID/uz.xray.sources-daily` shows it loaded at Hour 6,
Minute 30. The first scheduled run is at 06:30 the next morning.

- Label: `uz.xray.sources-daily`.
- File: `~/Library/LaunchAgents/uz.xray.sources-daily.plist`, a user agent, not root.
- What it runs: `uv run xray sources daily --wait` in the main checkout's `server/`, which is on `platform/v1`.
- Log: `var/log/sources-daily.log` (gitignored; launchd appends).
- Settings: `XRAY_ALLOW_NETWORK_SOURCES=true` is the only value in the plist. Everything else comes from the
  defaults and `server/.env`, as for the API. No secret is in the plist or on a command line.
- Timing: the machine's time zone is Asia/Tashkent (`/etc/localtime`). If the Mac sleeps through 06:30, launchd runs
  the job when it wakes. If the Mac is powered off, that run is missed and the next day's run catches up: monitoring
  keeps a 28-day window, and the register is due every third day.
- Needs: the dev PostgreSQL (`infra/docker-compose.dev.yml`, port 54330) running at 06:30. Without it, the run fails
  and the log says so. The worker is not needed with `--wait`.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>uz.xray.sources-daily</string>
  <key>ProgramArguments</key>
  <array>
    <string>/opt/homebrew/bin/uv</string>
    <string>run</string>
    <string>xray</string>
    <string>sources</string>
    <string>daily</string>
    <string>--wait</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/mac/Desktop/COMPETITION-XRAYAI/server</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>XRAY_ALLOW_NETWORK_SOURCES</key>
    <string>true</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>6</integer>
    <key>Minute</key>
    <integer>30</integer>
  </dict>
  <key>RunAtLoad</key>
  <false/>
  <key>ProcessType</key>
  <string>Background</string>
  <key>StandardOutPath</key>
  <string>/Users/mac/Desktop/COMPETITION-XRAYAI/var/log/sources-daily.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/mac/Desktop/COMPETITION-XRAYAI/var/log/sources-daily.log</string>
</dict>
</plist>
```

Rollback (the user runs it; changes to the agent go through the user):

```sh
launchctl bootout gui/$(id -u)/uz.xray.sources-daily
rm ~/Library/LaunchAgents/uz.xray.sources-daily.plist
```

Collected data stays in PostgreSQL and `var/objects` after a rollback.

### First collection (by hand, 2026-12-03 02:07–02:11 Tashkent)

Run from the main checkout with `XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily --wait`. It exited 0, and
its log is `var/log/sources-daily-manual-2026-12-03.log`.

| Source | Run | Requests (ok) | New files | Rows read | Record errors |
|---|---|---|---|---|---|
| cbu_rates | succeeded | 1 (1) | 1 | 1 | 0 |
| uzex_contracts | succeeded (listing and register both due) | 38 (38) | 38 | 37 455 | 217 |
| uzex_monitoring | succeeded | 152 (152) | 152 | 717 | 0 |
| uzex_weekly_quotes | succeeded | 1 (1) | 0 | 0 | 0 |

- No request failed, and none was refused by robots.txt.
- Monitoring discovery:
  - in-force Registry A covers 19 products;
  - the register lists 1 220 contracts, of which 717 traded within 28 days;
  - this run asked for 150 of them (the per-run cap) plus the 2 configured ids;
  - the rest rotate in over the following runs.
- Weekly quotes: the checkpoint already holds the newest weeks, so no new week was published since the last import.
- The 217 contracts record errors:
  - 129 are units the catalogue does not map yet: декалитр 70, грамм 53, погонный метр 4, сантиметр 1, рулон 1. The
    decalitre rows are the ethyl spirit position, already on the list of new mappings.
  - 88 are `invalid_record` "kutilmagan qator" (unexpected row): 167 errors are in register pages and 50 in listing
    pages.
  - They are held back as record errors; the rest of each file is ingested.

Snapshots are not built or promoted by the collector; the lead's build makes the new data visible.

## The live server: uzex.uz is collected on the Mac (2026-12-03)

**Finding.** The server's first collector run (13:28–17:12 UTC) succeeded for `cbu_rates` and failed for the three
uzex.uz sources with `ConnectTimeout` on `https://uzex.uz/robots.txt`.
- From the dev Mac (an Uzbek address) the same robots.txt answered HTTP 200 in 0.16 s at 22:38 Tashkent, and the Mac's
  runs have no timeouts.
- uzex.uz, or its upstream, drops connections from the server's address. Nothing in the client causes it, and nothing
  is done to work around it from the server.

**Route since 2026-12-03 (the supervisor's Fix A).**
1. The Mac collects uzex.uz as before: the LaunchAgent at 06:30, or by hand with
   `XRAY_ALLOW_NETWORK_SOURCES=true uv run xray sources daily --wait` from the main checkout's `server/`.
2. `var/uzex-stage/stage_uzex.py OUT_DIR --since <newest received of the previous batch>` copies the new raw files:
   - only files the collector fetched (never uploads), for `uzex_contracts`, `uzex_monitoring` and
     `uzex_weekly_quotes`, received within the open 28-day window (decision 13);
   - it checks each object against its sha256 and writes `files/`, `manifest.tsv` (source, sha256, path) and
     `ingest_stage.py`.
3. On the server, inside the container, from the batch folder: `python ingest_stage.py manifest.tsv`. It verifies every
   sha256 before ingesting anything; a file already stored is recorded as a duplicate. Then `xray snapshot build
   --wait` and the surveillance run.
4. The server's own timer (06:45 Tashkent) runs `xray sources refresh cbu_rates --wait`, the snapshot build and the
   surveillance run. It sends no request to uzex.uz.

The first batch under this route was `var/uzex-stage/batch-20261203-2253`: 246 files, from a Mac collection at
22:49–22:53. On the server: monitoring 153 succeeded, contracts 31 succeeded and 49 partially succeeded, weekly quotes
13 succeeded. The partial contract files are rows in grams (`unknown_unit`), as on the Mac.

**Proxy option.** Routing the server's outbound HTTPS through an Uzbek address the user controls (httpx honours
`HTTPS_PROXY`) is the user's decision. It is not configured.

**What the client does now.**
- **An unreachable host fails fast.** When every connection attempt to a host fails (connect timeout or connect
  error, after the retries), that host's later requests in the same pass fail at once, without a request. The daily
  pass shares one client, so all uzex.uz sources stop within seconds instead of 3h44m.
- **Errors in Uzbek.** A transport failure is stored in Uzbek with the exception type in brackets, e.g. «serverga ulanib
  bo‘lmadi: javob kutish vaqti tugadi (ConnectTimeout)».
- **Orphaned runs are closed.** A refresh that holds a source's lock closes that source's runs still marked `running`
  (left by a process stopped mid-run) as failed, with a note.

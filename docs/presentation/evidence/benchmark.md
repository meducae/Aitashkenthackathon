# Evidence: operational workflow benchmark (directive 14 §18)

**Internal workflow benchmark, run by the development team (the xray-accept06 Claude Code session).** No Competition
Committee analyst took part. Nothing here is stakeholder validation or a claim of institution-wide time savings.
The manual completion time needs a person and is **open** (§5).

## 1. Task and data

- **Task**, as directive 14 §18 gives it: for a selected sugar price movement, find the start date, the consecutive
  increases and the magnitude.
- **Data:** real narx.stat.uz weekly retail averages («hudud va tuman o‘rtacha narxlari (haftalik)»), nine files
  `narxtahlil-2026-09-30.csv` … `narxtahlil-2026-11-25.csv`. The SHA-256 prefixes, oldest first, are e401ed81acc3,
  ca29b955bcc9, 8a1e6bdbbeb4, 8803d324ae69, 480498af16f4, 017b73f47f21, 6b814ec2fbef, 943c22bc6791 and 6da1e8441ca0.
  The last three match the hashes the platform shows on /hududlar. The files are read in place and never committed.
- **Why districts, not an enterprise:** real sugar has no seller-level rows. uzex.uz monitoring has no sugar in its
  open window, and the TS-2 quotes are product-level, with one +0,21 % step (demo.md §7, Step A). The sugar task is
  therefore run on districts.
- **Second example:** uzex.uz contract 424896, which is real and enterprise-level but not sugar (§4).
- **Rule for an increase:** the next observed week is higher after rounding to whole so‘m, with halves going to the
  even number (the platform's display rule). The magnitude runs from the value before the first increase to the last
  increased value.

## 2. The two workflows

| | Manual (protocol, counted, not observed) | Platform (scripted on the live demo) |
|---|---|---|
| Collect | Download the 9 weekly CSVs from narx.stat.uz (9) and open each (9) | Sign in with one tap as «Tahlilchi (hakam)» (1) |
| Select | Filter product = Shakar and the district's SOATO in each file (18) | «Mahalliy bozorlar» (1), the region (1), the district (1) |
| Organise | Copy each week's value and date into one sheet (9) | Not needed: the sheet shows the selected district's week, its previous week and the change |
| Calculate | 8 change formulas (8) | Not needed: the change is shown for each week |
| Identify | Scan for the run (1), compute the magnitude (1) | Step the date strip back 8 weeks (8) and read the value and ▲/▼ each time |
| Evidence | Keep the file names and line numbers by hand | Shown per week: file, line, SHA-256 and the unaltered source row |
| **Operations** | **55** for the first district; 37 for each further district in the same open files | **12** with sign-in, 11 without; 9 by direct URL plus the 8 steps |

The manual workflow is reproduced by a script that performs the same filter, alignment and difference steps:
`manual.py` and `raw.py`, with outputs `manual.json` and `raw.json`. It gives the reference answer, and the platform
is checked against it with `compare.py`. The platform script `platform.mjs` drives Chrome with Playwright 1.65.2.
It opens `/hududlar?region=…&district=…`, presses ← on the checked radio of «Kuzatuv sanasi» eight times, and reads the
value, date and change each time. Scripts and raw outputs are in `var/f2/accept06-bench/` on the team machine (not
committed). The platform does **not** compute the run for a district series: the analyst still reads 9 values. It
does collect, align, round and compute the change, and it keeps the source line for each week. Automatic episodes
(start, number of increases, total R) exist only for uzex.uz monitoring contracts (§4).

## 3. Results: four sugar movements

Measured on 2026-12-04, 00:49–00:56 (Tashkent), against the live demo https://xray.86-106-181-114.sslip.io (F1 build,
snapshot «03.12.2026 23:02»). The client was macOS 27.2.1 with Chrome at 1920×1080 and reduced motion. Each mode ran
three times and the tables show the median.

| Movement (narx.stat.uz, sugar, so‘m/kg) | Reference (manual script) | Platform reading | Weeks compared | Discrepancies | Missing weeks |
|---|---|---|---|---|---|
| Yashnobod tumani, Toshkent shahri (1726290) | from 21.10.2026, 3 increases to 11.11, 12 517 → 13 000, +3,86 % | same | 9 × 6 runs | 0 | 0 |
| G‘allaorol tumani, Jizzax (1708209) | from 21.10, 4 increases to 18.11, 10 714 → 12 000, +12,00 % | same | 9 × 6 | 0 | 0 |
| Mirzo Ulug‘bek tumani, Toshkent shahri (1726269) | from 21.10, 3 increases to 11.11, 11 020 → 11 500, +4,36 % | same | 9 × 6 | 0 | 0 |
| Toshkent shahri, region row (1726) | from 21.10, 5 increases to 25.11, 12 061 → 12 419, +2,97 % | same | 9 × 6 | 0 | 0 |

These four were chosen from the 85 sugar series (of 201) that have at least one run: the longest runs, plus Yashnobod,
the demo district.

| Platform time (median of 3; range over all 6 runs) | Sheet shows the selected week | All 9 weeks read |
|---|---|---|
| Yashnobod | cold 3,5 s · preloaded 5,0 s | cold 4,1 s · preloaded 5,6 s (3,5–9,0 s) |
| G‘allaorol | cold 3,6 s · preloaded 7,1 s | cold 4,3 s · preloaded 7,8 s (3,1–9,3 s) |
| Mirzo Ulug‘bek | cold 3,1 s · preloaded 2,7 s | cold 3,9 s · preloaded 3,5 s (3,5–4,7 s) |
| Toshkent shahri (region table) | cold 2,5 s · preloaded 2,5 s | cold 5,6 s · preloaded 5,6 s (5,2–6,5 s) |
| Sign-in, one tap (cold, 12 runs) | median 2,2 s (2,1–10,5 s) | |

- **Modes:** "cold" is a fresh browser context, with no cache or cookies, signing in first (timed separately).
  "Preloaded" reuses the signed-in context with a warm cache.
- **Server latency dominates:** cold and preloaded medians do not differ consistently, so the run-to-run spread
  comes from the server and the network, not from loading the app.
- **What the times measure:** these are machine times in a scripted browser, from navigation to the value on screen.
  They are not human task times.
- **Discarded runs:** two earlier runs were thrown away because my reader matched nothing (0 weeks read). In one run
  the region reader missed the oldest week, whose change is «–», and waited out its 20 s timeout. The reader was then
  fixed and the region example rerun three times. None of these were platform faults.

## 4. Second example: an exchange contract with an automatic episode (real, not sugar)

The UZEX signal page for contract 424896 (TRIMARD BIZNES МЧЖ, liquefied gas ПБТ, maximum price) computes the task
itself: «O‘sish epizodi boshlandi» on 16.11.2026, 2 increases (13.11 → 16.11 → 17.11), and the episode total. The page
shows 11 515 999 → 11 525 000 (+0,08 %) → 15 550 999 (+34,93 %), with «R = 100 × (15 550 999 / 11 515 999 − 1) =
+35,04 %».

- **Arithmetic:** re-checked from the platform's stored source rows, which give the same three values (file
  `monitoring_424896_2026-12-03.html`, SHA-256 1998bc71abe6…).
- **Not done:** the rows were not re-collected from uzex.uz by hand, so the manual side of this example is open.
- **Operations on the platform:** one click from the Monitoring signal queue, then «Manba dalillari».

## 5. Open

- **Manual completion time:** a person has to run the protocol in §2 with a stopwatch, on the same 9 files and the
  same four districts. Not estimated here.
- **Analyst feedback:** none collected. If a Competition Committee analyst takes part, record their feedback with
  their permission.
- **Episode detection for district series:** for narx.stat.uz district series the platform shows each week's change
  but not the run. Automatic episodes exist only for uzex.uz monitoring.
- **424896 manual side:** independent collection from uzex.uz was not done.

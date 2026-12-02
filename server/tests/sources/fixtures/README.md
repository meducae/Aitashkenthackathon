# Test fixtures

`narxstat-2026-11-18-excerpt.csv` and `narxstat-2026-11-25-excerpt.csv` are **excerpts** of two weekly
"To‘liq narx to‘plami" files from narx.stat.uz/data (Milliy statistika qo‘mitasi), which the user downloaded in a
browser on 02.12.2026 (`narxtahlil-2026-11-18.csv`, `narxtahlil-2026-11-25.csv`). Each excerpt keeps the original
bytes of the header and of 8 rows (UTF-8 BOM, CRLF, `;`, no final newline), in file order; no value is edited.
The full files are not committed (the user's call); `docs/data/NARXSTAT.md` lists their sha256 and how to ingest them.

Line numbers differ from the full files. Rows kept, as `original line → excerpt line`:

| Row | 18.11 | 25.11 | Excerpt |
|---|---|---|---|
| 100 Guruch, Yashnobod tumani | 134 | 134 | 2 |
| 114 1-navli bug'doy unidan non, Yashnobod tumani | 335 | 335 | 3 |
| 127 Yangi sog'ilgan sut, Yashnobod tumani | 717 | 717 | 4 |
| 135 Tuxum, 10 donasi, Andijon viloyati (viloyat) | 786 | 786 | 5 |
| 174 Shakar, Toshkent shahri (viloyat) | 4512 | 4505 | 6 |
| 174 Shakar, Yashnobod tumani | 4522 | 4515 | 7 |
| 1302 Kungaboqar yog'i, Yashnobod tumani | 5520 | 5513 | 8 |
| 900004 Metan, Yashnobod tumani | 6634 | 6626 | 9 |

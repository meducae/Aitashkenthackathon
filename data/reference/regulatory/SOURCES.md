# Regulatory texts and the CBU base rate (offline copies)

Fetched on 2026-12-02 by `uv run xray regulatory fetch` (generic User-Agent, one request per second per host).
`manifest.json` records, for every file, the URL, the final URL, the retrieval time (UTC), sha256, size, a hash of the
extracted legal text (`content_sha256`, stable across fetches; the raw page bytes are not) and the edition date the page
states. `uv run xray regulatory load` loads these copies into `reg.*` without the network; the registries are parsed
from the text, never typed in.

| File | Source | What it is |
|---|---|---|
| `pq-3386_uz-Cyrl.html` | [lex.uz/uz/docs/3409608](https://lex.uz/uz/docs/3409608) | PQ-3386 (14.11.2017), official Uzbek Cyrillic text, edition 28.12.2024 (newest in the page's edition list). The annex numbers 38 positions; position 13 expired on 01.01.2025 (PF-229). |
| `pq-3386_uz-Latn.html` | [lex.uz/uz/docs/-3409608](https://lex.uz/uz/docs/-3409608) | Same edition, Uzbek Latin (source of `name_uz`). |
| `pq-3386_ru.html` | [lex.uz/ru/docs/3409606](https://lex.uz/ru/docs/3409606) | Same edition, Russian text (source of `name_ru`). |
| `pq-3386_uz-Cyrl_2024-09-11.html` | [lex.uz/uz/docs/3409608?ONDATE=11.09.2024](https://lex.uz/uz/docs/3409608?ONDATE=11.09.2024%2000) | The previous edition (PF-139 wording): the only stored text that still names position 13, «Қора металлар прокати». It exists in Cyrillic only, so that entry has no Latin or Russian name. |
| `vmq-716_uz-Cyrl.html` | [lex.uz/uz/docs/6321693](https://lex.uz/uz/docs/6321693) | Cabinet of Ministers resolution No. 716 (19.12.2022), official Uzbek Cyrillic text. Edition list: 21.12.2022, 29.03.2024 (No. 165), **16.12.2025 (No. 791, newest)**. |
| `vmq-716_uz-Latn.html` | [lex.uz/uz/mact/-6321693](https://lex.uz/uz/mact/-6321693) | Same edition, Uzbek Latin. lex.uz has no Russian text of this act (its Russian page says the act is given in Uzbek), so Registry B has no `name_ru`. |
| `cbu-base-rate.xlsx` | [cbu.uz workbook](https://cbu.uz/upload/medialibrary/687/nkagjt1llmks3i6spyzpfyfo3r96h9um/asosiy_stavka.xlsx), linked from [cbu.uz base-rate page](https://cbu.uz/uz/monetary-policy/refinancing-rate/) | Official history of the key rate (periods and % per year), sheets in Latin, Cyrillic and Russian. The fetcher discovers the link on the page, because its path is not stable. |
| `cbu-base-rate_page.html` | [cbu.uz/uz/monetary-policy/refinancing-rate/](https://cbu.uz/uz/monetary-policy/refinancing-rate/) | The page, kept for its note: the base rate exists from 01.01.2020 and replaced the refinancing rate, which was set equal to it. |

## How the texts are read

- **Registry A** (`exchange_listed`): the annex list of PQ-3386, positions 1–38 from the current official text. Position
  13 is no longer listed; its amendment note gives the expiry date, and its name comes from the 11.09.2024 edition. The
  entries are effective from 11.09.2024, the date of the act (PF-139) that gave the annex its current wording; the goods
  may have been listed earlier. Footnote `*` (positions 23–27) and `**` (position 38) and the general note are stored
  verbatim on the entries they apply to.
- **Registry B** (`essential_goods`): Annex 1 *to the Nizom* approved as Annex 1 of resolution 716 (the resolution's own
  Annex 1 is the Nizom). Ten goods. The list keeps the wording of resolution No. 165 (published 29.03.2024); resolution
  No. 791 (16.12.2025) amended point 18 of the second Nizom (Annex 2) only. The verified and stored edition is
  16.12.2025. The note "Izoh. Ushbu roʻyxat sanoat usulida ishlab chiqariladigan va import asosida olib kiriladigan
  mahsulotlarga taalluqli" is stored on every entry.
- **Requirement** `sharp_price_swing_30d`: point 3 of the Nizom «Ijtimoiy ahamiyatga ega mahsulotlar narxlarining keskin
  tebranishi davrida asossiz oshirilmasligi boʻyicha tizimli nazorat oʻrnatish va zarur choralar koʻrish tartibi
  toʻgʻrisida nizom»: "narxlarining keskin tebranishi — ijtimoiy ahamiyatga ega mahsulotlarning narxi oxirgi 30 kungacha
  boʻlgan davrda Markaziy bankning asosiy stavkasiga teng yoki undan yuqori darajada oshishi" (wording of No. 165).
  Clause: "716-son qaror bilan tasdiqlangan Nizomning 3-bandi". The law speaks of the price of the goods; applying it
  to each enterprise-product series is the team's analytical application.
- **CBU rates**: rows from 01.01.2020 are `cbu_base_rate`; earlier rows are `cbu_refinancing_rate`. The one period that
  spans the change (25.09.2018 – 14.04.2020, 16 %) is split at 01.01.2020, following the page's note. Current value:
  14 % since 24.03.2025.

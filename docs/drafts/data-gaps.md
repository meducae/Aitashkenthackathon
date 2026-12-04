# Data: next-stage items (draft for GAPS.md, xray-data, 2026-12-03)

Drafted for the supervisor to merge into `docs/directives/GAPS.md`; nothing here is built yet.

| Item | State | Note |
|---|---|---|
| Product titles from the Uzbek catalogue name, the transliterated source text as the subtitle | approved for F2 | `sources/labels.py` `display_label`; every uzex product id has a name in `sources/products.py`. Takes effect at the next snapshot build. |
| Seller label parse: «2% азота) Ф/х "Турон"» | F2 | Product text spills into the seller name on one uzex_monitoring contract; fix in `sources/adapters/public.py` with a test from the stored page. |
| Units the catalogue does not convert (грамм, декалитр, погонный метр, сантиметр, рулон) | next stage | Their contract rows are held back as `unknown_unit` record errors, so those files count as partially succeeded. |
| uzex.uz from the server | the user's decision | The server cannot reach uzex.uz; uzex.uz is collected on the Mac and shipped (DAILY_COLLECTION.md). A proxy on an Uzbek address is the alternative. |
| Split `sources/service.py` (991 lines) | held (P5) | Only after P1–P4 are deployed, with no behaviour change. |
| Data reports (`docs/data`) | after the final snapshot | Regenerate with `xray data report` on the snapshot the final runs on. |
| International comparison | next stage | Its demo generator was removed for the final; the comparison answers that it was not computed until verified foreign prices exist. |

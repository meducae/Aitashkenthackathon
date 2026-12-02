# 05: UI critique and a real market simulation in the dashboard

The user's instruction, verbatim, given on 2026-12-02 at about 13:50 (Uzbek, as written):

> qara hozir senga buyruq biz haqiqiy bozor simulatsiyasini ifodalab ham berishimiz kerak va UI jihatda qattiq tanqid
> mavjud men senga frontend boyicha promt bergan edim yangi texnologiyalarni animatsiyalarni qollash boyicha va
> hozirgi saytdagi logodagi frame kerak emas va landing page ham qora zerikarli default bolishi shart emas uzex final
> projectdan reference olinsin va shapelar hozir cornerradius default bolib qolgan uniyamuzexfinaldan olishi mumkin va
> dashboardda haqiqiy bozorni simulatsiyasini ifodalan haqiqiy tizim qurishimiz kerak avvall yozgan promtlarimni ham
> qayta korib chiq qaysilari ignore bolib qoldi barchasini terminalga aytib qildirilishi kerak

Its parts, as the supervisor reads it:

1. The real market simulation must also be shown: the dashboard gets a real system that visualises the market
   simulation, not a placeholder.
2. The UI is under strong criticism. The frontend prompt about new technologies and animations
   (`02-motion-and-generative-analytics.md`) must be applied.
3. The frame around the logo on the current site is not wanted.
4. The landing page must not be black, boring and default. Take the reference from UZEX-final
   (`~/Desktop/UZEX-final`, read-only; copies in `docs/design/`).
5. Shapes are left with default corner radii. Take them from UZEX-final too.
6. Re-review all earlier prompts (01–04), find what was ignored, and have the terminal team do all of it.

## 7. Current, provable numbers; a real product (2026-12-02, relayed by the supervisor, verbatim)

> hozirgi foiz qo'yilishi kerak hozirgi malumotlar boyicha eg muhimi biz rostanam isbotlab korsatib bera olishimiz kerak
> productimizni real nuqtaiy nazardan qarasin hackathon unutsin

## 8. The Soliq data flow: fiscal receipts are the production input for retail prices (2026-12-02, verbatim)

Three messages from the user, relayed by the supervisor:

- About 15:50:
  > Biz qilayotgan loyiha hozir davlatda quyidagicha ishlamoqda ular avval aytganimdek soliq ilovasidan olmoqda narxlarni
- About 15:55: "soliq check example", with the DSX explainer image "Onlayn nazorat kassa texnikalaridan berilgan FISKAL
  CHEK". The image is not stored. Its field list is a schema reference in session fiscal's notes, and its values are
  illustrative and never ingested.
- About 16:00:
  > Qara soliq dan ular malumotni qanday oladi? Soliq ilovasida quyidagicha checklar skaner qilinadi userlar tomonidan
  > keshbek olish uchun uning malumotlari soliq databasega tushadi hozirgi davlat project osha databasedan oziga sortlab
  > malumotlarni oladi

The supervisor's reading, recorded as its interpretation and not as the user's words:
- The existing state system takes retail prices from the Soliq receipt database. Online cash registers send the
  receipts, and consumers scan them in the Soliq app for cashback.
- This product works on the same data in two ways: authorized access to that database (the deployment route; awaiting
  access), and real receipts entered by analysts from the official receipt page (a labelled sample).
- Both use one canonical model, so moving to authorized access swaps only the connector.

## Registry A coverage (2026-12-02, relayed by the supervisor; the user's words were not quoted)

The user pasted the PQ-3386 annex (goods sold only through exchange trading) and asked whether the product takes these
goods into account.

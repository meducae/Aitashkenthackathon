# 06: «Narx nazorati» visual product brief

The user's instruction, verbatim, pasted on 2026-12-02 at about 16:08 (Uzbek, as written). It was written against
`~/Desktop/hackathonuzdec2` (read-only reference: `BURILISH.md`, `app.py`, `market.py`); it applies to this product.

---

# Narx nazorati uchun vizual mahsulot topshirig‘i

Sen geoma’lumotlar bilan ishlaydigan mahsulot dizayneri va interaktiv grafiklar muhandisisan. O‘zbekiston Raqobat qo‘mitasi tahlilchisi ishlatishi uchun «Narx nazorati» interfeysini loyihala. Hakam 90 soniyada tahlilchining bitta haqiqiy kuzatuvni qanday topgani va tekshirganini ko‘rsin. Ish tili o‘zbek lotin yozuvi. Asosiy savol — qayerda, qaysi mahsulotning qaysi narxi, qaysi ikki sana orasida qancha o‘zgargan va buni qaysi satrdan tekshiramiz?

## Loyiha konteksti

Repo bilan ishlasang, avval `BURILISH.md`, `app.py` dagi beshta ish maydoni, `market.py` dagi hisoblar va `data/reference/` dagi kerakli ustunlarni ko‘r. Mavjud Python/Streamlit hisoblari va Excel eksportini saqla. Repo qo‘lingda bo‘lmasa, quyidagi tekshirilgan misollar bilan dizayn spetsifikatsiyasi tayyorla va tekshira olmagan joylaringni belgilab bor.

| Ma’lumot | Ekranda javob beradigan savoli |
|---|---|
| Markaziy bank «Narx tahlili», 2026-yil noyabr. Mirobod, Yashnobod va Chilonzor, 3 sana, 81 qiymat. | Tanlangan mahsulot bir haftada qaysi tumanda qancha o‘zgardi? Bir xil manba ustunini qiyosla. Chakana kuzatuv tuman darajasida. |
| SIAT 3780. Toshkent shahar bozorlari, 41 mahsulot, 2013-yil yanvaridan 2026-yil oktabrigacha 166 oy. | Shu mahsulotning shahar miqyosidagi uzoq tarixi qanday? Oylik seriyaga o‘z vaqt o‘qi va birlik ber. Nol sifatida kodlangan bo‘sh kuzatuvlarda uzilish qoldir. |
| UZEX. Sotuvchi bo‘yicha TS-2 shakar kunlik minimumlari, un va paxta yog‘i kunlik bozor o‘rtachalari, takliflar, kotirovkalar va reyestr. | Narxning aynan qaysi turi o‘zgargan? Birja epizodida shartnoma, nav, qadoq, sotuvchi, birlik va asl manbani ko‘rsat. |
| Markaziy bank USD/UZS arxivi. Lokal namuna 2024-yil 8–10-iyul. | Xuddi shu sanalarda kurs qanday o‘zgargan? Kuzatilgan omilni ko‘rsat. Xarid yoki xarajat dalili mavjud bo‘lsa, unga o‘tish imkonini ber. |
| Xodimning CSV/Excel kuzatuvlari. Shartli oltita do‘konlik sinov ssenariysi ham bor. | Barqaror identifikatorli sotuvchi narxni qanchalik tez-tez o‘zgartiradi? Qachon o‘sish boshlangan? Omilga oid hujjat bormi? Yuklangan kuzatuv, sun’iy sinov va hisoblangan ssenariy kelib chiqishini har bir ko‘rinishda yoz. |

## Ko‘rish va boshqarish tajribasi

1. **Birinchi kadrni Toshkentdan boshlagin.** Oqartirilgan qog‘oz rangidagi ko‘cha xaritasi, o‘qiladigan o‘zbekcha tuman nomlari, tanlangan mahsulot va kuzatuv sanasi. Birinchi ochilishda «Shakar · 25-noyabr 2026». Uch tumanning har birida o‘z qiymati ko‘rinadi. Narx darajasi va haftalik o‘zgarish uchun alohida legenda ber. Ma’lumotsiz tumanlar sokin shtrix bilan ko‘rinsin. Uch tuman konturini nomi, manbasi, sanasi, litsenziyasi va geografik mosligi bo‘yicha tekshir. Geometriya topilmasa, sanali tuman taqqoslash jadvalini ishlat. Filial nuqtasi uchun tasdiqlangan koordinata talab qilinadi.
2. **Yashnobodni bosganda hududdan dalilgacha olib bor.** Xarita tanlangan chegarani ajratsin. Yonida «Shakar, Yashnobod» grafikasi ochilsin. 11, 18 va 25-noyabrda manbadagi qiymatlar 13 000, 13 000 va 12 917 so‘m. So‘nggi ikki nuqta orasida «−83 so‘m» yozuvi va asl Excel satriga yetaklaydigan manba, sana, tuman, ustun nomi ko‘rinsin. Vaqt boshqaruvini orqaga surishda xarita, izoh va grafik bitta tanlovga javob bersin. Haftalar orasidagi kunlarni kuzatilgan narx sifatida jonlantirma.
3. **Birja tekshiruviga o‘tishni ma’noli qil.** Alohida tarixiy misolni ochish harakati «Birjada shakar · 8–10-iyul 2024» deb yozilsin. Angren Shakar va Xorazm Shakarning TS-2 bo‘yicha kunlik minimumlarini yonma-yon joylashtir. Birinchi o‘sish va ketma-ket o‘sish davomiyligi belgilansin. Manbaga va Excel eksportiga shu joydan o‘tilsin. Iyul 2024 va noyabr 2026 epizodlari orasida yetkazib berish oqimi yoki sababiy bog‘lanish tasvirlanmasin.
4. **Do‘kon DNKsini narx qarorlari tarixi sifatida chiz.** Sotuvchi va mahsulot kesimida narx o‘zgargan kunlar, o‘sish va tushish chastotasi, odatiy siljish va kuzatilgan davr ko‘rinsin. Mavjud dalil bo‘lsa, masalan, chegirma tugagan kunni hujjat bilan belgila. Bo‘sh tarixda «Bu do‘kon uchun kuzatuv yuklanmagan» va fayl yuklash amali chiqsin. Tuman o‘rtachasidan do‘kon siyosatini yasama. Parallel harakat topilsa, mutaxassisga tekshiriladigan savol va asl satrlarni ber.
5. **Simulyatorning boshqaruvi va hisobini bir joyda ko‘rsat.** Kuzatilgan narx uzluksiz, ssenariy natijasi uzuk chiziq bilan ko‘rinsin. USD o‘zgarishi, mahalliy xarajat va tanlangan do‘kon ichki tuzatishini amaldagi modelga bog‘la. Bitta parametrni o‘zgartirganda qaysi do‘konlar ta’sirlanganini, boshlang‘ich narx, faraz va yangi hisobni o‘qish mumkin bo‘lsin. Inflyatsiya indeksi uchun alohida birlik, davr, manba va bog‘lanish modeli zarur. «Mahalliy xarajat» slayderini rasmiy inflyatsiya deb nomlama.

## Vizual til va texnologiya tanlovi

Ilhomni kartografik atlas, bozor peshtaxtasidagi mahsulot yorlig‘i va xodimning kunlik narx jurnalidan ol. Asosiy kompozitsiyani katta xarita, uning ostidagi sanalar tasmasi va tanlovga bog‘langan dalil varag‘i tashkil qilsin. Raqamlar bir xil enli, fon va matn proyektorda ham o‘qiladigan bo‘lsin. Qizil rangni tekshiruv talab qiladigan aniq qoida uchun saqla. Qoidaning o‘zi ochib ko‘rilsin. O‘sish va pasayish yo‘nalishini rangga qo‘shimcha ravishda belgi hamda raqam bilan ber. Manbasi va foydalanish huquqi ma’lum mahalliy bozor fotosi bo‘lsa, bozor yoki mahsulot tavsifida joy va sana bilan ishlat.

- Haqiqiy geografiya uchun **MapLibre GL JS** va lokal GeoJSONni bahola. Internetsiz ko‘cha foni kerak bo‘lsa, Toshkent uchun tarqatishga ruxsatli **PMTiles** kesmasi, lokal shrift va belgilardan foydalanish narxini hisobla. Brauzerda WebGL uzilsa, tuman tanlash va dalilga o‘tish ishlasin. [MapLibre relizi](https://github.com/maplibre/maplibre-gl-js/releases/tag/v6.20.0) · [PMTiles integratsiyasi](https://docs.protomaps.com/pmtiles/maplibre)
- **Rive CLI** yordamida AI agent tahrirlanadigan animatsiya yaratib, eksport qila oladi. Uni bitta aniq harakatda bahola: sanalar tasmasida tanlangan kuzatuvning dalil varag‘iga o‘tishi. Davomiylik, boshlanish hodisasi va yakuniy holatni yoz. Oddiy brauzer animatsiyasi bilan shu vazifa yetarli bajarilsa, uni tanla. Tizimning harakatni kamaytirish sozlamasida natija darhol ko‘rinsin. [Rive agent hujjati](https://rive.app/agents)
- Eksperimental foto tajribasi sifatida **Apple SHARP** bitta real suratdan yaqin rakurslar uchun 3D tasvir hosil qiladi. O‘zimiz olgan yoki huquqi aniqlangan bozor fotosi bo‘lsa, asl surat va «AI rekonstruksiyasi» yorlig‘i bilan ixtiyoriy namuna taklif qil. Ko‘rinmagan peshtaxta, narx yorlig‘i, filial manzili yoki savdo hajmi undan olinmaydi. Bu tajriba asosiy demoga bog‘liqlik yaratmasin. [Apple tadqiqoti](https://machinelearning.apple.com/research/sharp-monocular-view)

## Natijani qanday topshirasan

Avval 90 soniyalik namoyishni 5–6 kadrda yoz. Har kadrda xodimning amali, ekrandagi haqiqiy qiymat, harakatning maqsadi va tekshiruv yo‘lini ber. Keyin asosiy ish maydonining desktop va tor ekran uchun aniq kompozitsiyasi, ma’lumot qatlamlari, zarur aktivlar va kirish imkoniyati talablarini ber. 48 soat ichida qilinadigan ishni eng xavfli bog‘liqlik bo‘yicha tartibla. Yangiroq texnologiya taklif qilsang, rasmiy reliz yoki hujjat, foydalanish sharti va ishlaydigan zaxira yo‘lini keltir.

Repo va bajarish muhiti berilganida birinchi ishlaydigan yo‘lni haqiqiy fayllar bilan ochib ko‘rsat. Qabul sinovida Yashnobod shakarining −83 so‘mlik farqi qayta hisoblansin, boshqa tumanni tanlashda qiymat hamda manba yangilansin, davrlar mos kelmaganda bu ochiq ko‘rinsin, sun’iy do‘kon rejimi belgisi saqlansin. Internet o‘chirilganda asosiy kuzatuv lokal nusxadan ochilsin. Faqat klaviatura va kamaytirilgan harakat rejimida ham shu kuzatuvga yetib borilsin. Natijada ishlatilgan haqiqiy manba va bajarilgan sinovlarni yoz.

# Hakamlar savollariga javoblar (faqat taqdimotchi uchun)

Muallif: xray-review. Direktiva 12, §31. Manba: `docs/presentation/evidence/*.md` fayllari, review'ning o‘z tekshiruvlari
(matritsa, round 4–13) va deployed demo (https://xray.86-106-181-114.sslip.io, snapshot `snp_20261203T082107_8e42ed`,
hakam rollari orqali, faqat o‘qish). Holat: 2026-12-03, v3: barcha 12 ta evidence fayli (analyst.md bilan). Round 2
deploy'dan keyin raqamlar
`claims.md` da qayta tekshiriladi; farq bo‘lsa, `claims.md` dagi qiymat to‘g‘ri.

**Har bir javobning tuzilishi:**
- **Javob**: og‘zaki, 20–30 soniya.
- **Dalil**: hakamga ko‘rsatiladigan ekran, endpoint yoki fayl.
- **Cheklov**: o‘zimiz aytadigan halol gap.

**Hech qachon aytilmaydi:** «kartelni isbotlaydi», «birinchi», «yagona», «real bozordagi aniqlik», «milliy zarar».
Sintetik, namuna va simulyatsiya raqamlari kuzatilgan raqamlar bilan qo‘shilmaydi.

---

## 1. NarxStat'dan farqingiz nima?

**Javob.** NarxStat bizning raqobatchimiz emas, manbamiz. U viloyat va tumanlar bo‘yicha rasmiy o‘rtacha narxlarni
haftalik e’lon qiladi. Biz shu faylni «agregat kuzatuv» sifatida olamiz: 9 hafta, 14 viloyat, 206 tuman, 62 094 ta
o‘rtacha narx. Ustiga birja (uzex.uz) shartnomalari bo‘yicha kunlik monitoring, signallar, 14 ta raqobatlashuvchi
gipoteza, Market DNA va simulyatsiya qo‘shamiz. Rasmiy statistika e’lon qilmaymiz.

**Dalil.**
- `/hududlar`: Yashnobod, shakar, 25-noyabr, −83 so‘m/kg; ikki manba qatori, fayl, satr va sha256 bilan (demo yo‘li,
  3a-qadam).
- `evidence/data.md` §1, `evidence/differentiation-fiscal.md` §1.

**Cheklov.** NarxStat platformasining ichki imkoniyatlarini faqat matbuot yozgan (13.11.2026); rasmiy sahifada
tasdiqlanmagan. Uning API'si robotlarga yopiq, shuning uchun fayl qo‘lda yuklab olinadi.

## 2. FAIR PRICE'dan farqingiz nima?

**Javob.** «FAIR PRICE» nomli mahsulotning rasmiy sahifasini topmadik, shuning uchun uning imkoniyatlari haqida gapirmaymiz.
Eng yaqin hujjatlashtirilgan tizim — Raqobat qo‘mitasining FAIR TECH tizimi: «Soliq» ilovasida dori chekining QR kodi
tekshirilganda, belgilangan ustamadan oshsa, qo‘mitaga xabar boradi. Biz iste’molchi ilovasi emasmiz: tahlilchi uchun
manbalar bo‘yicha narx skriningi va tekshiruv vositasimiz.

**Dalil.** `evidence/differentiation-fiscal.md` §2 (raqobat.gov.uz/en/?p=26023, qidiruv ko‘chirmasi orqali o‘qilgan).

**Cheklov.**
- Bizda Soliq yoki FAIR PRICE ulanishi yo‘q: fiskal integratsiya «ruxsat kutilmoqda», 0 chek
  (`GET /fiscal/status`). Import formati (`fiscal_export v1`) tayyor.
- Chegirma tekshiruvimiz 30 kunlik o‘rtacha bilan solishtiradi; qonundagi «30 kunlik eng past narx» testi hali qilinmagan.

## 3. Haqiqatan ham nimasi yangi?

**Javob.** Alohida modul emas, bitta tekshiruv zanjiri: signal → Market DNA → raqobatlashuvchi gipotezalar →
simulyatsiya → detektorni tekshirish → keyingi tekshiruv harakati. Har bir qadam bitta mavzuni (tovar, korxona yoki
ish) saqlab, keyingisiga o‘tadi. Har bir raqam snapshot, manba fayli va sha256 bilan saqlanadi. Har bir gipoteza hisobi
faqat o‘z sanasigacha («as of») e’lon qilingan ma’lumotdan foydalanadi; narx izohi modeli faqat hodisadan oldingi
ma’lumotda o‘qitiladi.

Gipoteza dvigateli «qayerga qarash kerak»dan keyingi savolga javob beradi: «keyin qaysi dalil kerak». Har bir hodisa
14 ta gipoteza bo‘yicha ikki alohida natija oladi: baholash holati va dalil bahosi. Bitta umumiy ball yo‘q. Avval
ma’lumot yaxlitligi (H14) va mahsulot taqqoslanuvchanligi (H07) tekshiriladi; muammo bo‘lsa, iqtisodiy talqin
to‘xtatiladi. Yetishmayotgan dalil aniq so‘rovga aylanadi: namuna ishlaridagi 6 ta hodisada 64 ta so‘rov (36 tasi hali
olinmagan ochiq manbadan, 23 tasi ruxsat talab qiladi, 5 tasini tahlilchi bera oladi).

**Dalil.**
- Zanjirning har bir bo‘g‘ini: `evidence/differentiation.md` §3 (har bir o‘tish uchun fayl va endpoint).
- `/tekshiruvlar/{case}/gipotezalar`: matritsa, dalillar inspektori, «Keyingi qadam»; `evidence/hypotheses.md` §1–4,
  159 ta test.
- Bitta URL holati (19 ta kalit) barcha panellarni bog‘laydi: `/grafik` da tanlov xarita, grafik va ro‘yxatni birga
  o‘zgartiradi, «Orqaga» tugmasi oldingi holatni qaytaradi (`evidence/terminal.md`).
- Review tekshiruvi (round 4): hodisadan keyin e’lon qilingan ma’lumot natijani o‘zgartirmaydi; 154 ta holatdan 154 tasi.
- Ruxsat etilgan ibora: «O‘qigan rasmiy materiallarimizda bu tizimlarning hech biri gipotezalarni baholash, simulyatsiya
  va detektor tekshiruvini bitta jarayonda tasvirlamaydi».

**Cheklov.** Vaqt tejalgani yoki ish natijasi o‘lchanmagan; buni da’vo qilmaymiz.

## 4. Tizim kartelni isbotlay oladimi?

**Javob.** Yo‘q, va bu ataylab shunday. Natija — tekshiruv signali: kuzatilgan qiymatlar, chegara, qoida versiyasi,
taqqoslash guruhi va to‘rtta muqobil tushuntirish (butun bozor harakati, xarajat yoki valyuta kursi, mavsum,
ma’lumot xatosi). Parallel narx o‘zgarishi umumiy xarajat yoki kurs zarbasidan ham bo‘ladi. Shuning uchun har bir
hodisa 14 ta gipoteza bilan baholanadi, yakuniy xulosa esa Raqobat qo‘mitasi tergovchisiniki.

**Dalil.**
- Signal kartasi: «statistik signal — qoidabuzarlik dalili emas».
- Gipotezalar sahifasi: «Bu qonunbuzarlik yo‘qligini ham, borligini ham bildirmaydi»; hech qayerda ehtimollik yo‘q.
- `evidence/screening.md` §6: kodda yozilgan sabablar.
- Sarlavha, matn va qiymatlarda «kartel», «ehtimol», «aybdor», «score» kabi so‘zlar o‘zbek (lotin va kirill), rus va
  ingliz tillarida testlar bilan taqiqlangan (`contracts/hypotheses.py`, `test_hypotheses_contract.py`).
- Bitta manba bir nechta gipotezani qo‘llasa, u mustaqil tasdiq sifatida qayta sanalmaydi.

**Cheklov.** Ball — bu navbat tartibi, ehtimollik emas. «Qo‘llab-quvvatlovchi dalil bor» degani mexanizm mavjud
ma’lumotga mos kelishini bildiradi; bir xil harakatni bir nechta mexanizm berishi mumkin va matritsa ularni yonma-yon
ko‘rsatadi.

## 5. Qanday real ma’lumot bor?

**Javob.** Kuzatilgan (ochiq manba):
- uzex.uz kunlik monitoring: 1 804 ta yozuv, 05.11–02.12.2026, 21 savdo kuni;
- uzex.uz haftalik kotirovkalar: 231 ta, 05.10–16.11.2026;
- Markaziy bank kunlik USD/UZS kursi: 729 kun, 2023-yil dekabridan.

Agregat kuzatuv:
- narx.stat.uz: 62 094 ta viloyat va tuman o‘rtachasi;
- SIAT: 2013-yildan Toshkent shahri bo‘yicha 5 481 ta oylik o‘rtacha.

Ro‘yxatda 12 ta manba, ulardan 6 tasida joriy snapshotda qatorlar bor. Haqiqiy ma’lumotda 49 ta mahsulot.

**Dalil.** `/manbalar?tab=toplamlar`; `GET /sources/datasets`; `evidence/data.md` §1–3.

**Cheklov.**
- Birjada sotuvchi darajasidagi tarix faqat ochiq 28 kunlik oyna (o‘z qoidamiz).
- 239 sotuvchi qatoridan 195 tasi faqat shartnoma raqami bilan.
- Lotlarning ko‘pida o‘lchov birligi e’lon qilinmagan; biz uni taxmin qilmaymiz.

## 6. Qaysi yozuvlar sintetik?

**Javob.** Tashkilotchi bergan 500 000 ta birja bitimi (`uzex_registry_sample`) — to‘qima ma’lumot. Har bir ekranda
«Sintetik baholash» deb belgilangan va hech qachon chakana narx deb atalmaydi. Namuna tekshiruv ishlari, chakana va
fiskal namunalar «Namuna ma’lumot» belgisi bilan. Signallar ham alohida sanaladi: haqiqiy uzex monitoringda 510 ta,
sintetik namunadagilar esa alohida sinfda. Ular hech qachon qo‘shilmaydi. (Sintetik namuna signallari soni har snapshotda
qayta hisoblanadi; aniq sonni `claims.md` dan oling.)

**Dalil.**
- `/surveillance/overview`: ikki sinf alohida.
- `/tekshiruvlar`: «Namuna:» bilan boshlanadigan ishlar.
- Test: hech bir to‘plam ma’lumot sinflarini aralashtirmaydi (`test_build.py::test_datasets_and_classes`).

**Cheklov.** Gipotezalar namunasi va boy DNA profili hozircha faqat sintetik namunada; buni birinchi aytamiz.

## 7. Market DNA qanday baholangan?

**Javob.** Market DNA — korxonaning bir tovar narxini qanday belgilashi profili. U faqat korxonaning o‘z saqlangan
kuzatuvlaridan hisoblanadi; sun’iy intellekt va ball yo‘q. Har bir parametrda usul, manba, davr, noaniqlik, model
versiyasi (`market_dna/1.1.0`) va to‘rtta holatdan biri bor: kuzatilgan, baholangan, simulyatsiya uchun faraz,
aniqlab bo‘lmaydi.

Haqiqiy uzex.uz ma’lumotida 554 ta profil bor. 28 kunlik ma’lumot sezgirliklarni aniqlashga yetmaydi, shuning uchun
ular «aniqlab bo‘lmaydi» deb, sababi bilan qoldiriladi. Bu qoida ishlayotganini ko‘rsatadi: soxta aniqlik yo‘q.

**Dalil.**
- `/korxonalar`: parametr jadvali, holat va sababi bilan.
- `evidence/dna.md` §2: haqiqiy ma’lumotda 1 392 kuzatilgan, 44 baholangan va 14 076 aniqlab bo‘lmaydigan parametr.
- Server va web testlari: 207 va 64.

**Cheklov.**
- Boy profil (masalan, o‘zgarish chastotasi 49,5 %, Wilson oralig‘i 44,7–54,4 %) sintetik namunada.
- Chakana do‘kon profili kodda bor, lekin do‘kon darajasidagi ma’lumot yo‘q.
- Elastikliklar sababiy emas.

## 8. Simulyatsiya qanday kalibrlangan?

**Javob.** Raqamli egizak — ma’lumotga kalibrlangan virtual bozor, O‘zbekiston bozorining nusxasi emas. Shakar namunasida
40 ta egada 89 ta virtual savdo nuqtasi bor, ular 11 ta virtual tumanda. 30 ta parametrdan 7 tasi ma’lumotdan
baholangan, 23 tasi ochiq yozilgan faraz.

Kalibrlash manbalari:
- SIAT: narx darajasi, oylik o‘sish va mavsumiylik;
- Markaziy bank: USD/UZS kursi;
- narx.stat.uz: tumanlar orasidagi xarajat farqi.

Har bir maqsad uchun kalibrlash va tekshirish oynalari xronologik ajratilgan (masalan, SIAT o‘sishi: 2013–04.2021
kalibrlash, 04.2021–10.2026 tekshirish). Kalibrlash joriy snapshotda «yaroqli» deb belgilangan.

**Dalil.**
- `/simulyator` → «Kalibrlash».
- `GET /calibration/runs/01a23b03-4f20-…`, `GET /simulation/parameters`.
- `evidence/twin.md` §14.

**Cheklov.**
- O‘sish va mavsumiylik «past quvvat» deb belgilangan.
- Tumanlar tarqoqligi kuzatilganidan past; buni kalibrlash yozuvi aytadi.
- Market DNA profillari dvigatelga hali ulanmagan.

## 9. Umumiy iqtisodiy zarba soxta kartel signali bermasligi uchun nima qilasiz?

**Javob.** Uch himoya bor:
1. Taqqoslash guruhi natijadan oldin belgilanadi va unga nomzod kirmaydi. Agar guruh bozor bilan birga harakat qilsa,
   natija «umumiy zarba», signal emas.
2. Sotuvchilar faqat tasdiqlangan egalik bog‘lanishi orqali birlashtiriladi; bog‘lanish yo‘q bo‘lsa, «mustaqillik
   tasdiqlanmagan» deb yoziladi.
3. Xarajat, valyuta kursi va umumiy iqtisodiy sharoit alohida gipotezalar sifatida baholanadi.

**Dalil.**
- Testlar (`test_signals_grouping.py`): guruh +8 %, nazorat 0 % → «guruhga xos»; ikkalasi +8 % → «umumiy zarba».
- Sintetik namunada (belgilangan): 109 ta haftalik hodisadan 2 tasi «guruhga xos», 1 tasi «umumiy zarba», 98 tasida
  nazorat guruhi yetarli emas.
- `evidence/screening.md` §5.
- Detektor baholashida (sintetik, 10-savol): umumiy zarba paytida `retail_daily_sync` 0 ta soxta signal berdi;
  `exchange_weekly_sync` 33 tadan 6 ta (18 %), oddiy detektor 22 tadan 5 ta (23 %).

**Cheklov.** Haqiqiy ma’lumotda buni hali ko‘rsatib bo‘lmaydi: ochiq uzex.uz oynasida har bir spetsifikatsiya bo‘yicha
bittadan sotuvchi bor.

## 10. Qaysi baholash metrikalari haqiqatan o‘lchangan?

**Javob.** Deployed serverda bitta test baholash saqlangan.
- **Sinov maydoni:** kalibrlangan virtual shakar bozori: 40 ta ega (89 ta virtual do‘kon), 11 ta virtual tuman, 180 kun.
- **Ichiga qo‘yilganlar:** umumiy ulgurji narx zarbasi (+10 %, 30-kundan) va yashirin kelishuv: 4 ta ega, +8 %,
  100–113-kunlar.
- **Hajm:** 5 ta mustaqil ishga tushirish × 3 = 15 namuna. Test bo‘limi alohida seed'lar bilan ajratilgan.

Natijalar (15 ta yashirin epizod):
- `retail_daily_sync`: 15 tasidan 15 tasi topildi, 15 ta signalning 15 tasi to‘g‘ri, umumiy zarba paytida soxta signal
  0, kechikish 0 kun.
- `exchange_weekly_sync` (haftalik): 14/15 topildi, 33 ta signaldan 14 tasi to‘g‘ri (0,42), kechikish 4 kun. Soxta
  signallarning ko‘pi bir egaga qarashli filiallardan.
- Oddiy taqqoslash detektori (`naive_comovement`): 15/15 topildi, aniqlik 0,68.
- `daily_surveillance`: har bir qator bo‘yicha ishlaydi, guruh kelishuvini izlash uchun mo‘ljallanmagan: 0/15.

**Dalil.**
- `GET /detector-evaluations`: 4 ta baholash, ssenariy `01a23b3c-49ac…`.
- Kod: `simulation/evaluation/scoring.py`.
- `evidence/twin.md` §15.

**Cheklov.**
- Bitta ssenariy dizayni va 15 ta namuna. Test bo‘limi faqat seed'lar bilan ajratilgan; bozor tuzilishi bir xil.
- Natija detektor xulqini o‘lchaydi; bu O‘zbekiston bozoridagi aniqlik emas.
- precision@5 bu yerda 0,2 dan oshmaydi, chunki har bir namunada bitta maqsad bor; shuning uchun uni alohida
  ko‘rsatmaymiz.
- Oddiy detektor haftalik sinxron detektordan aniqroq chiqdi; buni yashirmaymiz.

## 11. Sotuvchi darajasidagi chakana ma’lumot bo‘lmasa-chi?

**Javob.** Tizim agregat darajada ishlaydi: viloyat va tuman o‘rtachalari, birja shartnomalari. Do‘kon siyosati hech
qachon tuman o‘rtachasidan qurilmaydi (server buni 422 xato bilan rad etadi).

Chakana va fiskal import formatlari tayyor: `retail_export v1`, `fiscal_export v1`. Ruxsatli eksport kelguncha
`/chakana` belgilangan sintetik namuna bilan ishlaydi. Eksport yuklanganda xuddi shu dvigatellar real ma’lumotda ishlaydi.

**Dalil.** `/chakana` («Namuna ma’lumot» banneri); `GET /retail/contract`; `evidence/differentiation-fiscal.md` §4.

**Cheklov.** Hozir hech bir chakana tarmoq eksport bermagan, avtomatik yig‘ishga ruxsat beruvchi manba ham yo‘q.

## 12. Claude nima qo‘shadi?

**Javob.** Claude platformaning o‘z tahlil xizmatlarini boshqaradi va ularning saqlangan natijalarini tekshirilgan
bloklarga (xulosa, grafik, dalil, cheklov) joylaydi. Uning o‘zi hech narsa hisoblamaydi. U faqat o‘qish uchun ochilgan
vositalar (tool) orqali sahifalar chaqiradigan funksiyalarni chaqiradi. Ekrandagi har bir raqam saqlangan natijadan
olinadi. Matndagi har bir raqamni server keltirilgan natijalar bilan solishtiradi; natijada yo‘q raqamli blok
ko‘rsatilmaydi.

**Dalil.**
- Saqlangan sessiya: `/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe`.
  - Savol: shakar (TS-2) narxi qanday o‘zgardi.
  - 2 ta vosita chaqiruvi: `list_available_datasets` (301 ms) va `get_observed_price_series` (42 ms).
  - Javob: 11 895 000 → 11 920 000, taxminan 0,2 %; 7 haftadan 4 tasida kuzatuv bor.
  - Jami 25 soniya, claude-sonnet-5-5, taxminan $0,08.
- Raqamlar tekshiruvi: 11 895 000 va 11 920 000 natijaning birinchi va oxirgi qiymati, 0,2 % ular nisbati, faqat ishorasiga
  mos so‘z bilan («oshish») qabul qilinadi (`analyst/validation.py`, `check_text`).
- `evidence/analyst.md` §2.

**Cheklov.**
- Raqamlar tekshiruvi — muvofiqlik tekshiruvi, isbot emas: raqam keltirilgan natijada borligini ko‘rsatadi.
- Jonli savol 25–35 soniya oladi; javob matni har safar biroz farq qiladi, vositalar yo‘li va raqamlar esa farq qilmaydi.
- Misoldagi ma’lumot kam: 7 haftadan 4 tasi, birlik ko‘rsatilmagan, ulgurji birja kotirovkasi, chakana narx emas.
- Saqlangan sessiya oldindan hisoblangan; buni ovoz chiqarib ayting («oldingi tahlil, 13:51, saqlangan natija»).

## 13. Claude'siz ishlay oladimi?

**Javob.** Ha. Skrining, gipotezalar, Market DNA, narx izohi va simulyatsiya Claude'ga bog‘liq bo‘lmagan alohida
xizmatlar; Claude faqat ularni chaqiradi.

**Dalil.**
- Kod: Anthropic SDK'ni faqat bitta fayl import qiladi (`analyst/provider.py`). Hech bir tahlil dvigateli AI tahlilchini
  import qilmaydi (`evidence/analyst.md` §3, tekshirish buyrug‘i bilan).
- Testlar: tahlilchi testlarida model chaqiruvi to‘sib qo‘yilgan (`_NoNetwork`); dvigatellarning o‘z testlari modelga
  umuman murojaat qilmaydi.
- Review tekshiruvi (round 10–13): review stendlarida API kaliti yo‘q edi, `/ai-analyst` «AI tahlilchi sozlanmagan»
  dedi. Qolgan barcha dvigatel va sahifalar ishladi: har roundda 126–150 ta sahifa ochildi, sahifa xatosi 0 ta.

**Cheklov.** Kalitsiz faqat AI tahlilchi sahifasi ishlamaydi va buni ochiq aytadi; boshqa sahifalar unga bog‘liq emas.

## 14. Iste’molchiga ta’sir qanday hisoblanadi?

**Javob.** Juft simulyatsiyadan hisoblanadi: bir xil tasodifiy sonlar bilan bazaviy va ssenariy holatlari, 20 ta
replikatsiya, 365 kun. Ssenariy shakar ulgurji narxining +10 % oshishi; bu o‘lchov emas, ochiq yozilgan faraz.

Natija:
- bir kilogramm uchun o‘rtacha +541,77 so‘m (oraliq 497,67–598,15);
- kuniga 1 kg oladigan xaridor uchun yiliga +197 746 so‘m;
- oxirgi davrda narx farqi +5,37 %. Bu parametrlardan kelib chiqadigan 5,25 % ga yaqin.

**Dalil.** `/simulyator` → «Natija»; `GET /simulation/runs/01a23b03-556b-…/consumer-impact`; `evidence/twin.md` §16.

**Cheklov.** Milliardlab so‘mlik yig‘indilar virtual bozor hajmi; ular milliy zarar ham, kartel zarari ham emas. Hakamga
bir birlik va 1 kg/kun xaridor raqamini ayting.

## 15. Raqobat qo‘mitasi uni qanday joriy qilishi mumkin?

**Javob.** Platforma qo‘mitaning o‘z serverida ishlaydi (docker compose): modulli server (FastAPI), PostgreSQL va
qayta tiklanadigan DuckDB snapshotlar. Unda 6 ta rol bor, har bir harakat audit jurnaliga yoziladi va jurnalni
tekshirish mumkin. Manbalar uchun import formatlari tayyor, har bir fayl sha256 bilan saqlanadi. Integratsiya — Soliq,
chakana tarmoqlar va birja bilan ma’lumot almashish kelishuvi.

**Dalil.**
- Review'ning ruxsat matritsasi (round 9): 219 ta API yo‘li × 7 ta foydalanuvchi turi, kutilmagan ruxsat yo‘q.
- Hakam rejimi (round 11): umumiy ma’lumotni o‘zgartirishga 114 ta urinish, hammasi rad etilgan.
- Snapshot qatorlari saqlangan xom fayllardan qayta tekshiriladi (`test_reparse_proves_snapshot_rows_from_the_stored_raw_files`).

**Cheklov.** Qo‘mita tizimlari bilan haqiqiy ulanish yo‘q; bu kelishuvga bog‘liq.

## 16. Qolgan cheklovlar qanday?

- **Qisqa kuzatuv oynasi.** Birjada sotuvchi darajasida faqat 28 kun (21 savdo kuni) bor; tarix kunlik yig‘ish bilan
  o‘sadi.
- **Taqqoslash guruhi yo‘q.** Ochiq uzex.uz oynasida har bir spetsifikatsiya bo‘yicha bittadan sotuvchi bor, shuning
  uchun haqiqiy ma’lumotda bozor bilan taqqoslash va sinxron harakat skriningi hali ko‘rsatilmaydi.
- **Do‘kon va chek ma’lumoti yo‘q.** Do‘kon darajasidagi chakana narx va fiskal chek yo‘q; ruxsat kerak.
- **Sintetik namunalar.** Gipotezalar namunasi va boy DNA profillari sintetik namunada; haqiqiy ma’lumotda tekshiruv
  ishi hali yaratilmagan.
- **Narx izohi modeli.** Namuna ishlarida u oddiy «o‘zgarmaydi» prognozidan yaxshi emas (out-of-sample skill −0,03),
  shuning uchun omillarga bo‘lish (atributsiya) berilmaydi; kutilgan yo‘l faqat shu izoh bilan ko‘rsatiladi.
- **H14 birja bitimlarida ehtiyotkor.** Bir sotuvchining bir kundagi turli narxdagi bitimlarini ziddiyat deb sanaydi va
  6 ta hodisadan 3 tasida H10 va H11 ni to‘xtatgan. Tuzatish (H14 1.1.0) rejalashtirilgan.
- **Detektor metrikalari.** Faqat bitta sintetik ssenariyda o‘lchangan (15 namuna); real bozordagi aniqlik emas.
- **Shakar.** Ochiq birja oynasida shakar savdosi yo‘q; simulyatsiyadagi +10 % — faraz.
- **Xalqaro taqqoslash** qurilgan va testlangan, lekin jonli snapshotda yo‘q.
- **Signal, isbot emas.** Natija — tekshiruv signali, huquqiy isbot emas.

## 17. Boshqa mamlakatlarga kengaytirish mumkinmi?

**Javob.** Arxitektura mamlakatga bog‘lanmagan: ma’lumot sinflari, import formatlari, katalog, qoidalar va metodlar
versiyalangan. Xalqaro taqqoslash moduli Qozog‘iston statistikasi (stat.gov.kz, 20 shahar, 57 oziq-ovqat) va Jahon
banki PPP bilan qurilgan va testlangan (79 ta test). Har bir yangi mamlakat uchun mahalliy manbalar, huquqiy ro‘yxat
va qayta kalibrlash kerak.

**Dalil.** `evidence/differentiation.md` §4.

**Cheklov.** Xalqaro taqqoslash jonli snapshotda yo‘q (build qadamiga ulanmagan); skrinshot ko‘rsatmaymiz.

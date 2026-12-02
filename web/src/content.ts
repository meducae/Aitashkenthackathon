// Site copy (Uzbek Latin). Product wording follows the team's AI-11 working spec and directive 04 (four engines).
// PRODUCT_NAME is a working title; change it here and it updates everywhere. Copy carries no figures: every number on
// the landing comes from the public API (GET /api/v1/public/*) over the current snapshot.
export const PRODUCT_NAME = 'Narxlar skriningi'
export const PRODUCT_CODE = 'AI-11'

export const nav = [
  { label: 'Kuzatuv', href: '/#kuzatuv' },
  { label: 'Metodologiya', href: '/metodologiya' },
  { label: 'Ish maydoni', href: '/ish' },
] as const

export const hero = {
  eyebrow: 'Raqobat tahlili · narx kuzatuvlari',
  titleLines: ['Narx kuzatuvlaridan', 'tekshiruv', 'navbatigacha.'],
  lede:
    'Ijtimoiy ahamiyatga ega tovarlar va birja narxlarini har kuni kuzatadi, o‘zgarish sababini izohlaydi, hududlarni solishtiradi va ssenariylarni simulyatsiyada sinaydi. Har bir raqam manbasi va kuzatuv davri bilan ko‘rsatiladi.',
  primary: { label: 'Kuzatuvni ko‘rish', href: '/#kuzatuv' },
  secondary: { label: 'Qanday ishlaydi', href: '/metodologiya' },
}

/** Labels of the landing's data sections. The values beside them come from the API. */
export const landing = {
  tickerLabel: 'Kuzatilgan narxlar',
  story: {
    eyebrow: 'Kuzatuv',
    title: 'Birja narxi kunma-kun: manbada e’lon qilinganidek',
    lede:
      'Kunlik minimal va maksimal narx ikki alohida chiziq: ularning o‘rtachasi bitim narxi sifatida ko‘rsatilmaydi. Sotuvchi nomlari chiqmaydi, har kun nechta sotuvchi kuzatilgani yoziladi.',
  },
  registry: {
    eyebrow: 'Ijtimoiy ahamiyatga ega tovarlar',
    lede: 'Har bir tovar uchun joriy snapshotdagi kuzatilgan to‘plamlar. Kuzatuvi yo‘q tovar shunday deb ko‘rsatiladi.',
    observed: 'Kuzatilmoqda',
    notObserved: 'Kuzatuv yo‘q',
  },
  teaser: {
    eyebrow: 'Simulyatsiya',
    title: 'Bozorning raqamli egizagi: ssenariy va bazaviy holat',
    lede:
      'Virtual agentlar bozori kuzatilgan qatorlarga kalibrlangan. Bu kuzatuv emas va prognoz emas: bir xil tasodifiy sonlarda ssenariy bazaviy holat bilan solishtiriladi.',
  },
  sources: 'Manbalar',
}

/** The four engines of directive 04, one block each. */
export const engines = [
  {
    code: 'NIMA',
    icon: 'pulse',
    title: 'Kundalik kuzatuv',
    body: 'Ijtimoiy ahamiyatga ega tovarlar va birja narxlari har kuni kuzatiladi. Kuzatuv yo‘q kun «o‘zgarmagan» deb emas, «yetishmaydi» deb belgilanadi; keskin o‘zgarish qoidasi har bir qatorga qo‘llanadi.',
  },
  {
    code: 'NIMA UCHUN',
    icon: 'graph',
    title: 'Narx izohi',
    body: 'Bozor DNKsi va omillar (valyuta kursi, asosiy stavka, xomashyo) narx o‘zgarishini dalil darajasi bilan izohlaydi. Natija baholangan parametr sifatida belgilanadi.',
  },
  {
    code: 'QAYERDA',
    icon: 'location',
    title: 'Hududiy bozorlar',
    body: 'Tuman kesimidagi agregat kuzatuvlar hududlar orasidagi narx farqini ko‘rsatadi. Do‘kon koordinatalari yo‘q joyda xarita chizilmaydi.',
  },
  {
    code: 'AGAR',
    icon: 'diagram',
    title: 'Simulyatsiya laboratoriyasi',
    body: 'Raqamli egizak ssenariyni bazaviy holat bilan solishtiradi, iste’molchiga ta’sirni baholaydi va detektorlarni yashirin haqiqatga qarshi sinaydi. Natijalar doim «Simulyatsiya» deb belgilanadi.',
  },
] as const

export const enginesHead = {
  eyebrow: 'Imkoniyatlar',
  title: 'Nima bo‘ldi, nima uchun, qayerda va agar shunday bo‘lsa.',
  note: 'Statistik signal tahlilchi uchun yo‘nalish, qoidabuzarlik haqidagi xulosa emas. Ball ehtimollik emas, tartib.',
}

export const footer = {
  disclaimer:
    'Mustaqil tahliliy prototip. Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.',
  emblemCredit: 'Davlat gerbi tasviri: Wikimedia Commons, jamoat mulki.',
}

// Site copy (Uzbek Latin). Product wording follows the team's AI-11 working spec.
// PRODUCT_NAME is a working title; change it here and it updates everywhere.
export const PRODUCT_NAME = 'Narxlar skriningi'
export const PRODUCT_CODE = 'AI-11'

export const nav = [
  { label: 'Jarayon', href: '/#jarayon' },
  { label: 'Metodologiya', href: '/metodologiya' },
  { label: 'Ish maydoni', href: '/ish' },
] as const

export const hero = {
  eyebrow: 'Raqobat tahlili · narx kuzatuvlari',
  titleLines: ['Narx kuzatuvlaridan', 'tekshiruv', 'navbatigacha.'],
  lede:
    'Bir xil mahsulot bo‘yicha mustaqil sotuvchilardagi sinxron narx o‘zgarishlarini topadi, ularni nazorat guruhi bilan solishtiradi va har bir signalni asl kuzatuv satrigacha ochib beradi.',
  primary: { label: 'Qanday ishlaydi', href: '/metodologiya' },
  secondary: { label: 'Jarayon', href: '/#jarayon' },
}

// The five stages are the same five states the intro animation moves through.
export const pipeline = [
  {
    code: '01',
    title: 'Kuzatuv',
    body: 'Savdo nuqtalaridagi bir xil SKU va qadoq bo‘yicha kunlik chakana narxlar yig‘iladi. Manba va asl satr raqami har bir yozuv bilan saqlanadi.',
  },
  {
    code: '02',
    title: 'Raqamlashtirish',
    body: 'Har bir kuzatuv sana, hudud, sotuvchi, filial, SKU va narx bilan bitta qatorga keltiriladi. Zid, bo‘sh va aksiya holati noma’lum yozuvlar sababi bilan ajratiladi.',
  },
  {
    code: '03',
    title: 'Skrining',
    body: 'Ketma-ket kuzatuv kunlari orasidagi narx o‘zgarishi har bir mustaqil ega kesimida hisoblanadi. Bitta tarmoq filiallari bitta ega sifatida sanaladi.',
  },
  {
    code: '04',
    title: 'Signal',
    body: 'Bir kunda kamida uch mustaqil egada bir yo‘nalishdagi siljish mustaqil nazorat guruhi medianasi bilan solishtiriladi. Umumiy bozor siljishi alohida belgilanadi.',
  },
  {
    code: '05',
    title: 'Tekshiruv navbati',
    body: 'Har bir karta sotuvchilar, sana, oldingi va keyingi narxlar, nazorat va muqobil izohni ko‘rsatadi. Qarorni tahlilchi qabul qiladi.',
  },
] as const

export const footer = {
  disclaimer:
    'Mustaqil tahliliy prototip. Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.',
  emblemCredit: 'Davlat gerbi tasviri: Wikimedia Commons, jamoat mulki.',
}

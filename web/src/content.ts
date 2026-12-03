// Public copy (Uzbek Latin): the product name, the public pages' navigation and the disclaimer that accompanies the
// State Emblem. PRODUCT_NAME is the name agreed with the user (docs/PRODUCT.md, 3 Dec 2026); it is set only here and
// updates everywhere. Copy carries no figures.
export const PRODUCT_NAME = 'Narxlar skriningi'

/** The product in one sentence, as agreed with the user (docs/PRODUCT.md, 3 Dec 2026). Shown on the sign-in page. */
export const definition =
  'Raqobat tahlilchisi uchun ish maydoni: O‘zbekiston tovar bozorlaridagi (birja va chakana) narx harakatini kuzatadi, ' +
  'iqtisodiy omillar bilan izohlaydi va izohlanmay qolgan, tekshiruvga loyiq holatlarni ustuvorlik tartibida ko‘rsatadi.'

export const nav = [
  { label: 'Metodologiya', href: '/manbalar?tab=usul' },
  { label: 'Ish maydoni', href: '/ish' },
] as const

export const footer = {
  disclaimer:
    'Mustaqil tahliliy vosita: davlat organlari yoki UZEX tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.',
  emblemCredit: 'Davlat gerbi tasviri: Wikimedia Commons, jamoat mulki.',
}

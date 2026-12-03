// Public copy (Uzbek Latin): the product name, the public pages' navigation and the disclaimer that accompanies the
// State Emblem. PRODUCT_NAME is a working title; change it here and it updates everywhere. Copy carries no figures.
export const PRODUCT_NAME = 'Narxlar skriningi'

export const nav = [
  { label: 'Metodologiya', href: '/manbalar?tab=usul' },
  { label: 'Ish maydoni', href: '/ish' },
] as const

export const footer = {
  disclaimer:
    'Mustaqil tahliliy vosita. Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.',
  emblemCredit: 'Davlat gerbi tasviri: Wikimedia Commons, jamoat mulki.',
}

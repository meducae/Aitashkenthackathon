import { useState } from 'react'
import { Icon, type IconName } from '../design-system/icons/Icon'
import { ICONS } from '../design-system/icons/registry'
import { ProductIcon, type ProductIconName } from '../design-system/icons/ProductIcon'
import styles from './DesignPage.module.css'

// Reference sheet for the design kit taken from the team's earlier project (UZEX-final; docs/design): colour tokens,
// the Iconsax icon set and the in-house product glyphs. Not linked from the nav; open /dizayn.

const ICON_NAMES = Object.keys(ICONS) as IconName[]
const PRODUCT_NAMES: ProductIconName[] = ['bor', 'kerak', 'vakil', 'vakolat', 'guard', 'tarozi']

const SWATCHES = [
  ['--tz-brand-primary', 'Asosiy (brand blue)'],
  ['--tz-brand-secondary', 'Ikkinchi (brand green)'],
  ['--tz-brand-subtle', 'Tanlangan fon'],
  ['--tz-surface-secondary', 'Sahifa foni'],
  ['--tz-text-primary', 'Matn'],
  ['--tz-text-secondary', 'Ikkinchi matn'],
  ['--tz-border-strong', 'Chegara'],
  ['--tz-status-positive', 'Ijobiy'],
  ['--tz-status-negative', 'Salbiy'],
  ['--tz-status-warning', 'Ogohlantirish'],
] as const

export function DesignPage() {
  const [filled, setFilled] = useState(false)
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const shown = q ? ICON_NAMES.filter((n) => n.includes(q)) : ICON_NAMES

  return (
    <main id="main" className="page">
      <div className={styles.sheet}>
        <header className={styles.head}>
          <h1 className={styles.title}>Dizayn to‘plami</h1>
          <p className={styles.lede}>
            Jamoaning avvalgi loyihasidan olingan tokenlar va ikonkalar. Qoidalar: <code>docs/design/DESIGN_SYSTEM.md</code>.
          </p>
        </header>

        <section className={styles.section} aria-labelledby="ds-colours">
          <h2 id="ds-colours" className={styles.h2}>
            Ranglar
          </h2>
          <ul className={styles.swatches}>
            {SWATCHES.map(([token, label]) => (
              <li key={token} className={styles.swatch}>
                <span className={styles.chip} style={{ background: `var(${token})` }} />
                <span className={styles.swatchLabel}>{label}</span>
                <code className={styles.token}>{token}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className={styles.section} aria-labelledby="ds-icons">
          <div className={styles.row}>
            <h2 id="ds-icons" className={styles.h2}>
              Ikonkalar <span className={styles.count}>{shown.length}</span>
            </h2>
            <input
              className={styles.search}
              type="search"
              placeholder="Qidirish: chart, user…"
              aria-label="Ikonka nomi bo‘yicha qidirish"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <label className={styles.toggle}>
              <input type="checkbox" checked={filled} onChange={(e) => setFilled(e.target.checked)} />
              To‘ldirilgan (filled)
            </label>
          </div>
          <ul className={styles.grid}>
            {shown.map((name) => (
              <li key={name} className={styles.cell}>
                <Icon name={name} size={24} filled={filled} />
                <code className={styles.name}>{name}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className={styles.section} aria-labelledby="ds-product">
          <h2 id="ds-product" className={styles.h2}>
            Mahsulot glifalari
          </h2>
          <ul className={styles.grid}>
            {PRODUCT_NAMES.map((name) => (
              <li key={name} className={styles.cell}>
                <ProductIcon name={name} size={24} filled={filled} tilt={name === 'tarozi' ? 'weighing' : 'level'} />
                <code className={styles.name}>{name}</code>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  )
}

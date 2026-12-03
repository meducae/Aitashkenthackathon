/**
 * The next steps of the 90-second demo from a district observation (NARX-NAZORATI.md §2, frames 4–6), one action each:
 * the exchange episode of the same product («Birjada shakar · …», /uzex/davr), the store decision histories (/korxonalar)
 * and the one-month price scenario (/simulyator/bir-oylik, development only until verified; the verified simulator
 * otherwise). These are links only: nothing from the other screens is drawn here, no supply flow or cause is implied
 * between the exchange and district retail, and no store policy is built from district averages.
 */
import { Link } from '../../design-system/components'
import { OBSERVED_FAMILY, isDataClass } from '../shared/dataClass'
import { PRICE_SCENARIO_READY } from '../simulator/routes'
import { useDatasets, useEpisodes } from '../uzex/api'
import { jumpHref, jumpTitle } from '../uzex/jumpModel'
import styles from './Local.module.css'

/** The one-month scenario is routed only in development builds until it is verified (simulator/routes.tsx). */
const SCENARIO_HREF = PRICE_SCENARIO_READY || import.meta.env.DEV ? '/simulyator/bir-oylik' : '/simulyator'

/** A product key's product id: observation keys are `<product id>~<spec hash>`, exchange keys may be the id alone. */
function productIdOf(key: string): string {
  return key.split('~')[0]
}

/**
 * The observed exchange dataset that lists the same product, with its own key for that product. Only an observed class
 * (never synthetic evaluation or simulation) backs a district's next step.
 */
function exchangeProduct<T extends { data_class: string; products: readonly { product_key: string }[] }>(
  datasets: readonly T[] | undefined,
  productKey: string | null,
): { dataset: T; productKey: string } | null {
  if (!datasets || !productKey) return null
  const id = productIdOf(productKey)
  for (const d of datasets) {
    if (!isDataClass(d.data_class) || !OBSERVED_FAMILY.has(d.data_class)) continue
    const match = d.products.find((p) => productIdOf(p.product_key) === id)
    if (match) return { dataset: d, productKey: match.product_key }
  }
  return null
}

function ExchangeJump({ productKey, productLabel }: { productKey: string | null; productLabel: string }) {
  const datasetsQ = useDatasets()
  const found = exchangeProduct(datasetsQ.data, productKey)
  // The service orders episodes by their last day, newest first: one row is the latest episode.
  const episodesQ = useEpisodes(found ? { dataset_id: found.dataset.dataset_id, product_key: [found.productKey], limit: 1, offset: 0 } : null)
  if (!found) return null
  const { dataset } = found
  const episode = episodesQ.data?.items[0]
  if (!episode) {
    // Still loading or refused (no market.read): no claim either way.
    if (episodesQ.isPending || episodesQ.isError) return null
    return (
      <li>
        <Link href={`/uzex?dataset=${encodeURIComponent(dataset.dataset_id)}`} variant="standalone">
          Birja kuzatuvi
        </Link>
        <span className={styles.caption}> {dataset.label}: ochiq oynada bu tovar bo‘yicha o‘sish epizodi yo‘q.</span>
      </li>
    )
  }
  return (
    <li>
      <Link href={jumpHref(episode, false)} variant="standalone">
        {jumpTitle(productLabel, episode.start_date, episode.end_date)}
      </Link>
      <span className={styles.caption}> Birja narxi, sotuvchilar yonma-yon ({dataset.label}); chakana narx emas.</span>
    </li>
  )
}

export function DemoPath({ productKey, productLabel }: { productKey: string | null; productLabel: string }) {
  return (
    <nav className={styles.demoPath} aria-label="Keyingi tekshiruv">
      <h3 className={styles.sourcesTitle}>Keyingi tekshiruv</h3>
      <ul className={styles.demoPathList}>
        <ExchangeJump productKey={productKey} productLabel={productLabel} />
        <li>
          <Link href="/korxonalar" variant="standalone">
            Do‘kon DNKsi: narx qarorlari tarixi
          </Link>
          <span className={styles.caption}> Do‘kon siyosati faqat do‘konning o‘z kuzatuvlaridan; tuman o‘rtachasidan yasalmaydi.</span>
        </li>
        <li>
          <Link href={SCENARIO_HREF} variant="standalone">
            Bir oylik narx ssenariysi
          </Link>
          <span className={styles.caption}> Simulyatsiya: kuzatuv bilan aralashtirilmaydi.</span>
        </li>
      </ul>
    </nav>
  )
}

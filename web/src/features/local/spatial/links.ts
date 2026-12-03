/** Links from the dashboard's maps into /hududlar. */
import { PRICE_CHANGE_LAYER } from './layers/data'

/** /hududlar with the change layer, on the product and (when given) a region. */
export function hududlarHref(productKey: string, region: string | null): string {
  const query = new URLSearchParams({ product_key: productKey })
  if (region) query.set('region', region)
  query.set('layer', PRICE_CHANGE_LAYER.id)
  return `/hududlar?${query.toString()}`
}

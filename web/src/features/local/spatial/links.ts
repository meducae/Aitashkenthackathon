/** Links from the dashboard's maps into /hududlar. */
import { PRICE_CHANGE_LAYER } from './layers/data'

/**
 * /hududlar on the product: the republic with the change layer (the dashboard map's own measure), or a region without
 * it. The district level has no change layer, so a link carrying it opened «Havoladagi tanlov topilmadi» and changed
 * the colours' meaning silently (audit P2); the region's headline names its measure and unit instead.
 */
export function hududlarHref(productKey: string, region: string | null): string {
  const query = new URLSearchParams({ product_key: productKey })
  if (region) query.set('region', region)
  else query.set('layer', PRICE_CHANGE_LAYER.id)
  return `/hududlar?${query.toString()}`
}

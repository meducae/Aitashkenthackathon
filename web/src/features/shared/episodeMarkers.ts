/**
 * Increase episodes of one product's enterprises (GET /surveillance/price-episodes) as PriceChart markers. Each is one
 * enterprise's episode, so a product's market series shows it as a dated, labelled event (the episode's first rise,
 * amber), never as the market's own episode; the enterprise's own series (/uzex) shades it. Only datasets surveillance
 * computes, daily series only, the matrix's default rule (strict), the chart's price type (a min-max chart takes the
 * minimum's episodes). Terminal event key: episode:<episode_key>.
 */
import type { PriceMarker } from '../../charts/PriceChart'
import { formatPercent } from '../../lib/format'
import { useDatasets, useEpisodes } from '../uzex/api'
import type { Episode } from '../uzex/types'

const LIMIT = 200

export type EpisodeMarkerStatus = 'not_surveilled' | 'not_daily' | 'loading' | 'none' | 'shown'

export function episodeMarker(e: Episode): PriceMarker {
  return {
    id: `episode:${e.episode_key}`,
    time: e.start_date,
    kind: 'episode',
    label: `${e.entity_label}: o‘sish epizodi, R ${formatPercent(e.cumulative_pct, 2)}`,
  }
}

/** The price type whose episodes a chart of `priceType` shows. */
function episodePriceType(priceType: string | undefined): string | undefined {
  return priceType === 'range' ? 'range_min' : priceType
}

export function useEpisodeMarkers({
  datasetId,
  productKey,
  priceType,
  freq,
}: {
  datasetId: string | undefined
  productKey: string | undefined
  priceType: string | undefined
  freq: string | undefined
}) {
  const datasetsQ = useDatasets()
  const datasets = Array.isArray(datasetsQ.data) ? datasetsQ.data : []
  const surveilled = Boolean(datasetId && datasets.some((d) => d.dataset_id === datasetId))
  const daily = freq === 'day'
  const episodesQ = useEpisodes(
    surveilled && daily && datasetId && productKey
      ? { dataset_id: datasetId, product_key: [productKey], limit: LIMIT, offset: 0 }
      : null,
  )
  const wanted = episodePriceType(priceType)
  const items = Array.isArray(episodesQ.data?.items) ? episodesQ.data.items : []
  // Another product's page kept while this one loads is not this product's episodes.
  const episodes =
    surveilled && daily && !episodesQ.isPlaceholderData
      ? items.filter((e) => e.mode === 'strict' && e.product_key === productKey && (!wanted || e.price_type === wanted))
      : []
  const status: EpisodeMarkerStatus = !surveilled
    ? 'not_surveilled'
    : !daily
      ? 'not_daily'
      : episodesQ.isPending || episodesQ.isPlaceholderData
        ? 'loading'
        : episodes.length > 0
          ? 'shown'
          : 'none'
  return {
    status,
    markers: episodes.map(episodeMarker),
    byMarker: new Map(episodes.map((e) => [`episode:${e.episode_key}`, e])),
  }
}

/** What the chart says about the episodes it shows or cannot show; null when the dataset is not surveilled at all. */
export function episodeNote(status: EpisodeMarkerStatus, count: number): string | null {
  switch (status) {
    case 'not_daily':
      return 'Kuzatuv faqat kunlik qatorlarda hisoblanadi: bu haftalik yoki oylik qatorda o‘sish epizodlari yo‘q.'
    case 'none':
      return 'Bu tovarda o‘sish epizodi topilmadi yoki joriy snapshot uchun kuzatuv hisob-kitobi yo‘q.'
    case 'shown':
      return `Grafikda ${count} ta korxona o‘sish epizodi belgilangan: har biri bitta korxonaniki, bozorning o‘z epizodi emas.`
    default:
      return null
  }
}

/**
 * API calls of the district workspace (permission market.read; lineage sources.read). Every figure on the screen comes
 * from these responses over the current snapshot.
 */
import { useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import type { AnalyticResult, ObservationDatasetOut } from '../../api/generated/contracts'
import { OBSERVED_FAMILY, isDataClass } from '../shared/dataClass'
import { parseObservations, type DistrictObservation } from './model'

const OBSERVATIONS = '/api/v1/observations'
const MARKETS = '/api/v1/geographic-markets'

/** The map covers Tashkent city's districts (the region id both district sources use). */
export const MAP_REGION_ID = 'toshkent_shahri'

/** The default product of the first frame («Shakar · …»): a registry-level product id. */
export const DEFAULT_PRODUCT_ID = 'sugar'

export const localKeys = {
  datasets: ['local', 'datasets'] as const,
  productDatasets: (productId: string) => ['local', 'datasets', productId] as const,
  observations: (datasetId: string, productKey: string) => ['local', 'observations', datasetId, productKey] as const,
  series: (datasetId: string, productKey: string, priceType: string, from: string | null) => ['local', 'series', datasetId, productKey, priceType, from] as const,
}

/**
 * The district dataset of the map: narx.stat.uz weekly prices (session data), whose district codes the key table
 * (districts.ts) joins. No other dataset is read here: the older narxtahlil.uz extract (narxtahlil_districts) is
 * quarantined and its rows and lineage never reach this screen.
 */
export const MAP_DATASET_ID = 'narxstat_weekly'

/** The map's dataset when the current snapshot has it as an observed class; otherwise null. */
export function mapDataset(all: readonly ObservationDatasetOut[] | undefined): ObservationDatasetOut | null {
  return all?.find((d) => d.dataset_id === MAP_DATASET_ID && isDataClass(d.data_class) && OBSERVED_FAMILY.has(d.data_class)) ?? null
}

/** The monthly city-level observed dataset of a product (SIAT), shown beside the weekly district values. */
export function cityDataset(datasets: readonly ObservationDatasetOut[] | undefined): ObservationDatasetOut | null {
  return (
    datasets?.find((d) => d.geography === 'city' && d.freq === 'month' && isDataClass(d.data_class) && OBSERVED_FAMILY.has(d.data_class)) ?? null
  )
}

export function primaryPriceType(dataset: Pick<ObservationDatasetOut, 'price_types'> | undefined): string | null {
  return dataset?.price_types.find((p) => p.primary)?.price_type ?? dataset?.price_types[0]?.price_type ?? null
}

export function useAllDatasets() {
  return useQuery({
    queryKey: localKeys.datasets,
    queryFn: () => getJson<ObservationDatasetOut[]>(`${OBSERVATIONS}/datasets`),
    staleTime: 5 * 60_000,
  })
}

/** Datasets covering one registry-level product (its keys per dataset). */
export function useProductDatasets(productId: string | null) {
  return useQuery({
    queryKey: localKeys.productDatasets(productId ?? ''),
    queryFn: () => getJson<ObservationDatasetOut[]>(`${OBSERVATIONS}/datasets`, { product_id: productId }),
    enabled: productId !== null,
    staleTime: 5 * 60_000,
  })
}

export interface DistrictObservations {
  rows: DistrictObservation[]
  /** The whole response (facts, limitations, source references). */
  result: AnalyticResult
}

/**
 * The district rows of one product. No price type is sent: a dataset's primary type is its region level (narx.stat.uz:
 * average_market), and the service itself uses the one type that has district rows (several give 422
 * price_type_required, shown as an error, never guessed here).
 */
export function useDistrictObservations(datasetId: string | null, productKey: string | null) {
  return useQuery({
    queryKey: localKeys.observations(datasetId ?? '', productKey ?? ''),
    queryFn: async (): Promise<DistrictObservations> => {
      const result = await getJson<AnalyticResult>(`${MARKETS}/observations`, {
        dataset_id: datasetId,
        product_key: productKey,
        region_id: MAP_REGION_ID,
      })
      return { rows: parseObservations(result), result }
    },
    // No placeholder from another product or dataset: their rows must never show under this one's name.
    enabled: Boolean(datasetId && productKey),
    staleTime: 5 * 60_000,
  })
}

/** One observed series (product level), e.g. the monthly city average shown beside the weekly district values. */
export function useSeries(datasetId: string | null, productKey: string | null, priceType: string | null, from: string | null) {
  return useQuery({
    queryKey: localKeys.series(datasetId ?? '', productKey ?? '', priceType ?? '', from),
    queryFn: () =>
      getJson<AnalyticResult>(`${OBSERVATIONS}/series`, { dataset_id: datasetId, product_key: productKey, price_type: priceType, date_from: from }),
    enabled: Boolean(datasetId && productKey && priceType),
    staleTime: 10 * 60_000,
  })
}

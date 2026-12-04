/**
 * API calls of the local markets workspace (permission market.read; lineage sources.read). Every figure on the screen
 * comes from these responses over the current snapshot.
 */
import { useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import type { AnalyticResult, ObservationDatasetOut } from '../../api/generated/contracts'
import { OBSERVED_FAMILY, isDataClass } from '../shared/dataClass'
import { parseObservations, parseRegionRows, productIdOf, type DistrictObservation, type RegionObservations } from './model'

const OBSERVATIONS = '/api/v1/observations'
const MARKETS = '/api/v1/geographic-markets'

/** The default product of the first frame («Shakar · …»): a registry-level product id. */
export const DEFAULT_PRODUCT_ID = 'sugar'

const localKeys = {
  datasets: ['local', 'datasets'] as const,
  productDatasets: (productId: string) => ['local', 'datasets', productId] as const,
  observations: (datasetId: string, productKey: string, regionId: string) => ['local', 'observations', datasetId, productKey, regionId] as const,
  regions: (datasetId: string, productKey: string, priceType: string, period: string | null) => ['local', 'regions', datasetId, productKey, priceType, period] as const,
  series: (datasetId: string, productKey: string, priceType: string, from: string | null) => ['local', 'series', datasetId, productKey, priceType, from] as const,
  regionSeries: (datasetId: string, productKey: string, priceType: string, soato: string) => ['local', 'region-series', datasetId, productKey, priceType, soato] as const,
}

/**
 * The district dataset of the map: narx.stat.uz weekly prices (session data), whose district codes the key table
 * (districts.ts) joins. No other dataset is read here: the older narxtahlil.uz extract (narxtahlil_districts) is
 * quarantined and its rows and lineage never reach this screen.
 */
const MAP_DATASET_ID = 'narxstat_weekly'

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

/** The price type the dataset publishes per region (narx.stat.uz: average_market, the stat agency's region rows). */
export function regionPriceType(dataset: Pick<ObservationDatasetOut, 'price_types'> | undefined): string | null {
  return dataset?.price_types.find((p) => p.geography === 'region')?.price_type ?? null
}

/**
 * The price type one product's region rows are published under, read from the product's own dataset entry: the
 * datasets listing for one product names only the price types that product has. Null for a product the source
 * publishes by district only (narx.stat.uz fuels), so no regions request is made for it and nothing answers 422
 * (directive 14 §10: no console error). `pending` while that listing loads; without it (an error, or a key that is not
 * `<product id>~<hash>`), the dataset's own region type, as before.
 */
export function useRegionPriceType(
  dataset: ObservationDatasetOut | null | undefined,
  productKey: string | null,
): { priceType: string | null; pending: boolean } {
  const productId = dataset ? productIdOf(productKey) : null
  const own = useProductDatasets(productId)
  if (!dataset) return { priceType: null, pending: false }
  if (!productId || own.isError) return { priceType: regionPriceType(dataset), pending: false }
  if (own.isPending) return { priceType: null, pending: true }
  return { priceType: regionPriceType(own.data?.find((d) => d.dataset_id === dataset.dataset_id)), pending: false }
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
 * The district rows of one product in one region (the server's region id). No price type is sent: a dataset's primary
 * type is its region level (narx.stat.uz: average_market), and the service itself uses the one type that has district
 * rows (several give 422 price_type_required, shown as an error, never guessed here).
 */
export function useDistrictObservations(datasetId: string | null, productKey: string | null, regionId: string | null) {
  return useQuery({
    queryKey: localKeys.observations(datasetId ?? '', productKey ?? '', regionId ?? ''),
    queryFn: async (): Promise<DistrictObservations> => {
      const result = await getJson<AnalyticResult>(`${MARKETS}/observations`, {
        dataset_id: datasetId,
        product_key: productKey,
        region_id: regionId,
      })
      return { rows: parseObservations(result), result }
    },
    // No placeholder from another product, dataset or region: their rows must never show under this one's name.
    enabled: Boolean(datasetId && productKey && regionId),
    staleTime: 5 * 60_000,
  })
}

export interface RegionValues extends RegionObservations {
  /** The whole response (facts, limitations). */
  result: AnalyticResult
}

/**
 * One period of the stat agency's region rows of a product (`period`: any day of it; null: the newest with data). A
 * product the source publishes by district only answers 422 `unknown_series` (narx.stat.uz fuels); the page says so.
 */
export function useRegionObservations(datasetId: string | null, productKey: string | null, priceType: string | null, period: string | null) {
  return useQuery({
    queryKey: localKeys.regions(datasetId ?? '', productKey ?? '', priceType ?? '', period),
    queryFn: async (): Promise<RegionValues> => {
      const result = await getJson<AnalyticResult>(`${OBSERVATIONS}/regions`, {
        dataset_id: datasetId,
        product_key: productKey,
        price_type: priceType,
        period,
      })
      return { ...parseRegionRows(result), result }
    },
    enabled: Boolean(datasetId && productKey && priceType),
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

/**
 * One region's own weekly series (the stat agency's region row, every observed period) for the week strip: GET
 * /observations/series with the region's entity, `narxstat:<SOATO>` (the source adapter's id for its region and district
 * rows). The values come in the unit the service states.
 */
export function useRegionSeries(datasetId: string | null, productKey: string | null, priceType: string | null, soato: string | null) {
  return useQuery({
    queryKey: localKeys.regionSeries(datasetId ?? '', productKey ?? '', priceType ?? '', soato ?? ''),
    queryFn: () =>
      getJson<AnalyticResult>(`${OBSERVATIONS}/series`, { dataset_id: datasetId, product_key: productKey, price_type: priceType, entity_id: `narxstat:${soato}` }),
    enabled: Boolean(datasetId && productKey && priceType && soato),
    staleTime: 5 * 60_000,
  })
}

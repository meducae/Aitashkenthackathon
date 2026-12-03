/** The market read model under the ticker's cache key: the watch panel and the heatmap share one request per query. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import { MARKET_WATCH_PATH } from '../ticker/api'
import type { MarketWatchOut, MarketWatchQuery } from '../ticker/types'

/** Keeps the previous rows on screen while a new filter or selection is fetched, so a list never flashes empty. */
export function useWatch(query: MarketWatchQuery) {
  return useQuery({
    queryKey: ['observations', 'market-watch', query],
    queryFn: () => getJson<MarketWatchOut>(MARKET_WATCH_PATH, { ...query }),
    staleTime: 60_000,
    placeholderData: keepPreviousData,
  })
}

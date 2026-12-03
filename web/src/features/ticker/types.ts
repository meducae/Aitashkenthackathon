/** The market read model's shapes (data's GET /observations/market-watch, decision 66), from the generated contract. */
import type { paths } from '../../api/generated/openapi'

export type {
  MarketWatchChange,
  MarketWatchGap,
  MarketWatchGroup,
  MarketWatchOut,
  MarketWatchPoint,
  MarketWatchRow,
  MarketWatchValue,
} from '../../api/generated/openapi'

/** The request: GET /observations/market-watch's query parameters. */
export type MarketWatchQuery = NonNullable<paths['/api/v1/observations/market-watch']['get']['parameters']['query']>

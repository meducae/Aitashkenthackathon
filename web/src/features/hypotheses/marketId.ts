/**
 * The GeographicMarket id as xray-hypotheses pinned it (decision 22): the area an aggregate covers, never a competitive
 * market. Districts and regions use SOATO codes, e.g. `district:toshkent_shahri:1726290`. CaseCreate.market_id stays
 * opaque text on the server until the hypotheses contract is on platform/v1, so the web checks it before sending.
 */
export const MARKET_ID = /^(exchange:[a-z0-9_]+|district:[a-z_]+:[0-9]{7}|region:[a-z_]+:[0-9]{4})$/

export const isMarketId = (value: string) => MARKET_ID.test(value)

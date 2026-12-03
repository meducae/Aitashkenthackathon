/**
 * The product heatmap in a terminal slot (the /issiqlik canvas). No props: it reads the URL-backed terminal state only.
 * - Market and region are the terminal's keys, so the tiles follow the same filters as the watch beside them.
 * - It always shows observed prices (PRODUCT.md: the heatmap is real observed changes). While the terminal's origin is
 *   the organizer sample, which the watch then shows, one line says so instead of switching data class.
 * - With no origin, or the observed one, its request is the watch's own, so both share one fetch.
 */
import { useTerminalState } from '../../workspace/terminal'
import { MarketHeatmapBody } from './MarketHeatmap'
import { OBSERVED_ONLY_NOTE, terminalHeatmapQuery } from './model'

export default function TerminalMarketHeatmap() {
  const [state] = useTerminalState()
  return (
    <MarketHeatmapBody
      query={terminalHeatmapQuery(state)}
      note={state.origin === 'synthetic' ? OBSERVED_ONLY_NOTE : undefined}
    />
  )
}

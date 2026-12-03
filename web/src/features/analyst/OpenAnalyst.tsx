/** "Ask the analyst" from any view (directive 11 §17): a link to /ai-analyst carrying the view's selection as terminal
 * keys. Each owner mounts it in its own view; it imports nothing of the analyst page, so the page stays lazy. */
import type { AnalystContext } from '../../api/generated/openapi'
import { Link } from '../../design-system/components'
import { openAnalyst } from './context'

export function OpenAnalystLink({ context, label = 'AI tahlilchidan so‘rash' }: { context: AnalystContext; label?: string }) {
  return (
    <Link href={openAnalyst(context)} variant="standalone">
      {label}
    </Link>
  )
}

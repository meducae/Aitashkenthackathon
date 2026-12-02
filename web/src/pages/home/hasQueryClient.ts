import { useContext } from 'react'
import { QueryClientContext } from '@tanstack/react-query'

/**
 * The landing reads data only inside the app's QueryClientProvider (the intro tests render the bare page). Kept apart
 * from publicData so the eager home page does not pull the data readers into the index chunk.
 */
export function useHasQueryClient(): boolean {
  return useContext(QueryClientContext) !== undefined
}

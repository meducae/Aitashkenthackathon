/** The states every /cheklar section shares: loading, no access, failed request. */
import type { ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { ErrorState, PermissionDenied, Skeleton } from '../../design-system/components'
import { isForbidden } from './api'

interface QueryLike {
  isPending: boolean
  isError: boolean
  error: unknown
  isFetching: boolean
  refetch: () => unknown
}

/** The element to show instead of the section's content, or null when the data is there. */
export function queryState(query: QueryLike, what: string, permission: string): ReactNode | null {
  if (query.isPending) return <Skeleton shape="block" height="10rem" />
  if (!query.isError) return null
  if (isForbidden(query.error)) {
    return (
      <PermissionDenied
        headingLevel={3}
        title={`${what}: ruxsat yo‘q`}
        description={`Bu bo‘lim uchun “${permission}” huquqi kerak.`}
      />
    )
  }
  return (
    <ErrorState
      headingLevel={3}
      title={`${what} yuklanmadi`}
      description={problemMessage(query.error)}
      onRetry={() => query.refetch()}
      isRetrying={query.isFetching}
    />
  )
}

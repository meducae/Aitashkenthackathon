/** The states every /manbalar section shares: loading, no access, no snapshot yet, failed request. */
import type { ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { EmptyState, ErrorState, PermissionDenied, Skeleton } from '../../design-system/components'
import { isForbidden, isNoSnapshot } from './api'

interface QueryLike {
  isPending: boolean
  isError: boolean
  error: unknown
  isFetching: boolean
  refetch: () => unknown
}

/** The element to show instead of the section's content, or null when the data is there. */
export function queryState(query: QueryLike, what: string, permission?: string): ReactNode | null {
  if (query.isPending) return <Skeleton shape="block" height="12rem" />
  if (!query.isError) return null
  if (isForbidden(query.error)) {
    return (
      <PermissionDenied
        headingLevel={3}
        title={`${what}: ruxsat yo‘q`}
        description={permission ? `Bu bo‘lim uchun “${permission}” huquqi kerak.` : problemMessage(query.error)}
      />
    )
  }
  if (isNoSnapshot(query.error)) {
    return (
      <EmptyState
        icon="layer"
        headingLevel={3}
        title="Tahliliy snapshot hali qurilmagan"
        description={`${problemMessage(query.error)} ${what} snapshot qurilgach shu yerda ko‘rinadi.`}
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

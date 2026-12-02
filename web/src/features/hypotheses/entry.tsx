/**
 * Entry into the hypotheses workspace from other screens (README decision 16): the case page, signals and alerts,
 * episodes, essential goods, DNA and local markets. Small and self-contained, so placing it costs the host screen's
 * chunk almost nothing.
 *
 * - `caseId`: a link to the case's workspace.
 * - `signal`: opens the open case the signal is linked to (GET /cases?signal_key=); without one, offers
 *   "Tekshiruv ochish" with the signal, after an explicit confirmation. A case is never created silently.
 *   A host listing many signals looks them up once and passes `existingCase` (the open case, or null for none), so
 *   the entry makes no request of its own.
 * - `scope` alone (an episode without a signal, a product or a district view): offers "Tekshiruv ochish" with
 *   CaseCreate's scope fields.
 * Hidden without the permission it needs (cases.read to follow a link, cases.create to open a case).
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { getJson, problemMessage, rawFetch } from '../../api/client'
import { useAuth } from '../../app/auth'
import type { Provenance } from '../../api/generated/contracts'
import { Button, ConfirmDialog, Link } from '../../design-system/components'
import { DataClassBadge } from '../shared/DataClassBadge'
import { isMarketId } from './marketId'

export interface CaseScope {
  /** The new case's title and summary (CaseCreate requires both; name the seller in them, there is no entity field). */
  title: string
  summary: string
  dataset_id?: string | null
  product_key?: string | null
  region_id?: string | null
  period_start?: string | null
  period_end?: string | null
  /** The data class the case is fixed to (CaseCreate.data_class); a synthetic evaluation case stays labelled. */
  data_class?: Provenance | null
  /** The sellers or district aggregates the case is about (e.g. `narxstat:1726290`); empty: the market. */
  entity_ids?: string[]
  /** The area an aggregate covers (marketId.ts), e.g. `district:toshkent_shahri:1726290`; never a competitive market. */
  market_id?: string | null
}

export type HypothesisEntryProps =
  | { caseId: string; signal?: never; scope?: never }
  | { caseId?: never; signal: { id: string; key: string }; scope: CaseScope; existingCase?: { id: string } | null }
  | { caseId?: never; signal?: never; scope: CaseScope }

const OPEN = new Set(['open', 'in_review', 'awaiting_evidence', 'escalated'])

interface CaseListItem {
  id: string
  status: string
}

const workspacePath = (caseId: string) => `/tekshiruvlar/${encodeURIComponent(caseId)}/gipotezalar`

export function HypothesisEntry(props: HypothesisEntryProps) {
  const { can } = useAuth()
  if (props.caseId !== undefined) {
    if (!can('cases.read') && !can('cases.read_all')) return null
    return (
      <Link href={workspacePath(props.caseId)} variant="standalone">
        Gipotezalar
      </Link>
    )
  }
  return <OpenCase signal={props.signal} scope={props.scope} existingCase={'existingCase' in props ? props.existingCase : undefined} />
}

function OpenCase({ signal, scope, existingCase }: { signal?: { id: string; key: string }; scope: CaseScope; existingCase?: { id: string } | null }) {
  const { can } = useAuth()
  const badMarket = Boolean(scope.market_id) && !isMarketId(scope.market_id ?? '')
  useEffect(() => {
    if (badMarket) console.error(`HypothesisEntry: market_id "${scope.market_id}" is not a GeographicMarket id (see hypotheses/marketId.ts)`)
  }, [badMarket, scope.market_id])
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState(false)
  const canRead = can('cases.read') || can('cases.read_all')
  const linked = useQuery({
    queryKey: ['cases', 'by-signal', signal?.key],
    queryFn: () => getJson<{ items: CaseListItem[] }>('/api/v1/cases', { signal_key: signal?.key, limit: 5 }),
    enabled: Boolean(signal) && canRead && existingCase === undefined,
    staleTime: 60_000,
  })
  const create = useMutation({
    mutationFn: async () => {
      const body = { ...scope, signal_ids: signal ? [signal.id] : [] }
      const response = await rawFetch('/api/v1/cases', { method: 'POST', body: JSON.stringify(body) })
      return (await response.json()) as CaseListItem
    },
  })
  const open = existingCase !== undefined ? existingCase : linked.data?.items.find((c) => OPEN.has(c.status))
  if (open) {
    return (
      <Link href={workspacePath(open.id)} variant="standalone">
        Gipotezalar
      </Link>
    )
  }
  // A malformed market id never reaches the case: the host passed something other than a pinned GeographicMarket id.
  if (badMarket) return null
  // Still looking for a linked case: offer nothing yet rather than a "new case" that may duplicate one.
  if (signal && canRead && existingCase === undefined && linked.isPending) return null
  if (!can('cases.create')) return null
  return (
    <>
      <Button size="sm" variant="secondary" iconStart="courthouse" onPress={() => setConfirm(true)}>
        Tekshiruv ochish
      </Button>
      <ConfirmDialog
        title="Tekshiruv ochilsinmi?"
        consequence={
          signal
            ? 'Yangi tekshiruv yaratiladi va bu signal unga bog‘lanadi; keyin gipotezalar sahifasi ochiladi.'
            : 'Yangi tekshiruv shu mahsulot va davr uchun yaratiladi; keyin gipotezalar sahifasi ochiladi.'
        }
        details={
          <p>
            {scope.title} {scope.data_class && <DataClassBadge value={scope.data_class} size="sm" />}
          </p>
        }
        confirmLabel="Tekshiruv ochish"
        isOpen={confirm}
        onOpenChange={setConfirm}
        onConfirm={async () => {
          try {
            const created = await create.mutateAsync()
            void navigate(workspacePath(created.id))
          } catch (error) {
            return { ok: false, message: problemMessage(error) }
          }
        }}
      />
    </>
  )
}

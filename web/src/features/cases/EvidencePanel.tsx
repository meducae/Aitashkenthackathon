/**
 * Evidence timeline: every item pinned to the case, in the order it was frozen, with its data class, snapshot and
 * content hash. An item never changes after it is pinned; the drawer shows the frozen copy as stored.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import type { AnalyticResult } from '../../api/generated/contracts'
import {
  Badge,
  Button,
  CopyButton,
  DescriptionList,
  Drawer,
  Link,
  Notice,
  Skeleton,
  Table,
  Timeline,
  type TableColumn,
} from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge, NonObservedNotice } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { evidenceDownloadUrl, useEvidence } from './api'
import { DECLARED_CLASS_KINDS, DECLARED_CLASS_LABEL, EVIDENCE_KIND, look } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail, EvidenceDetail, EvidenceOut } from './types'

const ROWS_SHOWN = 50

type Cell = string | number | boolean | null

function show(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') return formatNumber(value, Number.isInteger(value) ? 0 : 2)
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

/** Records (a list of objects) as a table with one column per key of the first record. */
function RecordsTable({ caption, records }: { caption: string; records: readonly Record<string, unknown>[] }) {
  if (records.length === 0) return <p className={styles.muted}>{caption}: yozuv yo‘q.</p>
  const keys = [...new Set(records.flatMap((r) => Object.keys(r)))].slice(0, 12) // rows of mixed kinds
  const columns: TableColumn<{ i: number; r: Record<string, unknown> }>[] = keys.map((k, n) => ({
    id: k,
    header: k,
    isRowHeader: n === 0,
    cell: (row) => show(row.r[k]),
  }))
  return (
    <>
      <Table
        caption={caption}
        columns={columns}
        rows={records.slice(0, ROWS_SHOWN).map((r, i) => ({ i, r }))}
        getRowId={(row) => String(row.i)}
        layout="auto"
      />
      {records.length > ROWS_SHOWN && (
        <p className={styles.muted}>
          Birinchi {ROWS_SHOWN} ta yozuv ko‘rsatilgan, jami {formatNumber(records.length)}; to‘liq nusxa hisobotda.
        </p>
      )}
    </>
  )
}

function AnalysisPayload({ payload }: { payload: Record<string, unknown> }) {
  const result = payload.result as AnalyticResult | undefined
  if (!result) return null
  return (
    <div className={styles.stack}>
      <DescriptionList
        layout="stacked"
        items={[
          { id: 'service', term: 'Xizmat', description: <code>{String(payload.service)}</code> },
          { id: 'title', term: 'Natija', description: result.title_uz },
          { id: 'dataset', term: 'To‘plam', description: result.context.dataset_label },
          {
            id: 'method',
            term: 'Usul',
            description: `${result.method.method_id ?? ''}${result.method.version ? ` v${result.method.version}` : ''}`,
          },
          { id: 'computed', term: 'Hisoblangan', description: formatDateTime(result.computed_at) },
        ]}
      />
      {(result.facts ?? []).length > 0 && (
        <ul className={styles.facts}>
          {(result.facts ?? []).map((f) => (
            <li key={f.name}>
              {f.label_uz}: <strong>{show(f.value)}</strong>
              {f.unit ? ` ${f.unit}` : ''}
            </li>
          ))}
        </ul>
      )}
      {(result.tables ?? []).slice(0, 3).map((t) => (
        <RecordsTable
          key={t.name}
          caption={t.title_uz}
          records={t.rows.map((row) => Object.fromEntries(t.columns.map((c, i) => [c.label_uz, row[i] as Cell])))}
        />
      ))}
      <ResultLimitations result={result} />
    </div>
  )
}

function FrozenPayload({ caseId, item }: { caseId: string; item: EvidenceDetail }) {
  const p = item.payload
  if (item.kind === 'analysis_result' || item.kind === 'chart') return <AnalysisPayload payload={p} />
  if (item.kind === 'attachment') {
    return (
      <div className={styles.stack}>
        <DescriptionList
          layout="stacked"
          items={[
            { id: 'name', term: 'Fayl', description: String(p.filename ?? '') },
            { id: 'size', term: 'Hajm', description: `${formatNumber(Number(p.bytes ?? 0))} bayt` },
            { id: 'type', term: 'Turi', description: item.media_type ?? '—' },
          ]}
        />
        <Link href={evidenceDownloadUrl(caseId, item.id)} variant="standalone">
          Faylni yuklab olish
        </Link>
      </div>
    )
  }
  if (item.kind === 'external_document') {
    const doc = (p.document ?? {}) as Record<string, unknown>
    const rows = (p.rows ?? []) as Record<string, unknown>[]
    return (
      <div className={styles.stack}>
        <DescriptionList
          layout="stacked"
          items={[
            { id: 'name', term: 'Hujjat', description: show(doc.file_name) },
            { id: 'sha', term: 'Hujjat sha256', description: <code>{show(doc.sha256)}</code> },
            { id: 'rows', term: 'Qatorlar', description: formatNumber(rows.length) },
          ]}
        />
        <RecordsTable caption="Hujjatdan olingan qatorlar (muzlatilgan nusxa)" records={rows} />
      </div>
    )
  }
  const signal = p.signal as Record<string, unknown> | undefined
  const observations = (p.observations ?? []) as Record<string, unknown>[]
  return (
    <div className={styles.stack}>
      {signal && (
        <DescriptionList
          layout="stacked"
          items={[
            { id: 'title', term: 'Signal', description: String(signal.title ?? '') },
            { id: 'kind', term: 'Turi', description: <code>{String(signal.kind ?? '')}</code> },
            { id: 'period', term: 'Davr', description: `${show(signal.period_start)} — ${show(signal.period_end)}` },
          ]}
        />
      )}
      <RecordsTable caption="Kuzatuvlar (muzlatilgan nusxa)" records={observations} />
      {Boolean(p.observations_truncated) && (
        <p className={styles.muted}>Signal ko‘proq kuzatuvga tayanadi; nusxada birinchi 500 tasi saqlangan.</p>
      )}
    </div>
  )
}

function DeclaredClass({ kind }: { kind: string }) {
  if (!DECLARED_CLASS_KINDS.has(kind)) return null
  return (
    <Badge size="sm" tone="warning">
      {DECLARED_CLASS_LABEL}
    </Badge>
  )
}

function EvidenceDrawer({ caseId, item, onClose }: { caseId: string; item: EvidenceOut; onClose: () => void }) {
  const detail = useEvidence(caseId, item.id)
  return (
    <Drawer title={item.title} isOpen onOpenChange={(o) => !o && onClose()} size="lg">
      <div className={styles.stack}>
        <div className={styles.badges}>
          <Badge size="sm" tone={look(EVIDENCE_KIND, item.kind).tone} icon={look(EVIDENCE_KIND, item.kind).icon}>
            {look(EVIDENCE_KIND, item.kind).label}
          </Badge>
          <DataClassBadge value={item.data_class} size="sm" />
          <DeclaredClass kind={item.kind} />
        </div>
        <NonObservedNotice value={item.data_class} />
        {item.description && <p>{item.description}</p>}
        <p className={styles.hash}>
          SHA-256 <code>{item.content_sha256}</code>
          <CopyButton value={item.content_sha256} label="Xeshni nusxalash" size="sm" />
        </p>
        {detail.isPending ? (
          <Skeleton shape="block" height="12rem" />
        ) : detail.isError ? (
          <Notice tone="critical" title="Dalil yuklanmadi">
            {problemMessage(detail.error)}
          </Notice>
        ) : (
          <FrozenPayload caseId={caseId} item={detail.data} />
        )}
      </div>
    </Drawer>
  )
}

export function EvidencePanel({ detail }: { detail: CaseDetail }) {
  const [open, setOpen] = useState<EvidenceOut | null>(null)
  if (detail.evidence.length === 0) {
    return (
      <p className={styles.muted}>
        Hali dalil biriktirilmagan. Dalil tahlil natijasi, signal yoki kuzatuvlardan muzlatilgan nusxa sifatida
        qo‘shiladi.
      </p>
    )
  }
  const items = [...detail.evidence]
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
    .map((e) => ({
      id: e.id,
      status: 'done' as const,
      title: e.title,
      time: formatDateTime(e.created_at),
      description: (
        <span className={styles.badges}>
          <Badge size="sm" tone={look(EVIDENCE_KIND, e.kind).tone} icon={look(EVIDENCE_KIND, e.kind).icon}>
            {look(EVIDENCE_KIND, e.kind).label}
          </Badge>
          <DataClassBadge value={e.data_class} size="sm" />
          <DeclaredClass kind={e.kind} />
          {e.snapshot_id && <code className={styles.muted}>{e.snapshot_id}</code>}
        </span>
      ),
      meta: (
        <span className={styles.timelineMeta}>
          {e.created_by.display_name}
          <Button variant="tertiary" size="sm" iconStart="eye" onPress={() => setOpen(e)}>
            Ko‘rish
          </Button>
        </span>
      ),
    }))
  return (
    <>
      <Timeline label="Dalillar xronologiyasi" items={items} />
      {open && <EvidenceDrawer caseId={detail.id} item={open} onClose={() => setOpen(null)} />}
    </>
  )
}

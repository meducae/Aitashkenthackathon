/**
 * Ma’lumot va metodologiya (/manbalar): where every number on the other screens comes from. Sources and their
 * integration state (a fiscal source awaiting authorization is listed as a prerequisite, with no data), the current
 * snapshot's inventory and quality, ingestion history, the legal documents the registries are parsed from, simulation
 * parameter provenance and calibration, and the snapshot builds. Read-only; the tab is a history entry in the URL, filters and drawers replace it.
 */
import { useSearchParams } from 'react-router'
import { Badge, PageHeader, Table, Tabs, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { useSnapshots, type SnapshotOut } from './api'
import { MethodSummary } from '../method/MethodSummary'
import { DatasetsPanel } from './DatasetsPanel'
import { DocumentsPanel, MethodsPanel } from './MethodsPanels'
import { TABS, look, type Look, type Tab } from './model'
import { queryState } from './QueryState'
import { RunsPanel } from './RunsPanel'
import { SourcesPanel } from './SourcesPanel'
import styles from './SourcesPage.module.css'


const SNAPSHOT_STATUS: Record<string, Look> = {
  building: { label: 'Qurilmoqda', tone: 'info', icon: 'pulse' },
  ready: { label: 'Tayyor', tone: 'success', icon: 'check-circle' },
  failed: { label: 'Muvaffaqiyatsiz', tone: 'critical', icon: 'critical' },
  retired: { label: 'Arxivda', tone: 'neutral', icon: 'history' },
}

const SNAPSHOT_COLUMNS: TableColumn<SnapshotOut>[] = [
  {
    id: 'id',
    header: 'Snapshot',
    isRowHeader: true,
    cell: (s) => (
      <div className={styles.cellStack}>
        <code>{s.id}</code>
        {s.is_current && (
          <Badge tone="primary" icon="check" size="sm">
            Joriy
          </Badge>
        )}
      </div>
    ),
  },
  {
    id: 'status',
    header: 'Holat',
    cell: (s) => {
      const l = look(SNAPSHOT_STATUS, s.status)
      return (
        <Badge tone={l.tone} icon={l.icon} size="sm">
          {l.label}
        </Badge>
      )
    },
  },
  { id: 'created', header: 'Boshlandi', cell: (s) => formatDateTime(s.created_at) },
  { id: 'seconds', header: 'Qurish, s', numeric: true, cell: (s) => (s.seconds === null ? '—' : formatNumber(s.seconds, 1)) },
  { id: 'datasets', header: 'To‘plamlar', numeric: true, cell: (s) => formatNumber(s.datasets.length) },
  { id: 'size', header: 'Hajm, MiB', numeric: true, cell: (s) => (s.bytes === null ? '—' : formatNumber(s.bytes / 1_048_576, 1)) },
  { id: 'contract', header: 'Shartnoma', cell: (s) => <code>{s.contract_version}</code> },
]

function SnapshotsPanel() {
  const snapshotsQ = useSnapshots()
  const state = queryState(snapshotsQ, 'Snapshotlar', 'sources.read')
  if (state) return state
  return (
    <div className={styles.stack}>
      <p className={styles.muted}>
        Tahliliy snapshot bitta deterministik qurishda saqlangan fayllardan yaratiladi; barcha ekranlar joriy snapshotni
        o‘qiydi.
      </p>
      <Table
        caption="Snapshotlar"
        hideCaption
        columns={SNAPSHOT_COLUMNS}
        rows={snapshotsQ.data ?? []}
        getRowId={(s) => s.id}
        isRowHighlighted={(s) => s.is_current}
        emptyMessage="Snapshot hali qurilmagan (`xray snapshot build`)."
      />
    </div>
  )
}

export default function SourcesPage() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab: Tab = (TABS as readonly string[]).includes(raw ?? '') ? (raw as Tab) : 'manbalar'
  const setTab = (key: string) => {
    const next = new URLSearchParams()
    if (key !== 'manbalar') next.set('tab', key)
    setParams(next)
  }

  return (
    <div className={styles.page}>
      <PageHeader
        title="Ma’lumot va metodologiya"
        description="Manbalar, ularning holati va yangiligi, yuklash tarixi va sifat, reyestrlar olingan me’yoriy hujjatlar, simulyatsiya parametrlarining kelib chiqishi."
      />
      <Tabs
        label="Ma’lumot va metodologiya bo‘limlari"
        selectedKey={tab}
        onSelectionChange={setTab}
        items={[
          { id: 'manbalar', label: 'Manbalar', content: <SourcesPanel /> },
          { id: 'toplamlar', label: 'To‘plamlar va sifat', content: <DatasetsPanel /> },
          { id: 'yuklash', label: 'Yuklash tarixi', content: <RunsPanel /> },
          { id: 'hujjatlar', label: 'Me’yoriy hujjatlar', content: <DocumentsPanel /> },
          { id: 'metod', label: 'Parametrlar va kalibrlash', content: <MethodsPanel /> },
          { id: 'usul', label: 'Detektor usuli', content: <MethodSummary /> },
          { id: 'snapshot', label: 'Snapshotlar', content: <SnapshotsPanel /> },
        ]}
      />
    </div>
  )
}

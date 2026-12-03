/**
 * The source registry: data class, integration state (with the reason when it is not live), freshness of the newest
 * observation in the current snapshot, ingested files and the last run. A source awaiting authorization (fiscal
 * receipts) is listed with its missing prerequisite and no data: there is no integration to show.
 */
import { Badge, Notice, Table, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { useSources, type SourceOut } from './api'
import { FreshnessBoard } from './FreshnessBoard'
import { FRESHNESS, INTEGRATION, RUN_STATUS, freshnessText, look, sharedNotes } from './model'
import { queryState } from './QueryState'
import styles from './SourcesPage.module.css'

function StatusBadge({ table, value }: { table: typeof INTEGRATION; value: string | null | undefined }) {
  const l = look(table, value)
  return (
    <Badge tone={l.tone} icon={l.icon} size="sm">
      {l.label}
    </Badge>
  )
}

function columns(shared: ReadonlySet<string>): TableColumn<SourceOut>[] {
  return [
    {
      id: 'source',
      header: 'Manba',
      isRowHeader: true,
      width: '30%',
      cell: (s) => (
        <div className={styles.cellStack}>
          <strong>{s.name}</strong>
          {s.description && (
            <span className={`${styles.muted} ${styles.clamp}`} title={s.description}>
              {s.description}
            </span>
          )}
          {s.homepage_url && <SourceLink url={s.homepage_url} label={s.attribution ?? 'Manba sahifasi'} />}
        </div>
      ),
    },
    { id: 'class', header: 'Ma’lumot sinfi', cell: (s) => <DataClassBadge value={s.provenance} size="sm" /> },
    {
      id: 'integration',
      header: 'Integratsiya',
      width: '26%',
      cell: (s) => (
        <div className={styles.cellStack}>
          <StatusBadge table={INTEGRATION} value={s.integration_state} />
          {s.integration_note && !shared.has(s.integration_note) && (
            <span className={styles.muted}>{s.integration_note}</span>
          )}
        </div>
      ),
    },
    {
      id: 'freshness',
      header: 'Yangilik',
      cell: (s) => (
        <div className={styles.cellStack}>
          <StatusBadge table={FRESHNESS} value={s.freshness.status} />
          <span className={styles.muted}>{freshnessText(s.freshness)}</span>
          {!s.freshness.data_coverage_end && s.freshness.note && <span className={styles.muted}>{s.freshness.note}</span>}
        </div>
      ),
    },
    {
      id: 'ingest',
      header: 'Yuklash',
      cell: (s) => (
        <div className={styles.cellStack}>
          {s.last_run ? (
            <>
              <StatusBadge table={RUN_STATUS} value={s.last_run.status} />
              <span className={styles.muted}>{formatDateTime(s.last_run.finished_at ?? s.last_run.started_at)}</span>
            </>
          ) : (
            <span className={styles.muted}>Hali yuklanmagan</span>
          )}
          <span className={styles.muted}>
            {formatNumber(s.files_ingested)} fayl
            {s.files_rejected > 0 && `, ${formatNumber(s.files_rejected)} rad etilgan`}
          </span>
          {s.adapter === 'regulatory' && <span className={styles.muted}>Normativ modul yuklaydi</span>}
        </div>
      ),
    },
  ]
}

export function SourcesPanel() {
  const sourcesQ = useSources()
  const state = queryState(sourcesQ, 'Manbalar ro‘yxati', 'sources.read')
  if (state) return state
  const sources = sourcesQ.data ?? []
  const shared = sharedNotes(sources)
  return (
    <div className={styles.stack}>
      <FreshnessBoard sources={sources} />
      {shared.map((note) => (
        <Notice key={note} tone="info" title={`${formatNumber(sources.filter((s) => s.integration_note === note).length)} manba uchun`}>
          {note}
        </Notice>
      ))}
      <Table
        caption="Ma’lumot manbalari"
        hideCaption
        columns={columns(new Set(shared))}
        rows={sources}
        getRowId={(s) => s.id}
        isRowHighlighted={(s) => s.integration_state === 'awaiting_authorization' || s.integration_state === 'error'}
        emptyMessage="Manbalar ro‘yxati bo‘sh: `xray sources seed` hali bajarilmagan."
      />
    </div>
  )
}

/**
 * Registry versions and methodology: the legal documents the registries are parsed from (each stored edition with its
 * retrieval time and sha256), the simulation parameter set with each value's provenance, and the calibration runs.
 */
import { Link as RouterLink } from 'react-router'
import { Badge, DescriptionList, Section, Table, type TableColumn } from '../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { useCalibrations, useDocuments, useParameters, type CalibrationRunOut, type DocumentOut, type ParameterSetOut } from './api'
import {
  IDENTIFIABILITY,
  PARAMETER_SET_STATUS,
  RUN_STATUS,
  VERSION_STATUS,
  countsInOrder,
  formatParameterValue,
  labelOf,
  look,
  shortSha,
} from './model'
import { queryState } from './QueryState'
import styles from './SourcesPage.module.css'

type Version = DocumentOut['versions'][number]
type Parameter = Record<string, unknown>

const VERSION_COLUMNS: TableColumn<Version>[] = [
  { id: 'edition', header: 'Tahrir sanasi', isRowHeader: true, cell: (v) => formatDate(v.edition_date) },
  { id: 'status', header: 'Holat', cell: (v) => labelOf(VERSION_STATUS, v.status) },
  { id: 'retrieved', header: 'Olingan', cell: (v) => formatDateTime(v.retrieved_at) },
  { id: 'sha', header: 'sha256', cell: (v) => <code title={v.sha256}>{shortSha(v.sha256)}</code> },
  { id: 'url', header: 'Matn', cell: (v) => <SourceLink url={v.url} label="Matn" /> },
]

export function DocumentsPanel() {
  const docsQ = useDocuments()
  const state = queryState(docsQ, 'Me’yoriy hujjatlar', 'market.read')
  if (state) return state
  const docs = docsQ.data ?? []
  if (!docs.length) return <p className={styles.muted}>Me’yoriy hujjatlar hali yuklanmagan.</p>
  return (
    <div className={styles.stack}>
      <p className={styles.muted}>
        Reyestrlar saqlangan rasmiy matndan qayta hisoblanadi; har bir tahrir URL, olingan vaqt va sha256 bilan saqlanadi.
      </p>
      {docs.map((d) => (
        <Section key={d.slug} level={3} title={d.title} description={`${d.issuer} · № ${d.number} · ${formatDate(d.adopted_on)}`}
                 actions={<SourceLink url={d.url} label="Rasmiy matn" />}>
          <Table caption={`${d.title}: tahrirlar`} hideCaption columns={VERSION_COLUMNS} rows={d.versions}
                 getRowId={(v) => v.id} emptyMessage="Saqlangan tahrir yo‘q." />
        </Section>
      ))}
    </div>
  )
}

const text = (value: unknown): string => (value === null || value === undefined || value === '' ? '—' : String(value))

const PARAMETER_COLUMNS: TableColumn<Parameter>[] = [
  { id: 'name', header: 'Parametr', isRowHeader: true, cell: (p) => <code>{text(p.name)}</code> },
  { id: 'scope', header: 'Daraja', cell: (p) => text(p.scope) },
  {
    id: 'value',
    header: 'Qiymat',
    numeric: true,
    cell: (p) => `${formatParameterValue(p.value)} ${p.unit ? String(p.unit) : ''}`.trim(),
  },
  {
    id: 'identifiability',
    header: 'Kelib chiqishi',
    cell: (p) => {
      const l = look(IDENTIFIABILITY, typeof p.identifiability === 'string' ? p.identifiability : null)
      return (
        <Badge tone={l.tone} icon={l.icon} size="sm">
          {l.label}
        </Badge>
      )
    },
  },
  { id: 'source', header: 'Manba / usul', width: '34%', cell: (p) => `${text(p.source)} · ${text(p.method)}` },
  { id: 'date', header: 'Kalibrlangan', cell: (p) => (p.calibration_date ? formatDate(String(p.calibration_date)) : '—') },
]

const CALIBRATION_COLUMNS: TableColumn<CalibrationRunOut>[] = [
  { id: 'created', header: 'Boshlandi', isRowHeader: true, cell: (c) => (typeof c.created_at === 'string' ? formatDateTime(c.created_at) : '—') },
  { id: 'method', header: 'Usul', cell: (c) => c.method },
  {
    id: 'status',
    header: 'Holat',
    cell: (c) => {
      const l = look(RUN_STATUS, c.status)
      return (
        <Badge tone={l.tone} icon={l.icon} size="sm">
          {l.label}
        </Badge>
      )
    },
  },
  { id: 'class', header: 'Ma’lumot sinfi', cell: (c) => (c.data_class ? <DataClassBadge value={c.data_class} size="sm" /> : '—') },
  { id: 'output', header: 'Natija to‘plami', cell: (c) => (c.output_parameter_set_id ? <code>{shortSha(c.output_parameter_set_id, 8)}</code> : '—') },
]

function ParameterSet({ set }: { set: ParameterSetOut }) {
  const counts = countsInOrder(set.counts, Object.fromEntries(Object.entries(IDENTIFIABILITY).map(([k, l]) => [k, l.label])))
  const rows = set.parameters as Parameter[]
  return (
    <div className={styles.stack}>
      <DescriptionList
        items={[
          { id: 'name', term: 'To‘plam', description: `${set.name}${set.version === null ? '' : ` · v${set.version}`}` },
          { id: 'status', term: 'Holat', description: labelOf(PARAMETER_SET_STATUS, set.status) },
          { id: 'registry', term: 'Parametrlar ro‘yxati', description: <code>{set.registry_version}</code> },
          { id: 'calibration', term: 'Kalibrlash', description: set.calibration_run_id ? <code>{set.calibration_run_id}</code> : 'yo‘q' },
          { id: 'note', term: 'Izoh', description: set.note_uz },
        ]}
      />
      <ul className={styles.inlineList} aria-label="Parametrlar kelib chiqishi bo‘yicha">
        {counts.map((c) => (
          <li key={c.key}>
            {c.label}: <strong>{formatNumber(c.count)}</strong>
          </li>
        ))}
      </ul>
      <Table caption={`Parametrlar (${formatNumber(rows.length)})`} hideCaption columns={PARAMETER_COLUMNS} rows={rows}
             getRowId={(p) => text(p.name)} />
    </div>
  )
}

export function MethodsPanel() {
  const paramsQ = useParameters()
  const calibrationsQ = useCalibrations()
  const paramsState = queryState(paramsQ, 'Simulyatsiya parametrlari', 'market.read')
  const calibrationState = queryState(calibrationsQ, 'Kalibrlash yurishlari', 'market.read')
  const calibrations = calibrationsQ.data?.items ?? []
  return (
    <div className={styles.stack}>
      <p className={styles.muted}>
        Usullar va cheklovlar <RouterLink to="/manbalar?tab=usul">“Detektor usuli” bo‘limida</RouterLink>; to‘plamlar va sifat
        tekshiruvlari <RouterLink to="/manbalar?tab=toplamlar">“To‘plamlar va sifat” bo‘limida</RouterLink>.
      </p>
      <Section level={3} title="Simulyatsiya parametrlari va ularning kelib chiqishi"
               description="Har bir qiymat: bevosita kuzatilgan, ma’lumotdan baholangan, tadqiqotdan olingan yoki ssenariy farazi.">
        {paramsState ?? (paramsQ.data ? <ParameterSet set={paramsQ.data} /> : null)}
      </Section>
      <Section level={3} title="Kalibrlash yurishlari" description="Simulyator parametrlari kuzatilgan maqsadlarga moslangan yurishlar.">
        {calibrationState ?? (
          <Table caption="Kalibrlash yurishlari" hideCaption columns={CALIBRATION_COLUMNS} rows={calibrations}
                 getRowId={(c) => c.id} emptyMessage="Kalibrlash hali bajarilmagan: parametrlar ssenariy farazlari." />
        )}
      </Section>
    </div>
  )
}

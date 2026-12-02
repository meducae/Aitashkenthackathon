/**
 * The current snapshot's inventory: each dataset's class, coverage, rows, trading calendar and files (with sha256),
 * and its quality report on demand: rule violations, reliability states, analyst decisions, missing published values
 * and column profiles.
 */
import { useState } from 'react'
import {
  Button,
  DescriptionList,
  Disclosure,
  Drawer,
  Notice,
  Table,
  type TableColumn,
} from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { useDatasets, useQuality, type DatasetInventoryOut, type DatasetQualityOut } from './api'
import { CALENDAR_BASIS, DECISIONS, RELIABILITY, RULE_CLASS, countsInOrder, labelOf, shortSha } from './model'
import { queryState } from './QueryState'
import styles from './SourcesPage.module.css'

type Rule = DatasetQualityOut['rules'][number]
type Profile = DatasetQualityOut['profiles'][number]
type DatasetFile = DatasetInventoryOut['files'][number]

const RULE_COLUMNS: TableColumn<Rule>[] = [
  { id: 'rule', header: 'Qoida', isRowHeader: true, cell: (r) => <code>{r.rule_id}</code> },
  { id: 'title', header: 'Tavsif', width: '40%', cell: (r) => r.title },
  { id: 'class', header: 'Sinf', cell: (r) => labelOf(RULE_CLASS, r.classification) },
  { id: 'excludes', header: 'Tahlildan chiqaradi', cell: (r) => (r.excludes ? 'Ha' : 'Yo‘q') },
  { id: 'violations', header: 'Buzilishlar', numeric: true, cell: (r) => formatNumber(r.violations) },
]

const FILE_COLUMNS: TableColumn<DatasetFile>[] = [
  { id: 'name', header: 'Fayl', isRowHeader: true, cell: (f) => f.name },
  { id: 'rows', header: 'Qatorlar', numeric: true, cell: (f) => formatNumber(f.rows) },
  { id: 'sha', header: 'sha256', cell: (f) => <code title={f.sha256}>{shortSha(f.sha256)}</code> },
  {
    id: 'origin',
    header: 'Kelib chiqishi',
    cell: (f) =>
      f.origin_ref?.startsWith('http') ? <SourceLink url={f.origin_ref} label="URL" /> : <code>{f.origin_ref ?? '—'}</code>,
  },
]

const PROFILE_COLUMNS: TableColumn<Profile>[] = [
  { id: 'column', header: 'Ustun', isRowHeader: true, cell: (p) => <code>{`${p.table_name}.${p.column_name}`}</code> },
  { id: 'type', header: 'Tur', cell: (p) => p.data_type },
  { id: 'non_null', header: 'Qiymatli', numeric: true, cell: (p) => formatNumber(p.non_null) },
  { id: 'nulls', header: 'Bo‘sh', numeric: true, cell: (p) => formatNumber(p.nulls) },
  { id: 'distinct', header: 'Turli', numeric: true, cell: (p) => (p.distinct_count === null ? '—' : formatNumber(p.distinct_count)) },
  { id: 'range', header: 'Oraliq', cell: (p) => (p.min_value === null ? '—' : `${p.min_value} … ${p.max_value}`) },
]

function Counts({ counts, order, label }: { counts: Record<string, number>; order: Record<string, string>; label: string }) {
  const items = countsInOrder(counts, order)
  if (!items.length) return <span className={styles.muted}>—</span>
  return (
    <ul className={styles.inlineList} aria-label={label}>
      {items.map((i) => (
        <li key={i.key}>
          {i.label}: <strong>{formatNumber(i.count)}</strong>
        </li>
      ))}
    </ul>
  )
}

function QualityView({ dataset }: { dataset: DatasetInventoryOut }) {
  const qualityQ = useQuality(dataset.dataset_id)
  const state = queryState(qualityQ, 'Sifat hisoboti')
  if (state) return state
  const q = qualityQ.data
  if (!q) return null
  const violating = q.rules.filter((r) => r.violations > 0).length
  return (
    <div className={styles.stack}>
      <NonObservedNotice value={q.data_class} datasetLabel={dataset.label} />
      <DescriptionList
        items={[
          { id: 'class', term: 'Ma’lumot sinfi', description: <DataClassBadge value={q.data_class} size="sm" /> },
          { id: 'snapshot', term: 'Snapshot', description: <code>{q.snapshot_id}</code> },
          {
            id: 'states',
            term: 'Ishonchlilik holati',
            description: <Counts counts={q.reliability_states} order={RELIABILITY} label="Ishonchlilik holatlari" />,
          },
          { id: 'decisions', term: 'Tahlilchi qarorlari', description: <Counts counts={q.decisions} order={DECISIONS} label="Qarorlar" /> },
          {
            id: 'missing',
            term: 'E’lon qilinmagan qiymatlar',
            description: formatNumber(q.missing_published_values),
            note: 'Manbada bo‘sh yoki nol katak: narx emas, bo‘shliq sifatida saqlanadi.',
          },
          {
            id: 'unmapped',
            term: 'Mahsulotga bog‘lanmagan qatorlar',
            description: formatNumber(q.unmapped_series),
            note: 'Ishonchli mahsulot moslamasi yo‘q: kuzatuvlar qatlamiga kiritilmagan.',
          },
        ]}
      />
      {q.rules.length > 0 ? (
        <Table
          caption={`Sifat qoidalari (${formatNumber(q.rules.length)}, buzilgani ${formatNumber(violating)})`}
          columns={RULE_COLUMNS}
          rows={q.rules}
          getRowId={(r) => r.rule_id}
          isRowHighlighted={(r) => r.violations > 0}
          layout="stacked"
        />
      ) : (
        <p className={styles.muted}>Bu to‘plam uchun yozuv darajasidagi qoidalar yo‘q: tekshiruv yuklashda (ustunlar, birliklar, sanalar).</p>
      )}
      {q.profiles.length > 0 && (
        <Disclosure title={`Ustun profillari (${formatNumber(q.profiles.length)})`} headingLevel={4}>
          <Table caption="Ustun profillari" hideCaption columns={PROFILE_COLUMNS} rows={q.profiles}
                 getRowId={(p) => `${p.table_name}.${p.column_name}`} layout="stacked" />
        </Disclosure>
      )}
    </div>
  )
}

export function DatasetsPanel() {
  const datasetsQ = useDatasets()
  const [open, setOpen] = useState<DatasetInventoryOut | null>(null)
  const state = queryState(datasetsQ, 'Ma’lumotlar to‘plamlari', 'sources.read')
  if (state) return state
  const datasets = datasetsQ.data ?? []

  const columns: TableColumn<DatasetInventoryOut>[] = [
    {
      id: 'dataset',
      header: 'To‘plam',
      isRowHeader: true,
      width: '28%',
      cell: (d) => (
        <div className={styles.cellStack}>
          <strong>{d.label}</strong>
          <code>{d.dataset_id}</code>
        </div>
      ),
    },
    { id: 'class', header: 'Ma’lumot sinfi', cell: (d) => <DataClassBadge value={d.data_class} size="sm" /> },
    { id: 'coverage', header: 'Qamrov', cell: (d) => `${formatDate(d.coverage_start)} – ${formatDate(d.coverage_end)}` },
    { id: 'rows', header: 'Yozuvlar', numeric: true, cell: (d) => formatNumber(d.rows) },
    {
      id: 'calendar',
      header: 'Savdo kalendari',
      cell: (d) =>
        d.calendar ? (
          <div className={styles.cellStack}>
            <span>{labelOf(CALENDAR_BASIS, d.calendar.basis)}</span>
            <span className={styles.muted}>
              {formatNumber(d.calendar.trading_days)} savdo kuni / {formatNumber(d.calendar.days)} kun
            </span>
          </div>
        ) : (
          <span className={styles.muted}>Kalendar yo‘q</span>
        ),
    },
    {
      id: 'files',
      header: 'Fayllar',
      numeric: true,
      cell: (d) => formatNumber(d.files.length),
    },
    {
      id: 'quality',
      header: 'Sifat',
      label: 'Sifat',
      cell: (d) => (
        <Button size="sm" variant="secondary" aria-label={`Sifat hisoboti: ${d.label}`} onPress={() => setOpen(d)}>
          Hisobot
        </Button>
      ),
    },
  ]

  return (
    <div className={styles.stack}>
      {datasets.length > 0 && (
        <p className={styles.muted}>
          Snapshot <code>{datasets[0].snapshot_id}</code>: {formatNumber(datasets.length)} to‘plam. Har bir to‘plam bitta
          ma’lumot sinfiga tegishli; sinflar bitta tahlilda aralashtirilmaydi.
        </p>
      )}
      {datasets.some((d) => d.data_class === 'synthetic_evaluation') && (
        <Notice tone="warning" title="Sintetik baholash to‘plami">
          Faqat sintetik baholash rejimida ishlatiladi; uning narxlari bozor yoki chakana narx emas, sotuvchilar kod bilan.
        </Notice>
      )}
      <Table
        caption="Joriy snapshotdagi ma’lumotlar to‘plamlari"
        hideCaption
        columns={columns}
        rows={datasets}
        getRowId={(d) => d.dataset_id}
        emptyMessage="Joriy snapshotda to‘plam yo‘q."
      />
      {open && (
        <Drawer
          title={`Sifat: ${open.label}`}
          isOpen
          onOpenChange={(isOpen) => !isOpen && setOpen(null)}
          size="lg"
        >
          <div className={styles.stack}>
            {open.notes.length > 0 && (
              <Notice tone="info" title="To‘plam izohlari">
                <ul className={styles.plainList}>
                  {open.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </Notice>
            )}
            <Table caption={`Fayllar (${formatNumber(open.files.length)})`} columns={FILE_COLUMNS} rows={open.files}
                   getRowId={(f) => f.file_id} layout="stacked" />
            <QualityView dataset={open} />
          </div>
        </Drawer>
      )}
    </div>
  )
}

/**
 * System status (admin.system): server version, database, analytical snapshot, background jobs by status and the
 * jobs that are queued, running or failed. The API does not report the worker's heartbeat, so worker health is read
 * from the queue; the panel says so instead of showing a made-up "worker alive" light.
 */
import { Badge, DescriptionList, Notice, Section, Table, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { useJobs, useSystem, type Job } from './api'
import { JOB_STATUS, look } from './model'
import { queryState } from './QueryState'
import styles from './Admin.module.css'

const STATUS_ORDER = ['queued', 'running', 'succeeded', 'failed', 'cancelled']

const ERROR_REASON: Record<string, string> = {
  worker_lost: 'Ishchi jarayon to‘xtagan, ish navbatga qaytarilgan',
  exception: 'Xatolik bilan tugagan',
  no_handler: 'Bu turdagi ish uchun ishlov beruvchi yo‘q',
  cancelled: 'Bekor qilingan',
}

function jobError(job: Job): string | null {
  const e = job.error as { reason?: string; type?: string; message?: string } | null
  if (!e) return null
  const reason = e.reason ? (ERROR_REASON[e.reason] ?? e.reason) : null
  return [reason, e.type, e.message].filter(Boolean).join(': ')
}

const JOB_COLUMNS: TableColumn<Job>[] = [
  { id: 'kind', header: 'Ish turi', isRowHeader: true, cell: (j) => <code>{j.kind}</code> },
  {
    id: 'status',
    header: 'Holat',
    cell: (j) => {
      const l = look(JOB_STATUS, j.status)
      return (
        <Badge tone={l.tone} icon={l.icon} size="sm">
          {l.label}
        </Badge>
      )
    },
  },
  { id: 'created', header: 'Yaratilgan', cell: (j) => formatDateTime(j.created_at) },
  { id: 'started', header: 'Boshlangan', cell: (j) => (j.started_at ? formatDateTime(j.started_at) : '—') },
  { id: 'attempts', header: 'Urinish', numeric: true, cell: (j) => `${formatNumber(j.attempts)} / ${formatNumber(j.max_attempts)}` },
  { id: 'error', header: 'Xato', cell: (j) => jobError(j) ?? '—' },
]

function JobList({ status, title, empty }: { status: 'queued' | 'running' | 'failed'; title: string; empty: string }) {
  const jobsQ = useJobs(status)
  const state = queryState(jobsQ, title, 'admin.system')
  return (
    <Section title={title} level={3}>
      {state ?? (
        <>
          {jobsQ.data && jobsQ.data.total > jobsQ.data.items.length && (
            <p className={styles.muted}>
              Eng yangi {formatNumber(jobsQ.data.items.length)} tasi ko‘rsatilgan, jami {formatNumber(jobsQ.data.total)}.
            </p>
          )}
          <Table caption={title} hideCaption columns={JOB_COLUMNS} rows={jobsQ.data?.items ?? []} getRowId={(j) => j.id} emptyMessage={empty} />
        </>
      )}
    </Section>
  )
}

export function SystemPanel() {
  const systemQ = useSystem()
  const state = queryState(systemQ, 'Tizim holati', 'admin.system')
  if (state) return state
  const s = systemQ.data!
  const statuses = [...STATUS_ORDER.filter((k) => k in s.jobs_by_status), ...Object.keys(s.jobs_by_status).filter((k) => !STATUS_ORDER.includes(k))]

  return (
    <div className={styles.stack}>
      <Section title="Server" level={3}>
        <DescriptionList
          items={[
            { id: 'version', term: 'Versiya', description: <code>{s.version}</code> },
            {
              id: 'db',
              term: 'Ma’lumotlar bazasi',
              description: s.database ? (
                <Badge tone="success" icon="check-circle" size="sm">
                  Ulangan
                </Badge>
              ) : (
                <Badge tone="critical" icon="critical" size="sm">
                  Ulanmagan
                </Badge>
              ),
            },
            {
              id: 'snapshot',
              term: 'Joriy tahliliy snapshot',
              description: s.current_snapshot ? <code>{s.current_snapshot}</code> : 'Snapshot hali qurilmagan',
            },
            { id: 'ready', term: 'Tayyor snapshotlar', description: formatNumber(s.snapshots_ready) },
            {
              id: 'kinds',
              term: 'Ro‘yxatdagi ish turlari',
              description: (
                <span className={styles.badges}>
                  {s.job_kinds.map((k) => (
                    <code key={k}>{k}</code>
                  ))}
                </span>
              ),
            },
          ]}
        />
      </Section>

      <Section title="Fon ishlari" level={3}>
        <Notice tone="info" live="off">
          API ishchi jarayonning yurak urishini (heartbeat) bermaydi. Ishchi holatini navbatdan bilish mumkin: navbatda
          uzoq turgan ishlar yoki “ishchi jarayon to‘xtagan” xatosi ishchi ishlamayotganini bildirishi mumkin.
        </Notice>
        <Table
          caption="Ishlar holat bo‘yicha"
          columns={[
            {
              id: 'status',
              header: 'Holat',
              isRowHeader: true,
              cell: (k: string) => {
                const l = look(JOB_STATUS, k)
                return (
                  <Badge tone={l.tone} icon={l.icon} size="sm">
                    {l.label}
                  </Badge>
                )
              },
            },
            { id: 'count', header: 'Ishlar soni', numeric: true, cell: (k: string) => formatNumber(s.jobs_by_status[k]) },
          ]}
          rows={statuses}
          getRowId={(k) => k}
          emptyMessage="Hali birorta fon ishi bo‘lmagan."
        />
      </Section>

      <JobList status="running" title="Bajarilayotgan ishlar" empty="Hozir bajarilayotgan ish yo‘q." />
      <JobList status="queued" title="Navbatdagi ishlar" empty="Navbat bo‘sh." />
      <JobList status="failed" title="Muvaffaqiyatsiz ishlar" empty="Muvaffaqiyatsiz ish yo‘q." />
    </div>
  )
}

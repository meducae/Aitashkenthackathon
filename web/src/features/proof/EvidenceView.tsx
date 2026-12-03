import { problemMessage } from '../../api/client'
import { Badge, CopyButton, DescriptionList, ErrorState, Skeleton, Table, type TableColumn } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { evidencePackUrl, formatSpan, hostOf, useEvidence, type PublicEvidence } from './api'
import styles from './ProvenKpis.module.css'

type Row = PublicEvidence['rows'][number]

const ROLE: Record<Row['role'], string> = {
  start: 'Boshlang‘ich',
  end: 'Oxirgi',
  value: 'Qiymat',
  context: 'Oraliq (formulaga kirmaydi)',
}

/**
 * The proof of one shown number: the formula and exact value, the rows it was computed from with their file and line,
 * the stored source files with their sha256, its limitations, the evidence pack and the command that recomputes it
 * from the stored raw files. Loaded when opened.
 */
export function EvidenceView({ numberId }: { numberId: string }) {
  const q = useEvidence(numberId)
  if (q.isPending) {
    return (
      <div className={styles.evidence} aria-busy="true">
        <Skeleton width="60%" height="1.5rem" shape="block" />
        <Skeleton width="100%" height="8rem" shape="block" />
      </div>
    )
  }
  if (q.isError) {
    return <ErrorState title="Isbot yuklanmadi" description={problemMessage(q.error)} onRetry={() => q.refetch()} isRetrying={q.isFetching} />
  }
  return <Evidence ev={q.data} />
}

function Evidence({ ev }: { ev: PublicEvidence }) {
  const fileNo = new Map(ev.sources.map((s, i) => [s.file_sha256, i + 1]))
  const fileOf = (r: Row) => {
    const n = fileNo.get(r.file_sha256)
    const name = n ? `${n}-fayl` : r.url ? hostOf(r.url) : '–'
    return r.url ? (
      <a href={r.url} target="_blank" rel="noreferrer noopener" className={styles.nowrap}>
        {name}
      </a>
    ) : (
      <span className={styles.nowrap}>{name}</span>
    )
  }
  // When every row is the same series, its name goes in the caption once instead of a repeated column, so the file
  // and line columns stay in view in the drawer.
  const labels = new Set(ev.rows.map((r) => r.label))
  const oneLabel = labels.size === 1 ? [...labels][0] : null
  // Likewise one unit for every row goes in the value column's header (the Table's rule for numeric columns).
  const units = new Set(ev.rows.map((r) => r.unit))
  const oneUnit = units.size === 1 ? [...units][0] : null
  const columns: TableColumn<Row>[] = [
    { id: 'role', header: 'Rol', cell: (r) => ROLE[r.role], isRowHeader: oneLabel !== null },
    { id: 'date', header: 'Sana', cell: (r) => formatDate(r.obs_date) },
    ...(oneLabel === null ? [{ id: 'label', header: 'Nomi', cell: (r: Row) => r.label, isRowHeader: true }] : []),
    oneUnit !== null
      ? { id: 'value', header: oneUnit ? `Qiymat, ${oneUnit}` : 'Qiymat', numeric: true, cell: (r: Row) => r.value }
      : { id: 'value', header: 'Qiymat', numeric: true, cell: (r: Row) => (r.unit ? `${r.value} ${r.unit}` : r.value) },
    { id: 'file', header: 'Fayl', cell: fileOf },
    { id: 'line', header: 'Qator', numeric: true, cell: (r) => (r.line > 0 ? r.line : '–') },
  ]
  const span = ev.window_start && ev.window_end ? formatSpan(ev.window_start, ev.window_end) : formatDate(ev.as_of)

  return (
    <div className={styles.evidence}>
      <div className={styles.head}>
        <p className={styles.title}>{ev.title_uz}</p>
        <p className={styles.value}>{ev.shown}</p>
        <p className={styles.status}>
          {ev.stale ? (
            <Badge tone="warning" size="sm">
              Eskirgan · holati {formatDate(ev.as_of)}
            </Badge>
          ) : (
            <Badge tone="success" size="sm">
              Joriy · holati {formatDate(ev.as_of)}
            </Badge>
          )}
          <span>Snapshot {ev.snapshot_id}</span>
        </p>
      </div>

      <DescriptionList
        layout="stacked"
        items={[
          { id: 'formula', term: 'Formula', description: ev.formula },
          {
            id: 'exact',
            term: 'Aniq qiymat',
            description: `${ev.value} · ${ev.precision} kasr xonasigacha yaxlitlanib: ${ev.shown}`,
          },
          { id: 'period', term: 'Davr', description: span },
          { id: 'method', term: 'Metod', description: `${ev.method_id}, versiya ${ev.method_version}` },
        ]}
      />

      <Table
        caption={oneLabel === null ? 'Hisobga kirgan qatorlar' : `Hisobga kirgan qatorlar · ${oneLabel}`}
        columns={columns}
        rows={ev.rows}
        getRowId={(r) => r.observation_id}
        layout="auto"
      />
      <p className={styles.hint}>
        Qator: CSV faylda faylning o‘z qatori (sarlavha = 1); HTML sahifa jadvalida sarlavhadan keyingi qator tartibi
        (birinchi ma’lumot qatori = 1).
      </p>

      <section aria-labelledby={`${ev.number_id}-files`}>
        <h3 id={`${ev.number_id}-files`} className={styles.h}>
          Manba fayllari
        </h3>
        <ol className={styles.files}>
          {ev.sources.map((s, i) => (
            <li key={s.file_sha256 || `${s.file_name}-${i}`}>
              <p>
                <strong>{i + 1}-fayl</strong> · {s.file_name}
                {s.bytes != null ? ` · ${formatNumber(s.bytes)} bayt` : ''}
                {s.retrieved_at ? ` · olingan: ${formatDateTime(s.retrieved_at)}` : ''}
              </p>
              {s.url && (
                <p>
                  <a href={s.url} target="_blank" rel="noreferrer noopener" className={styles.url}>
                    {s.url}
                  </a>
                </p>
              )}
              {s.file_sha256 && (
                <p className={styles.hashRow}>
                  sha256 <code className={styles.code}>{s.file_sha256}</code>
                  <CopyButton value={s.file_sha256} label={`${i + 1}-fayl xeshidan nusxa olish`} />
                </p>
              )}
            </li>
          ))}
        </ol>
      </section>

      {ev.limitations.length > 0 && (
        <section aria-labelledby={`${ev.number_id}-limits`}>
          <h3 id={`${ev.number_id}-limits`} className={styles.h}>
            Cheklovlar
          </h3>
          <ul className={styles.limits}>
            {ev.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby={`${ev.number_id}-check`}>
        <h3 id={`${ev.number_id}-check`} className={styles.h}>
          Tekshirish
        </h3>
        <p>
          <a className={styles.pack} href={evidencePackUrl(ev.number_id)} download>
            <Icon name="download" size={16} />
            Isbot to‘plamini yuklab olish (zip)
          </a>
        </p>
        <p className={styles.hint}>
          To‘plamda: qatorlar (rows.csv), manba fayllari va sha256 (sources.csv), metod (method.json). Serverda saqlangan
          xom fayllardan qayta hisoblash:
        </p>
        <p className={styles.hashRow}>
          <code className={styles.code}>{ev.verify_command}</code>
          <CopyButton value={ev.verify_command} label="Tekshirish buyrug‘idan nusxa olish" />
        </p>
      </section>
    </div>
  )
}

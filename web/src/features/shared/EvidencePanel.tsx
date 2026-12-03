/**
 * "Manba dalillari": the rows a figure rests on, each traced to its stored file (name, sha256, line, raw row), the
 * ingestion run that stored it (retrieval time) and its source page, with the formula and the method version. A stored
 * value that differs from its raw row is flagged, never hidden.
 */
import { useEffect } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Link, Notice, Skeleton } from '../../design-system/components'
import { formatDateTime, formatDate, formatNumber } from '../../lib/format'
import { type Evidence, type EvidenceRole, versionNumber } from './evidence'
import styles from './EvidencePanel.module.css'

const ROLE: Record<EvidenceRole, string> = { before: 'oldingi narx', step: 'o‘sish', end: 'oxirgi narx' }
const URL_KEYS = new Set(['manba', 'source_url', 'url'])

export interface EvidencePanelProps {
  id?: string
  evidence: Evidence | undefined
  isPending: boolean
  error: unknown
  onRetry: () => void
}

export function EvidencePanel({ id, evidence, isPending, error, onRetry }: EvidencePanelProps) {
  // A link to "#<id>" (a headline figure's evidence) lands here once the rows are loaded.
  const loaded = Boolean(evidence)
  useEffect(() => {
    if (loaded && id && window.location.hash === `#${id}`) document.getElementById(id)?.scrollIntoView({ block: 'start' })
  }, [loaded, id])
  let body: React.ReactNode
  if (isPending) body = <Skeleton shape="block" height="8rem" />
  else if (error || !evidence) {
    body = (
      <Notice
        tone="critical"
        title="Manba dalillari yuklanmadi"
        action={
          <Button size="sm" variant="secondary" onPress={onRetry}>
            Qayta urinish
          </Button>
        }
      >
        {problemMessage(error)}
      </Notice>
    )
  } else {
    const mismatches = evidence.rows.filter((r) => r.check === 'mismatch').length
    body = (
      <>
        <p className={styles.formula}>
          {evidence.formula} ·{' '}
          <span className={styles.muted} title={`${evidence.method.id}@${evidence.method.version}`}>
            qoida versiyasi {versionNumber(evidence.method.version)}
          </span>
        </p>
        {mismatches > 0 && (
          <Notice tone="warning" title="Manba qatori mos kelmaydi">
            {formatNumber(mismatches)} ta kuzatuvning saqlangan sanasi yoki qiymati u ko‘rsatgan fayl qatoridagidan farq qiladi.
            Manba bog‘lanishi tekshirilmoqda; bu qatorlar tasdiqlangan dalil emas.
          </Notice>
        )}
        <ul className={styles.sources} aria-label="Manba fayllari">
          {evidence.sources.map((s) => (
            <li key={s.sha256}>
              <p className={styles.file}>
                {s.file_name} · {formatNumber(s.rows)} qator · {formatNumber(s.bytes / 1024, 1)} KB
              </p>
              <p className={styles.muted}>
                SHA-256 <code className={styles.hash}>{s.sha256}</code>
              </p>
              <p className={styles.muted}>
                Olingan: {s.retrieved_at ? formatDateTime(s.retrieved_at) : 'qayd etilmagan'}
                {s.url && (
                  <>
                    {' · '}
                    <Link href={s.url}>Manba sahifasi</Link>
                  </>
                )}
              </p>
            </li>
          ))}
        </ul>
        <div className={styles.scroll}>
          <table className={styles.table}>
            <caption className={styles.caption}>Ishlatilgan kuzatuvlar ({formatNumber(evidence.rows.length)})</caption>
            <thead>
              <tr>
                <th scope="col">Sana</th>
                <th scope="col">Rol</th>
                <th scope="col" className={styles.num}>
                  Qiymat
                </th>
                <th scope="col" className={styles.num}>
                  Fayl qatori
                </th>
                <th scope="col">Xom qatorga mosligi</th>
                <th scope="col">Xom qator</th>
              </tr>
            </thead>
            <tbody>
              {evidence.rows.map((r) => (
                <tr key={r.observation_id}>
                  <th scope="row">{formatDate(r.date)}</th>
                  <td>{ROLE[r.role]}</td>
                  <td className={styles.num}>
                    {r.value === null ? '–' : formatNumber(Number(r.value))}
                    {r.unit ? ` ${r.unit}` : ''}
                  </td>
                  <td className={styles.num}>{r.line === null ? '–' : formatNumber(r.line)}</td>
                  <td>
                    {r.check === 'match' && (
                      <Badge size="sm" tone="success">
                        mos
                      </Badge>
                    )}
                    {r.check === 'mismatch' && (
                      <Badge size="sm" tone="warning">
                        mos emas: xom {r.raw_date && r.raw_date !== r.date ? `${formatDate(r.raw_date)} · ` : ''}
                        {r.raw_value !== null ? formatNumber(Number(r.raw_value)) : '–'}
                      </Badge>
                    )}
                    {r.check === 'unchecked' && <span className={styles.muted}>tekshirilmagan</span>}
                  </td>
                  <td>
                    <code className={styles.raw}>
                      {r.raw
                        ? Object.entries(r.raw)
                            .filter(([k]) => !URL_KEYS.has(k))
                            .map(([k, v]) => `${k}=${v}`)
                            .join(' · ')
                        : '–'}
                    </code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {evidence.limitations.length > 0 && (
          <ul className={styles.limitations} aria-label="Cheklovlar">
            {evidence.limitations.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        )}
      </>
    )
  }
  return (
    <section className={styles.panel} aria-labelledby={id ? `${id}-h` : undefined} id={id}>
      <h3 id={id ? `${id}-h` : undefined} className={styles.title}>
        Manba dalillari
      </h3>
      {body}
    </section>
  )
}

/**
 * The source rows behind one piece of evidence: each observation traced through GET /sources/lineage to its stored
 * file (name, sha256, line, raw row) and the ingestion run that stored it. A stored value that differs from its raw
 * row is flagged, never hidden. Rows load on demand, a page at a time, so a large evidence set costs one request per
 * shown row only.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Notice, Skeleton } from '../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { evidenceRow, evidenceSources } from '../shared/evidence'
import { useLineages, type LineageOut } from '../shared/sourcesApi'
import styles from './ObservationLineage.module.css'

const PAGE = 20
const URL_KEYS = new Set(['manba', 'source_url', 'url'])

export interface ObservationLineageProps {
  datasetId: string
  observationIds: readonly string[]
  /** The observation selected elsewhere (a chart point): highlighted. */
  selectedId?: string | null
  caption?: string
}

export function ObservationLineage({ datasetId, observationIds, selectedId, caption = 'Manba kuzatuvlari' }: ObservationLineageProps) {
  const [shown, setShown] = useState(PAGE)
  const ids = observationIds.slice(0, shown)
  const queries = useLineages(datasetId, ids)
  const pending = queries.some((q) => q.isPending)
  const failed = queries.filter((q) => q.isError)
  const lineages = queries.map((q) => q.data).filter((l): l is LineageOut => Boolean(l))
  if (observationIds.length === 0) return <p className={styles.muted}>Bu dalil manba kuzatuviga bog‘lanmagan (hisob-kitob yoki model natijasi).</p>
  const rows = lineages.map((l) => ({ lineage: l, row: evidenceRow(l, 'step') })).sort((a, b) => a.row.date.localeCompare(b.row.date))
  const sources = evidenceSources(lineages, null)
  const mismatches = rows.filter((r) => r.row.check === 'mismatch').length
  const classes = [...new Set(lineages.map((l) => l.data_class))]
  return (
    <div className={styles.root}>
      {failed.length > 0 && (
        <Notice
          tone="critical"
          title={`${formatNumber(failed.length)} ta kuzatuvning manbasi yuklanmadi`}
          action={
            <Button size="sm" variant="secondary" onPress={() => failed.forEach((q) => void q.refetch())}>
              Qayta urinish
            </Button>
          }
        >
          {problemMessage(failed[0]?.error)}
        </Notice>
      )}
      {mismatches > 0 && (
        <Notice tone="warning" title="Manba qatori mos kelmaydi">
          {formatNumber(mismatches)} ta kuzatuvning saqlangan sanasi yoki qiymati fayl qatoridagidan farq qiladi; bu qatorlar
          tasdiqlangan dalil emas.
        </Notice>
      )}
      {classes.length > 0 && (
        <p className={styles.classes}>
          {classes.map((c) => (
            <DataClassBadge key={c} value={c} size="sm" />
          ))}
        </p>
      )}
      {sources.length > 0 && (
        <ul className={styles.sources} aria-label="Manba fayllari">
          {sources.map((s) => (
            <li key={s.sha256}>
              <span className={styles.file}>
                {s.file_name} · {formatNumber(s.rows)} qator
              </span>
              <code className={styles.hash}>{s.sha256}</code>
              <span className={styles.muted}>Olingan: {s.retrieved_at ? formatDateTime(s.retrieved_at) : 'qayd etilmagan'}</span>
            </li>
          ))}
        </ul>
      )}
      <div className={styles.scroll} role="region" aria-label={caption} tabIndex={0}>
        <table className={styles.table}>
          <caption className={styles.caption}>
            {caption} ({formatNumber(observationIds.length)})
          </caption>
          <thead>
            <tr>
              <th scope="col">Sana</th>
              <th scope="col">Sotuvchi</th>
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
            {rows.map(({ lineage, row }) => (
              <tr key={row.observation_id} data-selected={row.observation_id === selectedId || undefined} aria-current={row.observation_id === selectedId || undefined}>
                <th scope="row">{formatDate(row.date)}</th>
                <td>{lineage.entity_label}</td>
                <td className={styles.num}>
                  {row.value === null ? '–' : formatNumber(Number(row.value), 2)}
                  {row.unit ? ` ${row.unit}` : ''}
                </td>
                <td className={styles.num}>{row.line === null ? '–' : formatNumber(row.line)}</td>
                <td>
                  {row.check === 'match' && (
                    <Badge size="sm" tone="success">
                      mos
                    </Badge>
                  )}
                  {row.check === 'mismatch' && (
                    <Badge size="sm" tone="warning">
                      mos emas: xom {row.raw_date && row.raw_date !== row.date ? `${formatDate(row.raw_date)} · ` : ''}
                      {row.raw_value ?? '–'}
                    </Badge>
                  )}
                  {row.check === 'unchecked' && <span className={styles.muted}>tekshirilmagan</span>}
                </td>
                <td>
                  <code className={styles.raw}>
                    {row.raw
                      ? Object.entries(row.raw)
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
        {pending && <Skeleton shape="block" height="3rem" />}
      </div>
      {observationIds.length > shown && (
        <Button size="sm" variant="secondary" onPress={() => setShown((n) => n + PAGE)}>
          Yana {formatNumber(Math.min(PAGE, observationIds.length - shown))} ta qator (jami {formatNumber(observationIds.length)})
        </Button>
      )}
    </div>
  )
}

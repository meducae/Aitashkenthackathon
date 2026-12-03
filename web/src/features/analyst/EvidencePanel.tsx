/**
 * Evidence and sources of one answer: every stored result its blocks cite, with the data class, dataset, source
 * references, method and quality notes, and the run's export. A reviewer can recompute every number from here.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import type { StoredResult } from '../../api/generated/contracts'
import { Button, CopyButton, DemoBadge, Notice, Skeleton } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { DataClassBadge, NonObservedNotice } from '../shared/DataClassBadge'
import { NON_OBSERVED, isDataClass } from '../shared/dataClass'
import { type ExportFormat, exportRun, useStoredResults } from './api'
import { SourceList } from './blocks'
import styles from './Analyst.module.css'

function titleOf(result: StoredResult): string {
  return result.title || result.dataset_label
}

function ResultCard({ result }: { result: StoredResult }) {
  const method = result.method as { method_id?: string; version?: string }
  const limitations = ((result.quality as { limitations?: unknown }).limitations ?? []) as string[]
  return (
    <li className={styles.evidenceItem}>
      <div className={styles.evidenceHead}>
        <strong>{titleOf(result)}</strong>
        <DataClassBadge value={result.provenance} size="sm" />
        {result.demo ? <DemoBadge size="sm" /> : null}
      </div>
      <p className={styles.muted}>
        {result.dataset_label} · {formatNumber(result.row_count)} qator
        {result.truncated ? ` (javobda ${formatNumber(result.rows.length)} tasi saqlangan)` : ''}
        {method.method_id ? ` · usul ${method.method_id}${method.version ? ` v${method.version}` : ''}` : ''}
      </p>
      {result.eligibility && !result.eligibility.eligible ? (
        <ul className={styles.notes} aria-label="Yaroqlilik cheklovlari">
          {(result.eligibility.reasons ?? []).slice(0, 3).map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
      <SourceList sources={result.source_refs} />
      {limitations.length ? (
        <ul className={styles.notes}>
          {limitations.slice(0, 4).map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
      <p className={styles.resultId}>
        <code>{result.result_id}</code>
        <CopyButton value={result.result_id} label="Natija identifikatorini nusxalash" size="sm" />
      </p>
    </li>
  )
}

export function EvidencePanel({ resultIds, runId }: { resultIds: readonly string[]; runId: string | null }) {
  const queries = useStoredResults(resultIds)
  const [exportError, setExportError] = useState<string | null>(null)
  const [busy, setBusy] = useState<ExportFormat | null>(null)
  const loaded = queries.map((q) => q.data).filter((r): r is StoredResult => Boolean(r))
  const nonObserved = [...new Set(loaded.map((r) => r.provenance))].filter((p) => isDataClass(p) && NON_OBSERVED.has(p))

  const download = async (format: ExportFormat) => {
    if (!runId) return
    setBusy(format)
    setExportError(null)
    try {
      await exportRun(runId, format)
    } catch (error) {
      setExportError(problemMessage(error))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className={styles.evidence}>
      {resultIds.length === 0 ? (
        <p className={styles.muted}>Javob bloklari natijalarga havola qilganda ularning manbalari shu yerda ko‘rinadi.</p>
      ) : null}
      {nonObserved.map((p) => (
        <NonObservedNotice key={p} value={p} />
      ))}
      <ul className={styles.evidenceList}>
        {queries.map((q, i) =>
          q.data ? (
            <ResultCard key={resultIds[i]} result={q.data} />
          ) : q.isError ? (
            <li key={resultIds[i]} className={styles.evidenceItem}>
              <Notice tone="critical" live="off">
                Natija {resultIds[i].slice(0, 8)} yuklanmadi: {problemMessage(q.error)}
              </Notice>
            </li>
          ) : (
            <li key={resultIds[i]} className={styles.evidenceItem}>
              <Skeleton lines={3} />
            </li>
          ),
        )}
      </ul>
      {runId ? (
        <div className={styles.exportRow} role="group" aria-label="Eksport">
          {(['json', 'csv', 'html'] as const).map((format) => (
            <Button key={format} size="sm" variant="secondary" iconStart="download" isLoading={busy === format} onPress={() => void download(format)}>
              {format.toUpperCase()}
            </Button>
          ))}
        </div>
      ) : null}
      {exportError ? (
        <Notice tone="critical" live="auto">
          {exportError}
        </Notice>
      ) : null}
    </div>
  )
}

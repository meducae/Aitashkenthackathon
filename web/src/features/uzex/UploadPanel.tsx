/**
 * The judge's path: upload a price observation CSV v1 and see the surveillance card recomputed from its rows only, by
 * the same engine (POST /surveillance/verify-upload). Lineage is the file's data line numbers (`line:<n>`), so every
 * episode and signal points back to the rows that produced it.
 */
import { type FormEvent, Fragment, useId, useRef, useState } from 'react'
import { problemMessage } from '../../api/client'
import { Button, Notice, Select } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { SlidingValue } from '../../design-system/motionPrimitives'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { DATA_CLASS_LABELS_UZ, type DataClass } from '../shared/dataClass'
import { useDatasets, useUploadSample, useVerifyUpload } from './api'
import { formatPrice } from './matrixModel'
import { formatLines } from './present'
import { SignalCard } from './SignalCard'
import type { Episode, UploadVerification } from './types'
import styles from './UzexPage.module.css'

/** Header of the CSV v1 observation file, shown so a reviewer can prepare one. */
const CSV_V1_COLUMNS = ['date', 'entity', 'owner', 'product', 'spec', 'unit', 'price_type', 'price', 'quantity', 'region', 'source_row']

/** Classes an uploaded observation file can declare (estimates and simulation outputs are produced, not uploaded). */
const UPLOAD_CLASSES: readonly DataClass[] = [
  'observed_public',
  'observed_authorized',
  'aggregated_observations',
  'synthetic_evaluation',
]

export function UploadPanel() {
  const inputId = useId()
  const fileRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  // No default: the class is what the file's owner declares, so the reviewer states it (a preset would label any file
  // as official public observations). The server does not verify it.
  const [dataClass, setDataClass] = useState<DataClass | null>(null)
  const verify = useVerifyUpload()
  const sample = useUploadSample()

  const takeSample = () =>
    sample.mutate(undefined, {
      onSuccess: ({ file: sampleFile, dataClass: declared }) => {
        if (fileRef.current) fileRef.current.value = ''
        setFile(sampleFile)
        // The class the sample is published with; the reviewer can still change it.
        setDataClass(UPLOAD_CLASSES.find((c) => c === declared) ?? null)
        verify.reset()
      },
    })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (file && dataClass) verify.mutate({ file, dataClass })
  }

  return (
    <div className={styles.uploadLayout}>
      <form className={styles.uploadForm} onSubmit={submit} aria-describedby={`${inputId}-help`}>
        <h2 className={styles.sectionTitle}>CSV tekshiruvi</h2>
        <p id={`${inputId}-help`} className={styles.muted}>
          Narx kuzatuvlari CSV v1 fayli (<code>
            {CSV_V1_COLUMNS.map((column, i) => (
              <Fragment key={column}>
                {i > 0 && (
                  <>
                    ,<wbr />
                  </>
                )}
                {column}
              </Fragment>
            ))}
          </code>
          ).
          Server faqat shu fayl qatorlari bo‘yicha epizod va signallarni qayta hisoblaydi; natija bazaga yozilmaydi.
        </p>
        <div className={styles.fileField}>
          <label htmlFor={inputId} className={styles.fileLabel}>
            Fayl
          </label>
          {/* The native input stays focusable but hidden: its button text is the browser's (English) and it cannot show a
              file taken from the server sample. The picker below shows the chosen file, whichever way it came. */}
          <input
            ref={fileRef}
            id={inputId}
            type="file"
            accept=".csv,text/csv"
            className={styles.fileInputHidden}
            aria-describedby={`${inputId}-file`}
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              verify.reset()
            }}
          />
          <label htmlFor={inputId} className={styles.filePicker} aria-hidden="true">
            <Icon name="document" size={16} />
            <span id={`${inputId}-file`} className={styles.fileName}>
              {file ? `${file.name} · ${formatNumber(file.size / 1024, 1)} KB` : 'Fayl tanlanmagan'}
            </span>
            <span className={styles.filePickerAction}>Faylni tanlash</span>
          </label>
        </div>
        <div className={styles.sampleRow}>
          <Button size="sm" variant="secondary" iconStart="document" onPress={takeSample} isLoading={sample.isPending}>
            Maʼlumotnoma faylini olish
          </Button>
          <span className={styles.muted}>Serverda saqlangan uzex.uz shakar narxlari fayli (CSV v1), e’lon qilingan sinfi bilan.</span>
        </div>
        {sample.isError && (
          <p className={styles.muted} role="alert">
            Maʼlumotnoma fayli olinmadi. {problemMessage(sample.error)}
          </p>
        )}
        <Select
          label="Fayl e’lon qilgan maʼlumot sinfi"
          placeholder="Sinfni tanlang"
          isRequired
          options={UPLOAD_CLASSES.map((c) => ({ id: c, label: DATA_CLASS_LABELS_UZ[c] }))}
          selectedKey={dataClass}
          onSelectionChange={(key) => {
            if (key === null) return
            setDataClass(String(key) as DataClass)
            verify.reset()
          }}
          description="Sinfni fayl egasi e’lon qiladi, server uni tekshirmaydi. Sinflar bir tahlilda aralashtirilmaydi."
        />
        <Button type="submit" variant="primary" iconStart="export" isLoading={verify.isPending} isDisabled={!file || !dataClass}>
          Tekshirish
        </Button>
      </form>

      <div className={styles.uploadResult} aria-live="polite">
        {verify.isError && (
          <Notice tone="critical" title="Fayl tekshirilmadi">
            {problemMessage(verify.error)}
          </Notice>
        )}
        {verify.data && <VerificationCard result={verify.data} fileName={file?.name} />}
        {!verify.data && !verify.isError && (
          <p className={styles.muted}>Natija shu yerda chiqadi: qabul qilingan va rad etilgan qatorlar, epizodlar va signallar.</p>
        )}
      </div>
    </div>
  )
}

/** Long results open short: the first rows, then the rest on request (every row stays one click away). */
const FIRST_EPISODES = 10
const FIRST_SIGNALS = 5

function ShowAll({ shown, total, noun, onPress }: { shown: number; total: number; noun: string; onPress: () => void }) {
  if (shown >= total) return null
  return (
    <Button size="sm" variant="secondary" onPress={onPress}>
      Barcha {formatNumber(total)} {noun}ni ko‘rsatish ({formatNumber(total - shown)} ta yana)
    </Button>
  )
}

function EpisodeRows({ episodes: all }: { episodes: readonly Episode[] }) {
  const [expanded, setExpanded] = useState(false)
  // Price types by their label where a stored dataset defines the code (the file itself carries codes only).
  const datasetsQ = useDatasets()
  const priceTypeLabel = (code: string) =>
    datasetsQ.data?.flatMap((d) => d.price_types).find((p) => p.price_type === code)?.label_uz ?? code
  const episodes = expanded ? all : all.slice(0, FIRST_EPISODES)
  return (
    <div className={styles.resultBlock}>
    <div className={styles.tableScroll}>
      <table className={styles.plainTable}>
        <caption>Epizodlar ({all.length})</caption>
        <thead>
          <tr>
            <th scope="col">Korxona · tovar</th>
            <th scope="col">Davr</th>
            <th scope="col" className={styles.num}>Oldingi narx</th>
            <th scope="col" className={styles.num}>Oxirgi narx</th>
            <th scope="col" className={styles.num}>R</th>
            <th scope="col" className={styles.num}>O‘sishlar</th>
            <th scope="col">Qatorlar</th>
          </tr>
        </thead>
        <tbody>
          {episodes.map((ep) => (
            <tr key={ep.episode_key}>
              <th scope="row">
                {ep.entity_label}
                <br />
                <span className={styles.muted}>
                  {ep.product_key} · {priceTypeLabel(ep.price_type)}
                </span>
              </th>
              <td>
                {formatDate(ep.start_date)} – {formatDate(ep.end_date)}
                <br />
                <span className={styles.muted}>
                  oldingi kun {formatDate(ep.before_date)}
                  {ep.missing_trading_days > 0 ? ` · ${ep.missing_trading_days} kuzatuvsiz savdo kuni` : ''}
                </span>
              </td>
              <td className={styles.num}>{formatPrice(ep.before_price)}</td>
              <td className={styles.num}>{formatPrice(ep.end_price)}</td>
              <td className={styles.num}>{formatPercent(ep.cumulative_pct, 2)}</td>
              <td className={styles.num}>{ep.increases}</td>
              <td>
                <code>{formatLines(ep.observation_ids)}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
      <ShowAll shown={episodes.length} total={all.length} noun="epizod" onPress={() => setExpanded(true)} />
    </div>
  )
}

function SignalList({ signals: all }: { signals: UploadVerification['signals'] }) {
  const [expanded, setExpanded] = useState(false)
  const signals = expanded ? all : all.slice(0, FIRST_SIGNALS)
  return (
    <div className={styles.signalList}>
      {signals.map((s) => (
        <SignalCard key={s.signal_key} signal={s} lineage={formatLines(s.evidence_observation_ids)} />
      ))}
      <ShowAll shown={signals.length} total={all.length} noun="signal" onPress={() => setExpanded(true)} />
    </div>
  )
}

function VerificationCard({ result, fileName }: { result: UploadVerification; fileName?: string }) {
  return (
    <article className={styles.card} aria-label="Tekshiruv natijasi">
      <header className={styles.cardHead}>
        <h3 className={styles.sectionTitle}>{fileName ?? 'Yuklangan fayl'}</h3>
        <span className={styles.declared}>
          <DataClassBadge value={result.data_class} />
          <span className={styles.muted}>fayl e’lon qilgan sinf</span>
        </span>
      </header>
      <dl className={styles.factsRow}>
        <div>
          <dt>O‘qilgan qatorlar</dt>
          <dd>
            <SlidingValue text={formatNumber(result.rows_read)} value={result.rows_read} />
          </dd>
        </div>
        <div>
          <dt>Qabul qilingan</dt>
          <dd>
            <SlidingValue text={formatNumber(result.rows_accepted)} value={result.rows_accepted} />
          </dd>
        </div>
        <div>
          <dt>Rad etilgan</dt>
          <dd>
            <SlidingValue text={formatNumber(result.rejected.length)} value={result.rejected.length} />
          </dd>
        </div>
        <div>
          <dt>Narx qatorlari</dt>
          <dd>
            <SlidingValue text={formatNumber(result.series)} value={result.series} />
          </dd>
        </div>
        <div className={styles.factWide}>
          <dt>SHA-256</dt>
          <dd>
            <code className={styles.hash}>{result.file_sha256}</code>
          </dd>
        </div>
      </dl>

      {result.rejected.length > 0 && (
        <div className={styles.tableScroll}>
          <table className={styles.plainTable}>
            <caption>
              <Icon name="warning" size={16} /> Rad etilgan qatorlar ({result.rejected.length})
            </caption>
            <thead>
              <tr>
                <th scope="col" className={styles.num}>Qator</th>
                <th scope="col">Ustun</th>
                <th scope="col">Sabab</th>
              </tr>
            </thead>
            <tbody>
              {result.rejected.map((r) => (
                <tr key={`${r.line}:${r.column ?? ''}:${r.reason}`}>
                  <td className={styles.num}>{r.line}</td>
                  <td>{r.column ? <code>{r.column}</code> : '–'}</td>
                  <td>{r.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {result.episodes.length > 0 ? (
        <EpisodeRows episodes={result.episodes} />
      ) : (
        <p className={styles.muted}>Fayl qatorlarida o‘sish epizodi topilmadi.</p>
      )}

      <section aria-label="Signallar">
        <h4 className={styles.inspectorSub}>Signallar ({result.signals.length})</h4>
        {result.signals.length === 0 ? (
          <p className={styles.muted}>Qoidalar bo‘yicha signal chiqmadi.</p>
        ) : (
          <SignalList signals={result.signals} />
        )}
      </section>

      {result.rules.length > 0 && (
        <p className={styles.muted}>
          Qo‘llangan qoidalar:{' '}
          {result.rules.map((r) => (
            <code key={`${r.rule_id}@${r.version}`} className={styles.param}>
              {r.rule_id}@{r.version}
            </code>
          ))}
        </p>
      )}
    </article>
  )
}

/**
 * Upload of one retailer's authorized export (retail_export v1). The uploader names the retailer and the day the file
 * covers and says whether it is the complete listing: only a complete listing lets an absent product count as "not
 * listed"; otherwise absence is unknown. A file the server cannot use is stored as a failed attempt (its products'
 * expected listings become "collection failed", never "unavailable"). The result shows the accepted and rejected rows
 * with the reasons by line. Columns outside the contract are never stored.
 */
import { parseDate } from '@internationalized/date'
import { type FormEvent, useId, useState } from 'react'
import { problemMessage } from '../../../api/client'
import { Badge, Button, DateField, Notice, Switch, TextField } from '../../../design-system/components'
import { Icon } from '../../../design-system/icons/Icon'
import { formatNumber } from '../../../lib/format'
import { useContract, useUpload } from './api'
import { RUN_STATUS } from './model'
import styles from './RetailPage.module.css'

const CODE = /^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,63}$/

export function UploadPanel({ today }: { today?: string }) {
  const inputId = useId()
  const [file, setFile] = useState<File | null>(null)
  const [retailer, setRetailer] = useState('')
  // The local calendar day by default (the export's day), editable.
  const [day, setDay] = useState(() => today ?? new Date().toLocaleDateString('sv-SE'))
  const [complete, setComplete] = useState(false)
  const contractQ = useContract(true)
  const upload = useUpload()
  const retailerOk = CODE.test(retailer)
  const run = upload.data

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (file && retailerOk && day) upload.mutate({ file, retailerId: retailer, runDate: day, listingComplete: complete })
  }

  return (
    <div className={styles.stack}>
      <form className={styles.uploadForm} onSubmit={submit} aria-describedby={`${inputId}-help`}>
        <p id={`${inputId}-help`} className={styles.muted}>
          {contractQ.data
            ? `${contractQ.data.format_version}: ${contractQ.data.encoding}. Majburiy ustunlar: ${contractQ.data.columns
                .filter((c) => c.required)
                .map((c) => c.name)
                .join(', ')}.`
            : 'retail_export v1 CSV fayli.'}
        </p>
        <div className={styles.fileField}>
          <label htmlFor={inputId} className={styles.fileLabel}>
            Fayl
          </label>
          <input
            id={inputId}
            type="file"
            accept=".csv,text/csv"
            className={styles.fileInputHidden}
            aria-describedby={`${inputId}-file`}
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              upload.reset()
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
        <TextField
          label="Chakana tarmoq kodi"
          description="Fayldagi retailer_id bilan bir xil; boshqa tarmoq qatorlari rad etiladi."
          value={retailer}
          onChange={setRetailer}
          isRequired
          errorMessage={retailer && !retailerOk ? 'Harf, raqam va _ . : @ - belgilari, 64 tagacha.' : undefined}
          isInvalid={retailer !== '' && !retailerOk}
        />
        <DateField
          label="Eksport kuni"
          value={day ? parseDate(day) : null}
          onChange={(v) => setDay(v ? v.toString() : '')}
          isRequired
        />
        <Switch isSelected={complete} onChange={setComplete}>
          To‘liq ro‘yxat (faylda yo‘q mahsulot — ro‘yxatda yo‘q)
        </Switch>
        <Button
          type="submit"
          variant="primary"
          iconStart="export"
          isLoading={upload.isPending}
          isDisabled={!file || !retailerOk || !day}
        >
          Yuklash
        </Button>
      </form>
      {upload.error && (
        <Notice tone="critical" title="Fayl qabul qilinmadi">
          {problemMessage(upload.error)}
        </Notice>
      )}
      {run && (
        <section className={styles.runResult} aria-label="Yuklash natijasi">
          <div className={styles.reviewHead}>
            <Badge tone={RUN_STATUS[run.status]?.tone ?? 'neutral'} size="sm">
              {RUN_STATUS[run.status]?.label ?? run.status}
            </Badge>
            <span>{`${formatNumber(run.collected_items)} qator qabul qilindi, ${formatNumber(run.rejected_rows)} rad etildi`}</span>
            {run.listing_complete && (
              <Badge tone="info" size="sm">
                To‘liq ro‘yxat
              </Badge>
            )}
            {run.schema_changed && (
              <Badge tone="warning" size="sm">
                Eksport tuzilishi o‘zgargan
              </Badge>
            )}
          </div>
          {run.failure_reason && <p className={styles.reviewWhy}>{run.failure_reason}</p>}
          {run.errors.length > 0 && (
            <ul className={styles.errors} aria-label="Qator xatolari">
              {run.errors.map((e) => (
                <li key={`${e.line}-${e.code}`}>{`${e.line}-qator: ${e.message_uz}`}</li>
              ))}
            </ul>
          )}
          <p className={styles.muted}>Narx qatorlari keyingi snapshot qurilgach yangilanadi.</p>
        </section>
      )}
    </div>
  )
}

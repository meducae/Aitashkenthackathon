/**
 * The two receipt paths and what each holds: the authorized export (awaiting access: the import works, no agreement
 * with Soliq exists, so it shows only what was really imported) and the public receipt check (an analyst-submitted
 * sample, not a census). Counts come from GET /fiscal/sources.
 */
import { Badge, DescriptionList, Notice, Section } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { useFiscalSources, type FiscalSourceOut } from './api'
import { stateLook } from './model'
import { queryState } from './QueryState'
import styles from './FiscalPage.module.css'

function PathCard({ source }: { source: FiscalSourceOut }) {
  const awaiting = source.path === 'authorized_export'
  const states = Object.entries(source.by_state).filter(([, n]) => n > 0)
  return (
    <Section
      level={3}
      title={source.label_uz}
      description={
        awaiting ? (
          <Badge tone="warning" icon="hourglass" size="sm">
            Ruxsat etilgan eksport: kirish kutilmoqda
          </Badge>
        ) : (
          <Badge tone="info" icon="edit" size="sm">
            Tahlilchi qo‘lda kiritadi, QR havola dalil
          </Badge>
        )
      }
    >
      <div className={styles.stack}>
        {awaiting && <p className={styles.muted}>{source.integration_note}</p>}
        <p className={styles.muted}>{source.limitation_uz}</p>
        <DescriptionList
          items={[
            { id: 'receipts', term: 'Cheklar', description: formatNumber(source.receipts) },
            { id: 'lines', term: 'Chek satrlari', description: formatNumber(source.lines) },
            { id: 'merchants', term: 'Sotuvchilar (kodlar)', description: formatNumber(source.merchants) },
            { id: 'eligible', term: 'Tahlilga kiradigan cheklar', description: formatNumber(source.eligible_receipts) },
            {
              id: 'span',
              term: 'Cheklar davri',
              description: source.first_purchase_at
                ? `${formatDateTime(source.first_purchase_at)} — ${formatDateTime(source.last_purchase_at)}`
                : '—',
            },
            { id: 'class', term: 'Ma’lumot sinfi', description: <code>{source.provenance}</code> },
          ]}
        />
        {states.length > 0 && (
          <div className={styles.badges} aria-label="Ishonchlilik holatlari">
            {states.map(([state, n]) => {
              const look = stateLook(state)
              return (
                <Badge key={state} tone={look.tone} icon={look.icon} size="sm">
                  {`${look.label}: ${formatNumber(n)}`}
                </Badge>
              )
            })}
          </div>
        )}
      </div>
    </Section>
  )
}

export function StatusPanel() {
  const sourcesQ = useFiscalSources()
  const state = queryState(sourcesQ, 'Manbalar', 'fiscal.read yoki sources.read')
  if (state) return state
  const sources = sourcesQ.data ?? []
  const check = sources.find((s) => s.path === 'receipt_check')
  const exportPath = sources.find((s) => s.path === 'authorized_export')
  return (
    <div className={styles.stack}>
      <Notice tone="info" title="Chek sahifalari server tomonidan ochilmaydi">
        Rasmiy chek sahifasi (ofd.soliq.uz) ma’lumotni imzolangan, hujjatlashtirilmagan so‘rov orqali oladi; bunday
        kirishni chetlab o‘tish mumkin emas. Shuning uchun tahlilchi o‘zidagi chekning QR havolasini yuboradi,
        sahifani o‘z brauzerida ochadi va satrlarni qo‘lda kiritadi. Havola dalil sifatida saqlanadi.
      </Notice>
      <div className={styles.cards}>
        {check && <PathCard source={check} />}
        {exportPath && <PathCard source={exportPath} />}
      </div>
    </div>
  )
}

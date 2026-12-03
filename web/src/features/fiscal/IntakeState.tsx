/**
 * The honest partial state of a path that holds no receipts yet. The receipt check shows how a receipt enters (three
 * steps and the entry action); the authorized export states that access is awaited. No chart is drawn without data.
 */
import { Button } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import type { FiscalSourceOut } from './api'
import styles from './FiscalPage.module.css'

const STEPS = [
  {
    title: 'QR havola',
    text: 'Chekdagi QR koddan olingan ofd.soliq.uz havolasi. Server uni faqat o‘qiydi, sahifani ochmaydi.',
  },
  {
    title: 'Rasmiy sahifa',
    text: 'Sahifani o‘z brauzeringizda oching va satrlarni undan ko‘chiring. Kassir ismi kiritilmaydi.',
  },
  {
    title: 'Tasdiqlash',
    text: 'Har bir satr solishtirib belgilanadi va kiritish tasdiqlanadi. Chek yaxlitlik qoidalaridan o‘tadi.',
  },
] as const

export function IntakeState({
  source,
  canSubmit,
  onEnter,
}: {
  source: FiscalSourceOut
  canSubmit: boolean
  onEnter: () => void
}) {
  if (source.path === 'authorized_export') {
    return (
      <section className={styles.intake} aria-labelledby="intake-title">
        <div className={styles.intakeMain}>
          <h2 id="intake-title" className={styles.intakeTitle}>
            Ruxsat etilgan eksport: kirish kutilmoqda
          </h2>
          {source.integration_note && <p className={styles.lead}>{source.integration_note}</p>}
          <p className={styles.muted}>{source.limitation_uz}</p>
        </div>
      </section>
    )
  }
  return (
    <section className={styles.intake} aria-labelledby="intake-title">
      <div className={styles.intakeMain}>
        <h2 id="intake-title" className={styles.intakeTitle}>
          Hali chek kiritilmagan
        </h2>
        <p className={styles.lead}>
          Narx dalillari faqat tahlilchilar haqiqatda kiritgan cheklardan olinadi. Chek o‘ylab topilmaydi va namuna
          butun bozorni ifodalamaydi.
        </p>
        <ol className={styles.steps}>
          {STEPS.map((step, i) => (
            <li key={step.title} className={styles.step}>
              <span className={styles.stepNo} aria-hidden="true">
                {i + 1}
              </span>
              <span>
                <strong>{step.title}.</strong> {step.text}
              </span>
            </li>
          ))}
        </ol>
        {canSubmit ? (
          <div>
            <Button variant="primary" iconStart="plus" onPress={onEnter}>
              Birinchi chekni kiritish
            </Button>
          </div>
        ) : (
          <p className={styles.muted}>Chek kiritish uchun “fiscal.submit” huquqi kerak (tahlilchi yoki tergovchi).</p>
        )}
      </div>
      <aside className={styles.intakeAside} aria-label="Cheklar kiritilgach">
        <p className={styles.asideTitle}>
          <Icon name="receipt" size={16} /> Cheklar kiritilgach shu yerda
        </p>
        <ul className={styles.asideList}>
          <li>chek daftari va inspektor: satrlar, chegirmadan keyingi narx, QR dalil, signallar;</li>
          <li>ishonchlilik holatlari va ochiq yaxlitlik signallari;</li>
          <li>reyestr tovariga bog‘langan satrlardan kunlik narx qatorlari (snapshot orqali).</li>
        </ul>
      </aside>
    </section>
  )
}

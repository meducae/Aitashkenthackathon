/**
 * Namuna ma’lumot (decision 53): the banner above the synthetic sample that a path without receipts shows instead of
 * an empty state. It says what the sample is and that it is not real. It also says how real data replaces it: the
 * entry action on the receipt check, the awaited access on the export.
 */
import { Badge, Button } from '../../design-system/components'
import type { FiscalSourceOut } from './api'
import styles from './FiscalPage.module.css'

export function DemoNotice({
  path,
  note,
  canSubmit,
  onEnter,
}: {
  path: FiscalSourceOut
  note: string | undefined
  canSubmit: boolean
  onEnter: () => void
}) {
  const exportPath = path.path === 'authorized_export'
  return (
    <section className={styles.demo} aria-labelledby="demo-title">
      <div className={styles.demoMain}>
        <div className={styles.demoHead}>
          <Badge tone="warning" icon="magic" size="sm">
            Namuna ma’lumot
          </Badge>
          <h2 id="demo-title" className={styles.demoTitle}>
            Quyidagi cheklar sintetik, haqiqiy emas
          </h2>
        </div>
        <p className={styles.demoText}>
          Ish maydoni qanday ishlashini ko‘rsatadi: yaxlitlik signallari, holatlar va narx qatori haqiqiy dvigatel va
          tahlil xizmatlarida hisoblangan. Namuna kuzatilgan ma’lumot bilan aralashtirilmaydi va model provayderiga
          yuborilmaydi.
          {exportPath
            ? ' Ruxsat etilgan eksport cheklari kelgach, namuna o‘rnini ular egallaydi.'
            : ' Birinchi haqiqiy chek kiritilgach, bu yerda faqat haqiqiy cheklar ko‘rinadi.'}
        </p>
        {note && <p className={styles.muted}>{note}</p>}
      </div>
      <div className={styles.demoAction}>
        {exportPath ? (
          <Badge tone="warning" icon="hourglass" size="sm">
            Ruxsat etilgan eksport: kirish kutilmoqda
          </Badge>
        ) : canSubmit ? (
          <Button variant="primary" iconStart="plus" onPress={onEnter}>
            Haqiqiy chek kiritish
          </Button>
        ) : (
          <p className={styles.muted}>Haqiqiy chek kiritish uchun “fiscal.submit” huquqi kerak.</p>
        )}
      </div>
    </section>
  )
}

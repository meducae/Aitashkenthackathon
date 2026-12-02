/**
 * Fiskal cheklar (/cheklar): the receipt connector and receipt integrity. Two paths, never mixed: the authorized export
 * (awaiting access) and the public receipt check (analyst-submitted sample, not a census). The tab and an open receipt
 * are in the URL (?tab=…&chek=…).
 */
import { useSearchParams } from 'react-router'
import { PageHeader, Tabs } from '../../design-system/components'
import { IntegrityPanel } from './IntegrityPanel'
import { MxikPanel } from './MxikPanel'
import { ReceiptsPanel } from './ReceiptsPanel'
import { StatusPanel } from './StatusPanel'
import { SubmitPanel } from './SubmitPanel'
import styles from './FiscalPage.module.css'

const TABS = ['holat', 'kiritish', 'cheklar', 'yaxlitlik', 'mxik'] as const
type Tab = (typeof TABS)[number]

export default function FiscalPage() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab: Tab = (TABS as readonly string[]).includes(raw ?? '') ? (raw as Tab) : 'holat'
  const openId = params.get('chek')
  const go = (next: Tab, receipt: string | null = null) => {
    const p = new URLSearchParams()
    if (next !== 'holat') p.set('tab', next)
    if (receipt) p.set('chek', receipt)
    setParams(p)
  }

  return (
    <div className={styles.page}>
      <PageHeader
        title="Fiskal cheklar"
        description="Chek ulagichi va cheklar yaxlitligi: ruxsat etilgan eksport (kirish kutilmoqda) va tahlilchilar yuborgan ochiq chek tekshiruvi. Sotuvchilar faqat kalitli kodlar bilan ko‘rsatiladi."
      />
      <Tabs
        label="Fiskal cheklar bo‘limlari"
        selectedKey={tab}
        onSelectionChange={(key) => go(key as Tab)}
        items={[
          { id: 'holat', label: 'Manbalar va holat', content: <StatusPanel /> },
          { id: 'kiritish', label: 'Chek kiritish', content: <SubmitPanel onOpenReceipt={(id) => go('cheklar', id)} /> },
          {
            id: 'cheklar',
            label: 'Cheklar',
            content: <ReceiptsPanel openId={openId} onOpen={(id) => go('cheklar', id)} />,
          },
          { id: 'yaxlitlik', label: 'Yaxlitlik', content: <IntegrityPanel /> },
          { id: 'mxik', label: 'MXIK moslashtirish', content: <MxikPanel /> },
        ]}
      />
    </div>
  )
}

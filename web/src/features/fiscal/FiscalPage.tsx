/**
 * Fiskal cheklar (/cheklar): an evidence intake and integrity workspace. Two paths, never mixed: the public receipt
 * check (analyst-entered sample) and the authorized export (awaiting access). A path without receipts shows its
 * intake-first state; with receipts: the ledger with a receipt inspector beside it (a drawer on narrow screens), the
 * integrity band, the receipt-price band and the MXIK mapping. Entry opens as a drawer. URL: ?manba=eksport,
 * ?chek=<id>, ?kiritish=1.
 */
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useAuth } from '../../app/auth'
import { Button, Drawer, PageHeader, SegmentedControl, Skeleton } from '../../design-system/components'
import { useFiscalSources, useIntegrity, type SourceId } from './api'
import { IntakeState } from './IntakeState'
import { IntegrityBand, IntegrityFrame } from './IntegrityBand'
import { KpiStrip } from './KpiStrip'
import { Ledger } from './Ledger'
import { SOURCE_OPTIONS } from './model'
import { MxikPanel } from './MxikPanel'
import { PriceBand } from './PriceBand'
import { queryState } from './QueryState'
import { ReceiptInspector } from './ReceiptInspector'
import { SubmitPanel } from './SubmitPanel'
import { useWide } from './useWide'
import styles from './FiscalPage.module.css'

const EXPORT_PARAM = 'eksport'

export default function FiscalPage() {
  const { can } = useAuth()
  const wide = useWide()
  const [params, setParams] = useSearchParams()
  const source: SourceId = params.get('manba') === EXPORT_PARAM ? 'soliq_fiscal' : 'soliq_receipt_check'
  const openId = params.get('chek')
  const sourcesQ = useFiscalSources()
  const integrityQ = useIntegrity(source)
  const canSubmit = can('fiscal.submit')
  const entering = canSubmit && params.get('kiritish') === '1'

  const go = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null) next.delete(k)
      else next.set(k, v)
    }
    setParams(next)
  }
  const openEntry = () => go({ kiritish: '1' })
  // Focus moves to the inspector only when a user opened the receipt, not when the page loads with ?chek=.
  const [focusId, setFocusId] = useState<string | null>(null)
  const openReceipt = (id: string) => {
    setFocusId(id)
    go({ chek: id })
  }

  const blocked = queryState(sourcesQ, 'Manbalar', 'fiscal.read')
  const current = sourcesQ.data?.find((s) => s.source_id === source)

  let body
  if (blocked) body = blocked
  else if (!current) body = <Skeleton shape="block" height="10rem" />
  else if (current.receipts === 0) body = <IntakeState source={current} canSubmit={canSubmit} onEnter={openEntry} />
  else {
    body = (
      <>
        <div className={styles.workspace} data-wide={wide || undefined}>
          <section className={styles.ledgerRegion} aria-label="Chek daftari">
            <Ledger key={source} source={source} openId={openId} onOpen={openReceipt} />
          </section>
          {wide && (
            <aside className={styles.inspector} aria-label="Chek inspektori">
              {openId ? (
                <ReceiptInspector
                  key={openId}
                  id={openId}
                  provenance={current.provenance}
                  onClose={() => go({ chek: null })}
                  autoFocus={focusId === openId}
                />
              ) : (
                <p className={styles.inspectorHint}>
                  Daftardan chekni tanlang: satrlar, chegirmadan keyingi narx, QR dalil, signallar va holat tarixi shu
                  yerda ochiladi.
                </p>
              )}
            </aside>
          )}
        </div>
        {integrityQ.data ? (
          <IntegrityBand result={integrityQ.data} />
        ) : (
          <IntegrityFrame>{queryState(integrityQ, 'Yaxlitlik', 'fiscal.read')}</IntegrityFrame>
        )}
        <PriceBand datasetId={current.dataset_id} />
        <MxikPanel />
      </>
    )
  }

  return (
    <div className={styles.page}>
      <PageHeader
        title="Fiskal cheklar"
        description="Chek dalillari va ularning yaxlitligi. Sotuvchilar faqat kalitli kodlar bilan ko‘rsatiladi."
        actions={
          canSubmit ? (
            <Button variant="primary" iconStart="plus" onPress={openEntry}>
              Chek kiritish
            </Button>
          ) : undefined
        }
      />
      <div className={styles.top}>
        <SegmentedControl
          label="Manba"
          options={SOURCE_OPTIONS}
          value={source}
          onChange={(v) => go({ manba: v === 'soliq_fiscal' ? EXPORT_PARAM : null, chek: null })}
        />
        {current && <KpiStrip source={current} integrity={integrityQ.data} integrityFailed={integrityQ.isError} />}
      </div>
      {body}
      {!wide && openId && current && current.receipts > 0 && (
        <Drawer isOpen onOpenChange={(open) => !open && go({ chek: null })} title="Chek" size="lg">
          <ReceiptInspector id={openId} provenance={current.provenance} />
        </Drawer>
      )}
      {entering && (
        <Drawer isOpen onOpenChange={(open) => !open && go({ kiritish: null })} title="Chek kiritish" size="lg">
          <SubmitPanel onOpenReceipt={(id) => go({ kiritish: null, manba: null, chek: id })} />
        </Drawer>
      )}
    </div>
  )
}

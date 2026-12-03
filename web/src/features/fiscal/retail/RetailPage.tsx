/**
 * Chakana narxlar (/chakana): retail shelf prices, promotions and availability from authorized retailer exports
 * (directive 09 §6). No Uzbek retail source permits collection, so nothing here is collected from the web. While the
 * snapshot holds no authorized export, the page shows the labelled synthetic sample (Namuna ma’lumot, decision 53,
 * dataset demo_retail) under a banner; the first export replaces it after the next snapshot. The two are never mixed.
 * A chain's catalogue price stays the chain's: it is never shown as a branch price. URL: ?bolim=<tab>, ?yuklash=1.
 */
import { useSearchParams } from 'react-router'
import { useAuth } from '../../../app/auth'
import { Badge, Button, Drawer, PageHeader, Skeleton, Tabs } from '../../../design-system/components'
import { formatDate, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { queryState } from '../QueryState'
import { type AnalyticResult, DEMO_DATASET, RETAIL_DATASET, type RetailDataset, useRetailResult, useRuns } from './api'
import { factOf, RUN_STATUS } from './model'
import { IdentitySection } from './ReviewPanel'
import { AvailabilitySection, HistorySection, PromotionsSection, RetailersSection } from './Sections'
import { UploadPanel } from './UploadPanel'
import styles from './RetailPage.module.css'

const TABS = ['tarix', 'aksiyalar', 'mavjudlik', 'identifikatsiya', 'yigish'] as const
type Tab = (typeof TABS)[number]

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'caution' }) {
  return (
    <div className={styles.stat} data-tone={tone}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function num(result: AnalyticResult | undefined, name: string): string {
  const v = factOf(result, name)
  return typeof v === 'number' ? formatNumber(v) : '—'
}

function KpiStrip({ overview, demo }: { overview: AnalyticResult; demo: boolean }) {
  const ctx = overview.context
  const span = ctx?.coverage_start ? `${formatDate(ctx.coverage_start)} – ${formatDate(ctx.coverage_end)}` : '—'
  const failed = factOf(overview, 'collection_failed')
  return (
    <div className={styles.strip}>
      <div className={styles.stripClass}>
        <DataClassBadge value={ctx?.provenance} size="sm" />
        {demo ? (
          <Badge tone="warning" icon="magic" size="sm">
            Namuna ma’lumot
          </Badge>
        ) : (
          <Badge tone="info" icon="document" size="sm">
            Ruxsatli eksportlar
          </Badge>
        )}
      </div>
      <dl className={styles.stats} aria-label="Chakana ko‘rsatkichlar">
        <Stat label="Mahsulotlar" value={num(overview, 'products')} />
        <Stat label="Aniq (GTIN)" value={num(overview, 'exact')} />
        <Stat label="Birlik narxi" value={num(overview, 'comparable')} />
        <Stat label="Aniqlanmagan" value={num(overview, 'unresolved')} tone={factOf(overview, 'unresolved') ? 'caution' : undefined} />
        <Stat label="Narx kuzatuvlari" value={num(overview, 'price_rows')} />
        <Stat label="Yig‘ish muvaffaqiyatsiz" value={num(overview, 'collection_failed')} tone={failed ? 'caution' : undefined} />
        <Stat label="Davr" value={span} />
      </dl>
    </div>
  )
}

function DemoBanner({ canUpload, onUpload }: { canUpload: boolean; onUpload: () => void }) {
  return (
    <section className={styles.demo} aria-labelledby="retail-demo-title">
      <div className={styles.demoMain}>
        <div className={styles.demoHead}>
          <Badge tone="warning" icon="magic" size="sm">
            Namuna ma’lumot
          </Badge>
          <h2 id="retail-demo-title" className={styles.demoTitle}>
            Quyidagi tarmoqlar va narxlar sintetik, haqiqiy emas
          </h2>
        </div>
        <p className={styles.demoText}>
          NAMUNA- tarmoqlari, GS1 namoyish prefiksi (952) shtrix-kodlari va sintetik narxlar ish maydoni qanday ishlashini
          ko‘rsatadi: identifikatsiya, aksiyalar va mavjudlik haqiqiy dvigatellarda hisoblangan. Hech bir chakana manba
          ma’lumot yig‘ishga ruxsat bermagan; tarmoq yuborgan ruxsatli eksport yuklangach, keyingi snapshotda namuna
          o‘rnini u egallaydi.
        </p>
      </div>
      <div className={styles.demoAction}>
        {canUpload ? (
          <Button variant="primary" iconStart="export" onPress={onUpload}>
            Ruxsatli eksport yuklash
          </Button>
        ) : (
          <p className={styles.muted}>Eksport yuklash uchun “observations.submit” yoki “sources.manage” huquqi kerak.</p>
        )}
      </div>
    </section>
  )
}

function RunsList() {
  const q = useRuns(true)
  const runs = q.data?.items ?? []
  return (
    queryState(q, 'Yig‘ish urinishlari', 'market.read') ??
    (runs.length ? (
      <ul className={styles.runs} aria-label="Yig‘ish urinishlari">
        {runs.map((r) => (
          <li key={r.id} className={styles.run}>
            <Badge tone={RUN_STATUS[r.status]?.tone ?? 'neutral'} size="sm">
              {RUN_STATUS[r.status]?.label ?? r.status}
            </Badge>
            <span>{`${r.retailer_id ?? '—'} · ${r.run_date ? formatDate(r.run_date) : '—'} · ${r.file_name ?? ''}`}</span>
            <span className={styles.muted}>
              {r.failure_reason ?? `${formatNumber(r.collected_items)} qabul, ${formatNumber(r.rejected_rows)} rad`}
              {r.schema_changed ? ' · tuzilish o‘zgargan' : ''}
            </span>
          </li>
        ))}
      </ul>
    ) : (
      <p className={styles.muted}>Hali eksport yuklanmagan.</p>
    ))
  )
}

export default function RetailPage({ today }: { today?: string }) {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const realQ = useRetailResult('overview', { dataset_id: RETAIL_DATASET })
  const hasReal = realQ.data?.eligibility?.eligible === true
  const demoQ = useRetailResult('overview', { dataset_id: DEMO_DATASET }, realQ.isSuccess && !hasReal)
  const dataset: RetailDataset = hasReal ? RETAIL_DATASET : DEMO_DATASET
  const overview = hasReal ? realQ.data : demoQ.data
  const canUpload = can('observations.submit') || can('sources.manage')
  const tab: Tab = TABS.find((t) => t === params.get('bolim')) ?? 'tarix'
  const uploading = canUpload && params.get('yuklash') === '1'

  const go = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null) next.delete(k)
      else next.set(k, v)
    }
    setParams(next)
  }
  const openUpload = () => go({ yuklash: '1' })

  const blocked = queryState(realQ, 'Chakana narxlar', 'market.read') ?? (!hasReal && queryState(demoQ, 'Namuna', 'market.read'))
  const demoMissing = !hasReal && demoQ.data && demoQ.data.eligibility?.eligible === false

  let body
  if (blocked) body = blocked
  else if (!overview) body = <Skeleton shape="block" height="10rem" />
  else if (demoMissing) {
    body = <p className={styles.muted}>{overview.eligibility?.reasons?.join(' ')}</p>
  } else {
    const items = [
      { id: 'tarix', label: 'Narx tarixi', content: <HistorySection key={dataset} dataset={dataset} /> },
      { id: 'aksiyalar', label: 'Aksiyalar', content: <PromotionsSection dataset={dataset} /> },
      { id: 'mavjudlik', label: 'Mavjudlik', content: <AvailabilitySection dataset={dataset} /> },
      { id: 'identifikatsiya', label: 'Identifikatsiya', content: <IdentitySection dataset={dataset} /> },
      {
        id: 'yigish',
        label: 'Yig‘ish',
        content: (
          <div className={styles.stack}>
            <RetailersSection dataset={dataset} />
            <h3 className={styles.subTitle}>Yuklangan eksportlar (jonli)</h3>
            <RunsList />
          </div>
        ),
      },
    ]
    body = (
      <>
        <KpiStrip overview={overview} demo={!hasReal} />
        <Tabs label="Chakana bo‘limlari" items={items} selectedKey={tab} onSelectionChange={(k) => go({ bolim: k === 'tarix' ? null : k })} />
      </>
    )
  }

  return (
    <div className={styles.page} data-density="compact">
      <PageHeader
        title="Chakana narxlar"
        description="Ruxsatli eksportlardagi javon narxlari, aksiyalar va mavjudlik. Tarmoq narxi filiallarga tarqatilmaydi; yig‘ish muvaffaqiyatsizligi mahsulot yo‘qligi deb hisoblanmaydi."
        actions={
          canUpload ? (
            <Button variant="primary" iconStart="export" onPress={openUpload}>
              Eksport yuklash
            </Button>
          ) : undefined
        }
      />
      {!hasReal && realQ.isSuccess && <DemoBanner canUpload={canUpload} onUpload={openUpload} />}
      {body}
      {uploading && (
        <Drawer isOpen onOpenChange={(open) => !open && go({ yuklash: null })} title="Ruxsatli eksport yuklash" size="lg">
          <UploadPanel today={today} />
        </Drawer>
      )}
    </div>
  )
}

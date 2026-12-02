/**
 * Korxonalar va Market DNA (/korxonalar): the units of a dataset that have their own price rows (GET
 * /market-dna/units), each opening its decision history and DNA profile. District, city and region averages are left
 * out (a store's policy is never built from them) and counted. The organizer's sample registry is listed only in
 * synthetic evaluation mode (eval=1), with sellers as codes.
 */
import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import {
  Badge,
  EmptyState,
  ErrorState,
  Link,
  PageHeader,
  Section,
  Select,
  Skeleton,
  Switch,
} from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { AsOf } from '../shared/AsOf'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import { ResultLimitations } from '../shared/ResultLimitations'
import { isForbidden, isNoSnapshot, useObservationDatasets, useUnits } from './api'
import { datasetsForMode, factValue, tableRecords } from './model'
import styles from './DnaPage.module.css'

export default function EnterprisesPage() {
  const [params, setParams] = useSearchParams()
  const synthetic = params.get('eval') === '1'
  const datasetsQ = useObservationDatasets()
  const datasets = datasetsForMode(datasetsQ.data ?? [], synthetic)
  const dataset = datasets.find((d) => d.dataset_id === params.get('dataset')) ?? datasets[0]
  const product = dataset?.product_keys.find((k) => k.product_key === params.get('product')) ?? dataset?.product_keys[0]
  const unitsQ = useUnits(dataset?.dataset_id ?? null, product?.product_key ?? null)
  const units = tableRecords(unitsQ.data, 'units')

  useEffect(() => {
    document.title = 'Korxonalar va Market DNA'
  }, [])

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key)
      else next.set(key, value)
    }
    setParams(next, { replace: true })
  }

  const header = (
    <PageHeader
      title="Korxonalar va Market DNA"
      description="O‘z narx qatori bor birliklar va ularning narx qarorlari tarixi. Tuman yoki shahar o‘rtachasidan do‘konning narx siyosati tuzilmaydi; signallar mutaxassis uchun yo‘nalish, xulosa emas."
      actions={
        <Switch
          isSelected={synthetic}
          onChange={(on) => update({ eval: on ? '1' : null, dataset: null, product: null })}
        >
          Sintetik baholash rejimi
        </Switch>
      }
    />
  )

  if (datasetsQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Maʼlumotlar to‘plamlari yuklanmoqda">
        {header}
        <Skeleton shape="block" height="12rem" />
      </div>
    )
  }
  if (datasetsQ.isError) {
    return (
      <div className={styles.page}>
        {header}
        {isNoSnapshot(datasetsQ.error) ? (
          <EmptyState
            icon="layer"
            title="Tahliliy snapshot hali qurilmagan"
            description={`${problemMessage(datasetsQ.error)} Birliklar snapshot qurilgach shu yerda ko‘rinadi.`}
          />
        ) : (
          <ErrorState
            title="Maʼlumotlar to‘plamlari yuklanmadi"
            description={problemMessage(datasetsQ.error)}
            onRetry={() => datasetsQ.refetch()}
            isRetrying={datasetsQ.isFetching}
          />
        )}
      </div>
    )
  }
  if (!dataset || !product) {
    return (
      <div className={styles.page}>
        {header}
        <EmptyState
          icon="layer"
          title={synthetic ? 'Sintetik baholash to‘plami yo‘q' : 'Sotuvchi darajasidagi kuzatuv yo‘q'}
          description={
            synthetic
              ? 'Joriy snapshotda sotuvchi darajasidagi sintetik baholash to‘plami yo‘q.'
              : 'Joriy snapshotda sotuvchi yoki do‘kon darajasidagi kuzatilgan narx to‘plami yo‘q. Narxlar yuklangach birliklar shu yerda ko‘rinadi.'
          }
        />
      </div>
    )
  }

  const last = factValue(unitsQ.data, 'last_date')
  const left = Number(factValue(unitsQ.data, 'aggregates_left_out') ?? 0)
  const stale = factValue(unitsQ.data, 'stale') === true
  // Owners are shown for observed sources only; sample and simulated sellers appear as codes alone.
  const owners = OBSERVED_FAMILY.has(dataset.data_class)
  const link = (entityId: string) => {
    const q = new URLSearchParams({ dataset: dataset.dataset_id, product: product.product_key })
    if (synthetic) q.set('eval', '1')
    return `/korxonalar/${encodeURIComponent(entityId)}?${q.toString()}`
  }

  return (
    <div className={styles.page}>
      {header}
      <div className={styles.filters}>
        <Select
          label="Maʼlumotlar to‘plami"
          options={datasets.map((d) => ({ id: d.dataset_id, label: d.label }))}
          selectedKey={dataset.dataset_id}
          onSelectionChange={(key) => update({ dataset: String(key), product: null })}
        />
        <Select
          label="Mahsulot"
          options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.spec_label ?? k.label }))}
          selectedKey={product.product_key}
          onSelectionChange={(key) => update({ product: String(key) })}
        />
      </div>
      <p className={styles.meta}>
        <DataClassBadge value={dataset.data_class} />
        <span>
          {dataset.label} · {formatDate(dataset.coverage_start)} – {formatDate(dataset.coverage_end)}
        </span>
        {typeof last === 'string' && <AsOf date={last} stale={stale} />}
        <SourceLink url={dataset.source_url} />
      </p>
      <NonObservedNotice value={dataset.data_class} datasetLabel={dataset.label} />

      <Section
        title={unitsQ.data ? `Birliklar (${formatNumber(units.length)})` : 'Birliklar'}
        description={left > 0 ? `${formatNumber(left)} ta agregat qator (o‘rtacha narx) ro‘yxatga kiritilmadi.` : undefined}
      >
        {unitsQ.isPending ? (
          <Skeleton shape="block" height="12rem" />
        ) : unitsQ.isError ? (
          isForbidden(unitsQ.error) ? (
            <EmptyState icon="layer" headingLevel={3} title="Ruxsat yo‘q" description="Bu bo‘lim uchun “market.read” huquqi kerak." />
          ) : (
            <ErrorState
              headingLevel={3}
              title="Birliklar yuklanmadi"
              description={problemMessage(unitsQ.error)}
              onRetry={() => unitsQ.refetch()}
              isRetrying={unitsQ.isFetching}
            />
          )
        ) : units.length === 0 ? (
          <EmptyState
            icon="layer"
            headingLevel={3}
            title="Bu mahsulot bo‘yicha o‘z narx qatori bor birlik yo‘q"
            description="Faqat agregat (o‘rtacha) qatorlar bor yoki kuzatuv yuklanmagan."
          />
        ) : (
          <div className={styles.tableScroll}>
            <table className={styles.table}>
              <caption className={styles.srOnly}>O‘z narx qatori bor birliklar</caption>
              <thead>
                <tr>
                  <th scope="col">Birlik</th>
                  {owners && <th scope="col">Egasi (tasdiqlangan)</th>}
                  <th scope="col">Hudud</th>
                  <th scope="col">Narx turlari</th>
                  <th scope="col" className={styles.num}>
                    Kuzatuvlar
                  </th>
                  <th scope="col">Kuzatilgan davr</th>
                </tr>
              </thead>
              <tbody>
                {units.map((u) => (
                  <tr key={String(u.entity_id)}>
                    <th scope="row">
                      <Link href={link(String(u.entity_id))}>{String(u.entity_label)}</Link>
                    </th>
                    {owners && <td>{u.owner_id ? String(u.owner_id) : <span className={styles.muted}>—</span>}</td>}
                    <td>{[u.region_id, u.district].filter(Boolean).join(' · ') || '—'}</td>
                    <td>
                      {String(u.price_types)}{' '}
                      {!u.posted && (
                        <Badge size="sm" tone="warning">
                          e’lon qilingan narx emas
                        </Badge>
                      )}
                    </td>
                    <td className={styles.num}>{formatNumber(Number(u.observations))}</td>
                    <td>
                      {formatDate(String(u.first_date))} – {formatDate(String(u.last_date))}{' '}
                      {u.stale === true && (
                        <Badge size="sm" tone="warning">
                          eskirgan
                        </Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <ResultLimitations result={unitsQ.data} />
      </Section>
    </div>
  )
}

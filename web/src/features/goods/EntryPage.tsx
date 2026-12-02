/**
 * A registry position (/tovarlar/:productId, the entry id): its legal details as parsed from the act, the datasets
 * that cover it, and the observed dynamics of its mapped analytical products: wholesale (exchange and wholesale) and
 * retail side by side, one chart per series.
 */
import { useEffect } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import {
  Badge,
  Breadcrumbs,
  DescriptionList,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Section,
  Skeleton,
} from '../../design-system/components'
import { formatDate } from '../../lib/format'
import { SYNTHETIC_REGISTRY_LABEL } from '../shared/dataClass'
import { useDocuments, useEntries, useObservationDatasets, useRegistries } from './api'
import { CoverageList } from './CoverageList'
import { DocumentCard } from './LegalSource'
import {
  APPLICABILITY,
  ENTRY_STATUS,
  effectivePeriod,
  entryName,
  marketSide,
  parseGoodsParams,
  shownInMode,
  toGoodsParams,
  visibleCoverage,
  type EntryOut,
} from './model'
import { ProductSeries } from './ProductSeries'
import styles from './GoodsPage.module.css'

export default function EntryPage() {
  const { productId: entryId = '' } = useParams()
  const [params] = useSearchParams()
  const filters = parseGoodsParams(params)
  const entriesQ = useEntries(null, filters.asOf)
  const registriesQ = useRegistries(filters.asOf)
  const entry = entriesQ.data?.find((e) => e.id === entryId)
  const registry = registriesQ.data?.find((r) => r.id === entry?.registry_id)
  const back = `/tovarlar?${toGoodsParams({ ...filters, registry: entry?.registry_id ?? filters.registry, q: '', covered: false })}`

  useEffect(() => {
    document.title = entry ? `${entryName(entry)} · Muhim tovarlar` : 'Muhim tovarlar'
  }, [entry])

  const crumbs = <Breadcrumbs items={[{ label: 'Muhim tovarlar', href: back }, { label: entry ? entryName(entry) : entryId }]} />

  if (entriesQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Pozitsiya yuklanmoqda">
        {crumbs}
        <Skeleton shape="block" height="5rem" />
        <Skeleton shape="block" height="18rem" />
      </div>
    )
  }
  if (entriesQ.isError) {
    return (
      <div className={styles.page}>
        {crumbs}
        <ErrorState
          title="Pozitsiya yuklanmadi"
          description={problemMessage(entriesQ.error)}
          onRetry={() => entriesQ.refetch()}
          isRetrying={entriesQ.isFetching}
        />
      </div>
    )
  }
  if (!entry) {
    return (
      <div className={styles.page}>
        {crumbs}
        <EmptyState
          headingLevel={1}
          icon="document"
          title="Pozitsiya topilmadi"
          description={`${filters.asOf ? formatDate(filters.asOf) : 'Bugungi'} holatda amalda bo‘lgan pozitsiyalar orasida bu yozuv yo‘q.`}
          action={<Link href={back}>Ro‘yxatga qaytish</Link>}
        />
      </div>
    )
  }

  const status = ENTRY_STATUS[entry.status]
  return (
    <div className={styles.page}>
      <PageHeader
        breadcrumbs={crumbs}
        eyebrow={`${registry?.name_uz ?? entry.registry_id} · ${entry.position}-pozitsiya`}
        title={entryName(entry)}
        description={entryName(entry) !== entry.official_name ? entry.official_name : undefined}
        meta={
          <span className={styles.meta}>
            <Badge size="sm" tone={status.tone} icon={status.icon}>
              {status.label}
            </Badge>
            <span>{APPLICABILITY[entry.applicability]}</span>
            {entry.edition_date && <span>Tahrir {formatDate(entry.edition_date)}</span>}
          </span>
        }
      />
      {filters.synthetic && (
        <Notice tone="warning" title={SYNTHETIC_REGISTRY_LABEL}>
          Faqat tashkilotchining sintetik namunasi ko‘rsatiladi. Bu bozor yoki chakana narxlar emas.
        </Notice>
      )}

      <div className={styles.entryLayout}>
        <Section title="Hujjatdagi yozuv">
          <EntryFacts entry={entry} statusHint={status.hint} />
        </Section>
        <LegalAside slug={entry.document_slug} />
      </div>

      <Section
        title={filters.synthetic ? 'Sintetik namunadagi qamrov' : 'Kuzatuv qamrovi'}
        description="Joriy snapshotdagi narx kuzatuvlari bu pozitsiyani qaysi to‘plamlarda qamrab olgani."
        actions={<Link href={`/uzex?registry=${entry.registry_id}${filters.synthetic ? '&eval=1' : ''}`}>UZEX matritsasi (reyestr bo‘yicha)</Link>}
      >
        <CoverageList items={visibleCoverage(entry, filters.synthetic)} empty="Joriy snapshotda bu pozitsiya bo‘yicha kuzatuv yo‘q." />
      </Section>

      <Section
        title="Narx dinamikasi"
        description="Har bir grafik bitta to‘plam, tovar kaliti, narx turi va maʼlumot sinfidan iborat. Ulgurji va chakana narxlar yonma-yon ko‘rsatiladi, o‘rtachalanmaydi."
      >
        {entry.product_ids.length === 0 ? (
          <Notice tone="info" title="Analitik tovar bilan moslik tasdiqlanmagan">
            Pozitsiya hali analitik tovarga bog‘lanmagan, shuning uchun narx qatori ko‘rsatilmaydi.
          </Notice>
        ) : (
          entry.product_ids.map((id) => <ProductDynamics key={id} productId={id} synthetic={filters.synthetic} />)
        )}
      </Section>
    </div>
  )
}

function EntryFacts({ entry, statusHint }: { entry: EntryOut; statusHint: string }) {
  const items = [
    { id: 'official', term: 'Rasmiy nomi', description: entry.official_name },
    entry.name_uz ? { id: 'uz', term: 'O‘zbekcha (lotin)', description: entry.name_uz } : null,
    entry.name_uzc ? { id: 'uzc', term: 'O‘zbekcha (kirill)', description: entry.name_uzc } : null,
    entry.name_ru ? { id: 'ru', term: 'Ruscha', description: entry.name_ru } : null,
    { id: 'code', term: 'Tasniflash kodi', description: entry.classification_code ?? '–' },
    { id: 'applicability', term: 'Savdo turi', description: APPLICABILITY[entry.applicability] },
    { id: 'units', term: 'O‘lchov birliklari', description: entry.units.length ? entry.units.join(', ') : '–' },
    { id: 'period', term: 'Amal qilish', description: effectivePeriod(entry) },
    { id: 'status', term: 'Holat', description: ENTRY_STATUS[entry.status].label, note: statusHint },
    {
      id: 'products',
      term: 'Analitik tovarlar',
      description: entry.product_ids.length ? entry.product_ids.join(', ') : 'Tasdiqlangan moslik yo‘q',
    },
  ].filter((item): item is NonNullable<typeof item> => item !== null)
  return (
    <>
      <DescriptionList items={items} />
      {entry.footnotes.length > 0 && (
        <div>
          <h3 className={styles.subTitle}>Izohlar</h3>
          <ol className={styles.footnotes}>
            {entry.footnotes.map((note, i) => (
              <li key={i}>{note}</li>
            ))}
          </ol>
        </div>
      )}
    </>
  )
}

function LegalAside({ slug }: { slug: string }) {
  const documentsQ = useDocuments()
  const doc = documentsQ.data?.find((d) => d.slug === slug)
  if (documentsQ.isPending) return <Skeleton shape="block" height="10rem" />
  if (documentsQ.isError) {
    return (
      <Notice tone="critical" title="Hujjat ma’lumoti yuklanmadi">
        {problemMessage(documentsQ.error)}
      </Notice>
    )
  }
  return doc ? <DocumentCard doc={doc} /> : null
}

function ProductDynamics({ productId, synthetic }: { productId: string; synthetic: boolean }) {
  const datasetsQ = useObservationDatasets(productId)
  if (datasetsQ.isPending) return <Skeleton shape="block" height="16rem" />
  if (datasetsQ.isError) {
    return (
      <ErrorState
        headingLevel={3}
        title="Narx qatorlari ro‘yxati yuklanmadi"
        description={problemMessage(datasetsQ.error)}
        onRetry={() => datasetsQ.refetch()}
        isRetrying={datasetsQ.isFetching}
      />
    )
  }
  const datasets = datasetsQ.data.filter((d) => shownInMode(d.data_class, synthetic))
  const sides = [
    { id: 'wholesale', title: 'Ulgurji va birja', items: datasets.filter((d) => marketSide(d) === 'wholesale') },
    { id: 'retail', title: 'Chakana', items: datasets.filter((d) => marketSide(d) === 'retail') },
  ]
  return (
    <div className={styles.sides}>
      {sides.map((side) => (
        <section key={side.id} className={styles.side} aria-labelledby={`side-${productId}-${side.id}`}>
          <h3 id={`side-${productId}-${side.id}`} className={styles.subTitle}>
            {side.title}
          </h3>
          {side.items.length ? (
            side.items.map((d) => <ProductSeries key={d.dataset_id} dataset={d} />)
          ) : (
            <p className={styles.muted}>Bu tomonda kuzatilgan narx qatori yo‘q.</p>
          )}
        </section>
      ))}
    </div>
  )
}

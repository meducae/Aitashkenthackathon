/**
 * Muhim tovarlar (/tovarlar): the two legal registries of monitored goods, read from the stored legal text
 * (/regulatory/*): positions in force on a date, their legal source and edition, the monitoring requirement and how far
 * the current snapshot's datasets cover each position. State is in the URL.
 */
import { parseDate } from '@internationalized/date'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import {
  Badge,
  Button,
  DateField,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Skeleton,
  Switch,
  Table,
  Tabs,
  TextField,
  type TableColumn,
} from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { Enter, SlidingValue } from '../../design-system/motionPrimitives'
import { formatDate, formatNumber } from '../../lib/format'
import { SYNTHETIC_REGISTRY_LABEL } from '../shared/dataClass'
import { CBU_BASE_RATE, useDocuments, useEntries, useReferenceRates, useRegistries, useRequirements } from './api'
import { CoverageList } from './CoverageList'
import { DocumentCard, RequirementCard } from './LegalSource'
import {
  APPLICABILITY,
  ENTRY_STATUS,
  effectivePeriod,
  entryHref,
  entryName,
  latestEdition,
  parseGoodsParams,
  todayIso,
  toGoodsParams,
  showsUzex,
  UZEX_URL,
  visibleCoverage,
  visibleEntries,
  type EntryOut,
  type GoodsParams,
  type RegistryOut,
} from './model'
import { SourceLink } from '../shared/DataClassBadge'
import styles from './GoodsPage.module.css'

function toCalendar(value: string | null) {
  if (!value) return null
  try {
    return parseDate(value)
  } catch {
    return null
  }
}

export default function GoodsPage() {
  const [params, setParams] = useSearchParams()
  const filters = parseGoodsParams(params)
  const update = (change: Partial<GoodsParams>) => setParams(toGoodsParams({ ...filters, ...change }), { replace: true })

  const registriesQ = useRegistries(filters.asOf)
  const registries = registriesQ.data ?? []
  const registry = registries.find((r) => r.id === filters.registry) ?? registries[0]
  // Another registry chosen after the first one showed fades in; the first one (after loading) does not.
  const [shownRegistry, setShownRegistry] = useState(registry?.id)
  const [registrySwitched, setRegistrySwitched] = useState(false)
  if (registry?.id !== shownRegistry) {
    setShownRegistry(registry?.id)
    if (shownRegistry !== undefined && registry !== undefined) setRegistrySwitched(true)
  }

  useEffect(() => {
    document.title = 'Muhim tovarlar'
  }, [])

  const header = (
    <PageHeader
      title="Muhim tovarlar"
      description="Birja tovarlari va ijtimoiy ahamiyatga ega mahsulotlar: ikki huquqiy ro‘yxat."
      details={<p>Pozitsiyalar saqlangan hujjat matnidan olinadi; har biri o‘z hujjati va tahririga bog‘langan.</p>}
      meta={
        <span className={styles.meta}>
          <Icon name="calendar" size={16} /> {filters.asOf ? `${formatDate(filters.asOf)} holatiga` : 'Bugungi holat'}
        </span>
      }
    />
  )

  let body: React.ReactNode
  if (registriesQ.isPending) {
    body = <PageSkeleton />
  } else if (registriesQ.isError && !registriesQ.data) {
    body = (
      <ErrorState
        title="Reyestrlar yuklanmadi"
        description={problemMessage(registriesQ.error)}
        onRetry={() => registriesQ.refetch()}
        isRetrying={registriesQ.isFetching}
      />
    )
  } else if (!registry) {
    body = (
      <EmptyState
        icon="document"
        title="Reyestrlar hali yuklanmagan"
        description="Huquqiy hujjatlar matni saqlangach ikkala ro‘yxat shu yerda ko‘rinadi."
      />
    )
  } else {
    body = (
      <Tabs
        label="Reyestrlar"
        selectedKey={registry.id}
        onSelectionChange={(key) => update({ registry: key as RegistryOut['id'], q: '', covered: false })}
        items={registries.map((r) => ({
          id: r.id,
          label: (
            <span className={styles.tabLabel}>
              {r.name_uz} <span className={styles.tabCount}>{formatNumber(r.entries_in_force)}</span>
            </span>
          ),
          content:
            r.id === registry.id ? (
              <Enter animate={registrySwitched}>
                <RegistryPanel registry={r} filters={filters} update={update} />
              </Enter>
            ) : null,
        }))}
      />
    )
  }

  return (
    <div className={styles.page}>
      {header}
      {filters.synthetic && (
        <Notice tone="warning" title={SYNTHETIC_REGISTRY_LABEL}>
          Qamrov ustunida faqat tashkilotchining sintetik namunasi ko‘rsatiladi. Bu bozor yoki chakana narxlar emas.
        </Notice>
      )}
      {body}
    </div>
  )
}

function RegistryPanel({
  registry,
  filters,
  update,
}: {
  registry: RegistryOut
  filters: GoodsParams
  update: (change: Partial<GoodsParams>) => void
}) {
  const entriesQ = useEntries(registry.id, filters.asOf)
  const documentsQ = useDocuments()
  const requirementsQ = useRequirements()
  const doc = documentsQ.data?.find((d) => d.slug === registry.document_slug)
  const requirements = (requirementsQ.data ?? []).filter((r) => r.document_slug === registry.document_slug)
  const needsRate = requirements.some((r) => r.parameters.threshold_rate_id === CBU_BASE_RATE)
  const ratesQ = useReferenceRates(CBU_BASE_RATE, needsRate)
  const entries = entriesQ.data ?? []
  const rows = visibleEntries(entries, filters)
  const coveredCount = entries.filter((e) => visibleCoverage(e, filters.synthetic).length > 0).length
  const edition = latestEdition(entries)
  const readOn = filters.asOf ?? todayIso()

  const allColumns: TableColumn<EntryOut>[] = [
    { id: 'position', header: '№', cell: (e) => e.position, width: '3.5rem', numeric: true },
    {
      id: 'name',
      header: 'Tovar',
      isRowHeader: true,
      cell: (e) => (
        <span className={styles.nameCell}>
          <Link href={entryHref(e, filters)}>{entryName(e)}</Link>
          {entryName(e) !== e.official_name && <span className={styles.muted}>{e.official_name}</span>}
        </span>
      ),
    },
    { id: 'code', header: 'Kod', cell: (e) => (e.classification_code ? <code>{e.classification_code}</code> : '–') },
    { id: 'applicability', header: 'Savdo turi', cell: (e) => APPLICABILITY[e.applicability] },
    { id: 'units', header: 'O‘lchov birligi', cell: (e) => (e.units.length ? e.units.join(', ') : '–') },
    { id: 'period', header: 'Amal qilish', cell: (e) => effectivePeriod(e) },
    {
      id: 'status',
      header: 'Holat',
      cell: (e) => {
        const s = ENTRY_STATUS[e.status]
        return (
          <Badge size="sm" tone={s.tone} icon={s.icon}>
            {s.label}
          </Badge>
        )
      },
    },
    {
      id: 'coverage',
      header: filters.synthetic ? 'Sintetik namuna' : 'Kuzatuv qamrovi',
      cell: (e) => <CoverageList items={visibleCoverage(e, filters.synthetic)} />,
    },
  ]

  // A column no position fills (no codes or units in this registry) is left out rather than shown as a row of dashes.
  const columns = allColumns.filter(
    (c) => (c.id !== 'code' || entries.some((e) => e.classification_code)) && (c.id !== 'units' || entries.some((e) => e.units.length > 0)),
  )

  return (
    <div className={styles.panel}>
      <p className={styles.lead}>{registry.description_uz}</p>

      <div className={styles.legal}>
        {doc ? (
          <DocumentCard doc={doc} />
        ) : documentsQ.isError ? (
          <Notice tone="critical" title="Hujjat ma’lumoti yuklanmadi">
            {problemMessage(documentsQ.error)}
          </Notice>
        ) : documentsQ.isPending ? (
          <Skeleton shape="block" height="10rem" />
        ) : (
          <Notice tone="info" title="Hujjat yozuvi topilmadi">
            <code>{registry.document_slug}</code> bo‘yicha saqlangan hujjat yo‘q.
          </Notice>
        )}
        {requirements.map((r) => (
          <RequirementCard key={r.code} requirement={r} rates={ratesQ.data} date={readOn} />
        ))}
      </div>

      <div className={styles.toolbar}>
        <TextField
          label="Qidirish"
          placeholder="Nomi, pozitsiya yoki kod"
          value={filters.q}
          onChange={(q) => update({ q })}
          className={styles.search}
        />
        <DateField
          label="Holat sanasi"
          description="Shu sanada amalda bo‘lgan pozitsiyalar"
          value={toCalendar(filters.asOf)}
          onChange={(v) => update({ asOf: v ? v.toString() : null })}
        />
        <div className={styles.toggles}>
          <Switch isSelected={filters.covered} onChange={(covered) => update({ covered })}>
            Faqat qamrab olinganlar
          </Switch>
          <Switch isSelected={filters.synthetic} onChange={(synthetic) => update({ synthetic })}>
            Sintetik baholash rejimi
          </Switch>
        </div>
      </div>

      {entriesQ.isPending ? (
        <Skeleton shape="block" height="20rem" />
      ) : entriesQ.isError && !entriesQ.data ? (
        <ErrorState
          title="Pozitsiyalar yuklanmadi"
          description={problemMessage(entriesQ.error)}
          onRetry={() => entriesQ.refetch()}
          isRetrying={entriesQ.isFetching}
        />
      ) : entries.length === 0 ? (
        <EmptyState
          icon="document"
          title="Bu sanada amaldagi pozitsiya yo‘q"
          description="Tanlangan sanada hujjatning amaldagi tahririda pozitsiya topilmadi."
          action={filters.asOf ? <Button onPress={() => update({ asOf: null })}>Bugungi holatga qaytish</Button> : undefined}
        />
      ) : (
        <>
          <p className={styles.summary} aria-live="polite">
            <SlidingValue text={formatNumber(rows.length)} value={rows.length} /> / {formatNumber(entries.length)} pozitsiya ·{' '}
            {filters.synthetic ? 'sintetik namunada' : 'kuzatuv bilan qamrab olingan'}:{' '}
            <SlidingValue text={formatNumber(coveredCount)} value={coveredCount} />
            {edition ? ` · tahrir ${formatDate(edition)}` : ''}
          </p>
          <Table
            caption={`${registry.name_uz}: pozitsiyalar`}
            hideCaption
            columns={columns}
            rows={rows}
            getRowId={(e) => e.id}
            emptyMessage={
              <span>
                Qidiruvga mos pozitsiya yo‘q.{' '}
                <Button size="sm" variant="tertiary" onPress={() => update({ q: '', covered: false })}>
                  Filtrlarni tozalash
                </Button>
              </span>
            }
          />
          {rows.some((e) => showsUzex(visibleCoverage(e, filters.synthetic))) && (
            <p className={styles.muted}>
              <SourceLink url={UZEX_URL} />
            </p>
          )}
        </>
      )}
    </div>
  )
}

function PageSkeleton() {
  return (
    <div className={styles.panel} role="status" aria-label="Reyestrlar yuklanmoqda">
      <Skeleton shape="block" height="2.75rem" />
      <Skeleton shape="block" height="10rem" />
      <Skeleton shape="block" height="20rem" />
    </div>
  )
}

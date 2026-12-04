/**
 * Narx izohi (/narx-izohi): the request for one price movement. The form lives in the URL (?dataset&product&entity
 * &price_type&start&end&drivers), so a decision on /korxonalar opens it prefilled. POST /price-explanations computes
 * and stores the run on the current snapshot; the run opens at /narx-izohi/:id. The sample registry is offered only
 * in synthetic evaluation mode, simulation outputs never.
 */
import { parseDate, type CalendarDate } from '@internationalized/date'
import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import {
  Button,
  Checkbox,
  DateField,
  DemoBadge,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Section,
  Select,
  Skeleton,
  Switch,
} from '../../design-system/components'
import { formatDate, formatPercent } from '../../lib/format'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import {
  isForbidden,
  isNoSnapshot,
  useCreateExplanation,
  useObservationDatasets,
  useStoredExplanations,
  useUnits,
  type ObservationDatasetOut,
} from './api'
import { DRIVER_OPTIONS, draftFromParams, draftProblem, explanationMode, requestBody, runShown, type Driver } from './explanation'
import { offeredPriceTypes, tableRecords } from './model'
import styles from './DnaPage.module.css'

const MARKET = '__market__'
const AUTO = '__auto__'
const toCalendar = (value: string | null): CalendarDate | null => (value ? parseDate(value) : null)

export default function ExplanationRequestPage() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const synthetic = params.get('eval') === '1'
  const datasetsQ = useObservationDatasets()
  const mode = explanationMode(datasetsQ.data ?? [], synthetic)
  const datasets = mode.datasets
  const draft = draftFromParams(params)
  const dataset = datasets.find((d) => d.dataset_id === draft.dataset_id) ?? datasets[0]
  const product = dataset?.product_keys.find((k) => k.product_key === draft.product_key) ?? dataset?.product_keys[0]
  const unitsQ = useUnits(dataset?.dataset_id ?? null, product?.product_key ?? null)
  const units = tableRecords(unitsQ.data, 'units')
  const create = useCreateExplanation()

  useEffect(() => {
    document.title = 'Narx izohi'
  }, [])

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === '') next.delete(key)
      else next.set(key, value)
    }
    create.reset()
    setParams(next, { replace: true })
  }

  const header = (
    <PageHeader
      title="Narx izohi"
      description="Kuzatilgan o‘zgarish model kutgani bilan solishtiriladi; tushuntirilmagan qoldiq ustama emas."
      actions={
        <Switch
          isSelected={mode.synthetic}
          isDisabled={mode.demo}
          onChange={(on) => update({ eval: on ? '1' : null, dataset: null, product: null, entity: null, price_type: null })}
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
            description={`${problemMessage(datasetsQ.error)} Izoh snapshot qurilgach hisoblanadi.`}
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
          title={mode.synthetic ? 'Sintetik baholash to‘plami yo‘q' : 'Kuzatilgan narx to‘plami yo‘q'}
          description={
            mode.synthetic
              ? 'Joriy snapshotda sintetik baholash to‘plami yo‘q.'
              : 'Joriy snapshotda kuzatilgan narx to‘plami yo‘q. Narxlar yuklangach izoh shu yerda hisoblanadi.'
          }
        />
      </div>
    )
  }

  // Without dates the window is the dataset's last observed period, shown in the fields and editable: a judge can run
  // an explanation at once (the server refuses a unit without an observation there, with its reason).
  const resolved = {
    ...draft,
    dataset_id: dataset.dataset_id,
    product_key: product.product_key,
    event_start: draft.event_start ?? dataset.coverage_end ?? null,
    event_end: draft.event_end ?? dataset.coverage_end ?? null,
  }
  const unitKnown = resolved.entity_id === null || units.some((u) => u.entity_id === resolved.entity_id)
  const problem = draftProblem(resolved) ?? (unitKnown || unitsQ.isPending ? null : 'Tanlangan birlik bu mahsulotda yo‘q.')
  const offered = offeredPriceTypes(create.error)
  const typeLabel = (t: string) => dataset.price_types.find((p) => p.price_type === t)?.label_uz ?? t
  const toggle = (driver: Driver, on: boolean) => {
    const next = on ? [...resolved.drivers, driver] : resolved.drivers.filter((d) => d !== driver)
    const ordered = DRIVER_OPTIONS.map((d) => d.id).filter((d) => next.includes(d))
    update({ drivers: ordered.join(',') || ',' }) // ',' keeps an empty choice (no drivers) apart from the default
  }
  const submit = () => {
    if (problem) return
    create.mutate(requestBody(resolved), {
      onSuccess: (run) => navigate(`/narx-izohi/${encodeURIComponent(run.id)}${mode.synthetic ? '?eval=1' : ''}`),
    })
  }

  return (
    <div className={styles.page}>
      {header}
      <p className={styles.meta}>
        <DataClassBadge value={dataset.data_class} />
        {dataset.demo && <DemoBadge />}
        <span>
          {dataset.label} · {formatDate(dataset.coverage_start)} – {formatDate(dataset.coverage_end)}
        </span>
        <SourceLink url={dataset.source_url} />
      </p>
      <NonObservedNotice value={dataset.data_class} datasetLabel={dataset.label} />
      {params.get('event') && (
        // The terminal's event key is not read here: said so, and no other event is put in its place.
        <Notice tone="info" title="Hodisa havolasi ochilmadi">
          «{params.get('event')}» bu sahifada ochilmaydi: narx harakatini quyidagi so‘rovda tanlang.
        </Notice>
      )}
      <StoredRuns datasets={datasets} synthetic={mode.synthetic} />

      <Section title="Qaysi narx harakati izohlanadi" description="Model faqat hodisagacha bo‘lgan davrlarda o‘qitiladi.">
        <form
          className={styles.form}
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          <div className={styles.filters}>
            <Select
              label="Maʼlumotlar to‘plami"
              options={datasets.map((d) => ({ id: d.dataset_id, label: d.label }))}
              selectedKey={dataset.dataset_id}
              onSelectionChange={(key) => update({ dataset: String(key), product: null, entity: null, price_type: null })}
            />
            <Select
              label="Mahsulot"
              // The Uzbek Latin label (catalogue, source or transliteration), as the stored runs name it; spec_label
              // keeps the source's own text (Russian on uzex.uz) and is never an option's name.
              options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.label }))}
              selectedKey={product.product_key}
              onSelectionChange={(key) => update({ product: String(key), entity: null, price_type: null })}
            />
            <Select
              label="Birlik"
              options={[
                { id: MARKET, label: 'Bozor medianasi (barcha birliklar)' },
                ...units.map((u) => ({ id: String(u.entity_id), label: String(u.entity_label) })),
              ]}
              selectedKey={resolved.entity_id ?? MARKET}
              onSelectionChange={(key) => update({ entity: key === MARKET ? null : String(key) })}
            />
            <Select
              label="Narx turi"
              options={[
                { id: AUTO, label: 'Avtomatik (mahsulotda yagona tur bo‘lsa)' },
                ...dataset.price_types.map((p) => ({ id: p.price_type, label: p.label_uz })),
              ]}
              selectedKey={resolved.price_type ?? AUTO}
              onSelectionChange={(key) => update({ price_type: key === AUTO ? null : String(key) })}
            />
            <DateField
              label="Hodisa boshi"
              value={toCalendar(resolved.event_start)}
              onChange={(v) => update({ start: v ? v.toString() : null })}
            />
            <DateField
              label="Hodisa oxiri"
              value={toCalendar(resolved.event_end)}
              onChange={(v) => update({ end: v ? v.toString() : null })}
            />
          </div>
          <fieldset className={styles.drivers}>
            <legend>Omillar</legend>
            {DRIVER_OPTIONS.map((d) => (
              <Checkbox key={d.id} isSelected={resolved.drivers.includes(d.id)} onChange={(on) => toggle(d.id, on)}>
                {d.label}
              </Checkbox>
            ))}
          </fieldset>
          {problem && <p className={styles.muted}>{problem}</p>}
          <div>
            <Button type="submit" variant="primary" isDisabled={Boolean(problem)} isLoading={create.isPending}>
              Izohlash
            </Button>
          </div>
        </form>
        {offered.length > 0 ? (
          <Notice tone="warning" title="Narx turini tanlang">
            <p>Bu mahsulotda bir nechta narx turi bor; turlar bitta qatorga aralashtirilmaydi.</p>
            <div className={styles.choices}>
              {offered.map((t) => (
                <Button key={t} variant="secondary" size="sm" onPress={() => update({ price_type: t })}>
                  {typeLabel(t)}
                </Button>
              ))}
            </div>
          </Notice>
        ) : (
          create.isError && (
            <Notice tone={isForbidden(create.error) ? 'warning' : 'critical'} title="Izoh hisoblanmadi">
              {isForbidden(create.error) ? 'Bu bo‘lim uchun “market.read” huquqi kerak.' : problemMessage(create.error)}
            </Notice>
          )
        )}
      </Section>
    </div>
  )
}

/** The mode's stored runs from every one of its datasets: decomposed (reconciled) runs first, then newest, so the
 * default view leads with an explanation that adds up and hides none. A judge opens a run without starting a new one
 * (read-only): a run on observed prices outside evaluation mode, the sample's in it, demo data never. */
function StoredRuns({ datasets, synthetic }: { datasets: readonly ObservationDatasetOut[]; synthetic: boolean }) {
  const lists = useStoredExplanations(datasets.map((d) => d.dataset_id))
  if (lists.some((q) => q.isPending) || lists.every((q) => !q.data)) return null // never holds up the request form
  const runs = lists
    .flatMap((q) => q.data?.items ?? [])
    .filter((r) => runShown(r.data_class, synthetic) && !r.demo)
    .sort((a, b) => Number(b.decomposition_valid) - Number(a.decomposition_valid) || Date.parse(b.created_at) - Date.parse(a.created_at))
    .slice(0, 10)
  const product = (datasetId: string, key: string) =>
    datasets.find((d) => d.dataset_id === datasetId)?.product_keys.find((k) => k.product_key === key)?.label ?? key
  return (
    <Section
      title="Saqlangan izohlar"
      description="Barcha to‘plamlar bo‘yicha: avval tarkibiy qismlarga ajratilgan izohlar, eng yangisi birinchi. Ochish yangi hisob boshlamaydi."
    >
      {runs.length === 0 ? (
        <p className={styles.muted}>Bu rejimda saqlangan izoh hali yo‘q.</p>
      ) : (
        <div className={styles.tableScroll}>
          <table className={styles.table}>
            <caption className={styles.srOnly}>Saqlangan izohlar</caption>
            <thead>
              <tr>
                <th scope="col">Tovar</th>
                <th scope="col">Birlik</th>
                <th scope="col">Davr</th>
                <th scope="col" className={styles.num}>
                  Kuzatilgan
                </th>
                <th scope="col" className={styles.num}>
                  Kutilgan
                </th>
                <th scope="col">Saqlangan</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <th scope="row" className={styles.wrapCell}>
                    <Link href={`/narx-izohi/${encodeURIComponent(r.id)}${synthetic ? '?eval=1' : ''}`}>
                      {product(r.dataset_id, r.product_key)}
                    </Link>
                    <span className={styles.cellNote}>{r.dataset_label ?? r.dataset_id}</span>
                  </th>
                  <td>{r.entity_label ?? 'Bozor qatori'}</td>
                  <td>
                    {formatDate(r.event_start)} – {formatDate(r.event_end)}
                  </td>
                  <td className={styles.num}>{formatPercent(r.observed_change_pct, 1)}</td>
                  <td className={styles.num}>{r.decomposition_valid ? formatPercent(r.expected_change_pct, 1) : '—'}</td>
                  <td>{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  )
}

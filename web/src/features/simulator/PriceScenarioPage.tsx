/**
 * Bir oylik narx ssenariysi (/simulyator/bir-oylik; directive 06, frame 5): the controls and the result in one place.
 * The analyst sets the USD/UZS change, the local cost change (an assumption, never official inflation), the import
 * share and one seller's internal adjustment; the server computes each seller's one-month result from its observed
 * base price. Observed prices are a solid line, the result a dashed one; after each change the table marks the sellers
 * whose result moved. Base datasets come from /observations/datasets: per-seller daily prices only, synthetic ones only
 * in evaluation mode (?eval=1), one class per analysis.
 */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { getJson, problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  Checkbox,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  NumberField,
  PageHeader,
  Section,
  Select,
  Skeleton,
  Switch,
  Table,
  type TableColumn,
} from '../../design-system/components'
import { cx } from '../../design-system/cx'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { cellOf, factOf } from './model'
import { PriceScenarioChart } from './PriceScenarioChart'
import {
  agentModelHref,
  ASSUMPTION_UZ,
  eligibleDatasets,
  PRICE_TYPES,
  changedEntities,
  changedInput,
  entityRows,
  INPUT_LABEL_UZ,
  lookbackTable,
  PRICE_TYPE_UZ,
  STATUS_UZ,
  usePriceScenario,
  type EntityRow,
  type Inputs,
  type ObservationDataset,
  type PriceScenarioRequest,
  type PriceType,
  NO_UNIT_UZ,
  unitOf,
} from './priceScenario'
import styles from './Simulator.module.css'

const DEFAULT_INPUTS: Inputs = { fx: 0, local: 0, internal: 0, importShare: null, threshold: false, entity: null }
const DEBOUNCE_MS = 350

function entityNoun(dataset: ObservationDataset | undefined): { one: string; many: string } {
  return dataset?.market_type === 'retail' ? { one: 'Do‘kon', many: 'do‘kon' } : { one: 'Sotuvchi', many: 'sotuvchi' }
}

const pct = (v: number | null, decimals = 2) => (v === null ? '—' : `${v > 0 ? '+' : ''}${formatNumber(v, decimals)}%`)
const arrow = (v: number | null) => (v === null || v === 0 ? '' : v > 0 ? '▲ ' : '▼ ')

/** `value` once it has stopped changing for `ms`; a new `resetKey` (another base series) takes the value at once. */
function useDebounced<T>(value: T, ms: number, resetKey: string): T {
  const [settled, setSettled] = useState({ value, key: resetKey })
  if (settled.key !== resetKey) setSettled({ value, key: resetKey })
  useEffect(() => {
    const t = setTimeout(() => setSettled({ value, key: resetKey }), ms)
    return () => clearTimeout(t)
  }, [value, ms, resetKey])
  return settled.key === resetKey ? settled.value : value
}

export default function PriceScenarioPage() {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const evaluation = params.get('eval') === '1'
  const datasetsQ = useQuery({
    queryKey: ['observations', 'datasets'],
    queryFn: () => getJson<ObservationDataset[]>('/api/v1/observations/datasets'),
  })
  const datasets = eligibleDatasets(datasetsQ.data ?? [], evaluation)

  const [datasetId, setDatasetId] = useState<string | null>(null)
  const dataset = datasets.find((d) => d.dataset_id === datasetId) ?? datasets[0]
  const [productKey, setProductKey] = useState<string | null>(null)
  const product = dataset?.product_keys.find((p) => p.product_key === productKey) ?? dataset?.product_keys[0]
  const priceTypes = (dataset?.price_types ?? []).filter((p) => (PRICE_TYPES as readonly string[]).includes(p.price_type))
  const [priceTypeKey, setPriceTypeKey] = useState<string | null>(null)
  const priceType = (priceTypes.find((p) => p.price_type === priceTypeKey) ?? priceTypes.find((p) => p.primary) ?? priceTypes[0])
    ?.price_type as PriceType | undefined

  const [inputs, setInputs] = useState<Inputs>(DEFAULT_INPUTS)
  const baseKey = `${dataset?.dataset_id}|${product?.product_key}|${priceType}`
  const settled = useDebounced(inputs, DEBOUNCE_MS, baseKey)

  // The chart and the internal adjustment need one seller: the chosen one, else the first of the server's first answer.
  const [lastEntities, setLastEntities] = useState<EntityRow[]>([])
  const entity = settled.entity ?? lastEntities[0]?.entity_id ?? null
  const request: PriceScenarioRequest | null =
    dataset && product && priceType
      ? {
          dataset_id: dataset.dataset_id,
          product_key: product.product_key,
          price_type: priceType,
          fx_pct: settled.fx,
          local_cost_pct: settled.local,
          internal_pct: entity ? settled.internal : 0,
          chosen_entity_id: entity,
          import_share_pct: settled.importShare,
          use_history_threshold: settled.threshold,
        }
      : null
  const scenarioQ = usePriceScenario(request)
  const result = scenarioQ.data
  const rows = useMemo(() => entityRows(result), [result])

  // Remember the answer before the last input change, to say which sellers it touched.
  const [history, setHistory] = useState<{ inputs: Inputs; rows: EntityRow[]; key: string } | null>(null)
  const [previous, setPrevious] = useState<{ inputs: Inputs; rows: EntityRow[] } | null>(null)
  // A new server answer (not the placeholder kept while the next one loads): the one before it becomes `previous`.
  // Updated during render, React's pattern for state derived from a changing value.
  const answerKey = scenarioQ.isPlaceholderData || !result ? null : JSON.stringify(request)
  if (answerKey && answerKey !== history?.key) {
    if (history && history.rows.length) setPrevious({ inputs: history.inputs, rows: history.rows })
    setHistory({ inputs: settled, rows, key: answerKey })
    if (!settled.entity && rows.length && lastEntities.length === 0) setLastEntities(rows)
  }
  const moved = previous ? changedEntities(previous.rows, rows) : new Set<string>()
  const what = previous && history ? changedInput(previous.inputs, history.inputs) : null
  // The seller the controls show: the analyst's pick at once (the request follows after the debounce).
  const shownEntity = inputs.entity ?? lastEntities[0]?.entity_id ?? null
  const serverShare = factOf(result, 'import_share_pct')?.value

  const noun = entityNoun(dataset)
  const update = (patch: Partial<Inputs>) => setInputs((i) => ({ ...i, ...patch }))
  const resetFor = () => {
    setInputs(DEFAULT_INPUTS)
    setLastEntities([])
    setHistory(null)
    setPrevious(null)
  }

  const header = (
    <PageHeader
      eyebrow="Laboratoriya"
      title="Bir oylik narx ssenariysi"
      description="Kuzatilgan boshlang‘ich narxdan bir oylik shartli hisob: USD/UZS, mahalliy xarajat va tanlangan sotuvchining ichki tuzatishi. Prognoz emas; kuzatuvlar o‘zgarmaydi."
      meta={
        <Badge tone="warning" icon="diagram" size="sm">
          Hisoblangan, shartli
        </Badge>
      }
      actions={
        <Link href="/simulyator" variant="standalone">
          Agent modeli (simulyator)
        </Link>
      }
    />
  )
  const evaluationSwitch = (
    <Switch
      isSelected={evaluation}
      onChange={(on) => {
        const next = new URLSearchParams(params)
        if (on) next.set('eval', '1')
        else next.delete('eval')
        setParams(next, { replace: true })
        setDatasetId(null)
        resetFor()
      }}
    >
      Sintetik baholash rejimi (sun’iy sinov to‘plamlari)
    </Switch>
  )

  if (datasetsQ.isPending) {
    return (
      <div className={styles.page}>
        {header}
        <Skeleton shape="block" height="16rem" />
      </div>
    )
  }
  if (datasetsQ.isError) {
    return (
      <div className={styles.page}>
        {header}
        <ErrorState
          title="Kuzatuv to‘plamlari yuklanmadi"
          description={problemMessage(datasetsQ.error)}
          onRetry={() => datasetsQ.refetch()}
          isRetrying={datasetsQ.isFetching}
        />
      </div>
    )
  }
  if (!dataset) {
    return (
      <div className={styles.page}>
        {header}
        {evaluationSwitch}
        <EmptyState
          icon="layer"
          headingLevel={2}
          title="Sotuvchi kesimidagi kunlik narxlar to‘plami yo‘q"
          description={
            evaluation
              ? 'Ssenariy har bir sotuvchining kuzatilgan boshlang‘ich narxidan hisoblanadi. Joriy snapshotda na kuzatilgan, na sun’iy sinov to‘plami bor. To‘plam snapshotga qo‘shilgach, ssenariy shu yerda hisoblanadi.'
              : 'Ssenariy har bir sotuvchining kuzatilgan boshlang‘ich narxidan hisoblanadi. Joriy snapshotda sotuvchi yoki do‘kon kesimidagi kunlik narxlar kerak: uzex.uz ning ochiq to‘rt haftalik oynasi yoki yuklangan CSV kuzatuvlari. Sun’iy sinov to‘plami faqat sintetik baholash rejimida ko‘rinadi.'
          }
        />
      </div>
    )
  }

  const context = result?.context
  const lookback = lookbackTable(result)
  const covered = factOf(result, 'covered')
  const total = factOf(result, 'entities')
  const meanBase = factOf(result, 'mean_base')
  const meanScenario = factOf(result, 'mean_scenario')
  const unit = rows.find((r) => r.unit)?.unit ?? unitOf(product?.price_unit_label) ?? unitOf(dataset.price_unit_label) ?? NO_UNIT_UZ
  const notes = result?.context?.notes ?? []
  const reasons = result?.eligibility?.reasons ?? []
  const assumptions = result?.tables?.find((t) => t.name === 'assumptions')
  // The answer's own chosen seller (its lookback belongs to it), and the source row of its base price.
  const answerEntity = typeof result?.params?.chosen_entity_id === 'string' ? result.params.chosen_entity_id : entity
  const chosenRow = rows.find((r) => r.entity_id === answerEntity)
  const baseRow = lookback?.rows.find((r) => String(cellOf(lookback, r, 'obs_date')).slice(0, 10) === chosenRow?.base_date?.slice(0, 10))
  const baseSource =
    lookback && baseRow && typeof cellOf(lookback, baseRow, 'source_file_id') === 'string' && typeof cellOf(lookback, baseRow, 'source_line') === 'number'
      ? { file: String(cellOf(lookback, baseRow, 'source_file_id')), line: Number(cellOf(lookback, baseRow, 'source_line')) }
      : null

  const columns: TableColumn<EntityRow>[] = [
    {
      id: 'entity',
      header: noun.one,
      isRowHeader: true,
      cell: (r) => (
        <span className={styles.cellStack}>
          <code>{r.entity_id}</code>
          {moved.has(r.entity_id) && (
            <Badge tone="info" icon="pulse" size="sm">
              o‘zgardi
            </Badge>
          )}
        </span>
      ),
    },
    {
      id: 'base',
      header: 'Boshlang‘ich narx',
      numeric: true,
      cell: (r) => (
        <span className={styles.cellStack}>
          <span>{r.base_price === null ? '—' : formatNumber(r.base_price, 2)}</span>
          <span className={styles.muted}>{r.base_date ? formatDate(r.base_date) : 'shu kuni yo‘q'}</span>
        </span>
      ),
    },
    {
      id: 'assumption',
      header: 'Faraz',
      cell: (r) => (
        <span className={styles.cellStack}>
          <span>{pct(r.modelled_change_pct)}</span>
          <span className={styles.muted}>{r.internal_applied ? 'USD, mahalliy xarajat va ichki tuzatish' : 'USD va mahalliy xarajat'}</span>
        </span>
      ),
    },
    { id: 'scenario', header: 'Yangi hisob', numeric: true, cell: (r) => (r.scenario_price === null ? '—' : formatNumber(r.scenario_price, 2)) },
    {
      id: 'diff',
      header: 'Farq',
      numeric: true,
      cell: (r) => (r.diff === null ? '—' : `${arrow(r.diff)}${formatNumber(r.diff, 2)} (${pct(r.diff_pct)})`),
    },
    {
      id: 'step',
      header: 'Odatiy qadam',
      numeric: true,
      cell: (r) => (r.threshold_pct === null ? '—' : `${formatNumber(r.threshold_pct, 2)}% · ${formatNumber(r.history_moves ?? 0)} siljish`),
    },
    { id: 'status', header: 'Holat', cell: (r) => STATUS_UZ[r.status] ?? r.status },
  ]

  return (
    <div className={styles.page}>
      {header}
      {evaluationSwitch}
      {dataset.data_class === 'synthetic_evaluation' && (
        <Notice tone="warning" live="off" title={dataset.label}>
          Sun’iy sinov ma’lumoti: haqiqiy sotuvchilar va haqiqiy narxlar emas. Faqat usulni sinash uchun.
        </Notice>
      )}
      <div className={styles.scenarioLayout}>
        <form className={styles.scenarioControls} aria-label="Ssenariy boshqaruvi" onSubmit={(e) => e.preventDefault()}>
          <Select
            label="Kuzatuv to‘plami"
            options={datasets.map((d) => ({ id: d.dataset_id, label: d.label }))}
            selectedKey={dataset.dataset_id}
            onSelectionChange={(k) => {
              setDatasetId(String(k))
              setProductKey(null)
              setPriceTypeKey(null)
              resetFor()
            }}
          />
          <div className={styles.badgeRow}>
            <DataClassBadge value={dataset.data_class} size="sm" />
          </div>
          <Select
            label="Mahsulot"
            options={dataset.product_keys.map((p) => ({ id: p.product_key, label: p.label }))}
            selectedKey={product?.product_key ?? null}
            onSelectionChange={(k) => {
              setProductKey(String(k))
              resetFor()
            }}
          />
          <Select
            label="Narx turi"
            options={priceTypes.map((p) => ({ id: p.price_type, label: p.label_uz || PRICE_TYPE_UZ[p.price_type as PriceType] }))}
            selectedKey={priceType ?? null}
            onSelectionChange={(k) => {
              setPriceTypeKey(String(k))
              resetFor()
            }}
          />
          <NumberField
            label={INPUT_LABEL_UZ.fx}
            unit="%"
            value={inputs.fx}
            minValue={-50}
            maxValue={50}
            step={1}
            onChange={(v) => update({ fx: Number.isFinite(v) ? v : 0 })}
            description="Valyutaga bog‘liq xarajat ulushiga qo‘llanadi."
          />
          <NumberField
            label={INPUT_LABEL_UZ.local}
            unit="%"
            value={inputs.local}
            minValue={-50}
            maxValue={50}
            step={1}
            onChange={(v) => update({ local: Number.isFinite(v) ? v : 0 })}
            description="Import qismi chiqarilgan mahalliy xarajat farazi. Rasmiy inflyatsiya emas: inflyatsiya indeksi o‘z birligi, davri, manbasi va bog‘lanish modelini talab qiladi."
          />
          <Checkbox
            isSelected={inputs.importShare !== null}
            isDisabled={inputs.importShare === null && typeof serverShare !== 'number'}
            onChange={(on) => update({ importShare: on && typeof serverShare === 'number' ? serverShare : null })}
            description={
              typeof serverShare === 'number' && inputs.importShare === null
                ? `Hozir faol parametrlar to‘plamidagi qiymat: ${formatNumber(serverShare, 1)}% (manbasi farazlar jadvalida).`
                : 'Belgilanmasa, faol parametrlar to‘plamidagi qiymat ishlatiladi (manbasi farazlar jadvalida).'
            }
          >
            {INPUT_LABEL_UZ.importShare}: o‘z farazim
          </Checkbox>
          {inputs.importShare !== null && (
            <NumberField
              label={INPUT_LABEL_UZ.importShare}
              unit="%"
              value={inputs.importShare}
              minValue={0}
              maxValue={100}
              step={5}
              onChange={(v) => {
                if (Number.isFinite(v)) update({ importShare: v })
              }}
              description="Foydalanuvchi farazi."
            />
          )}
          <Select
            label={`Tanlangan ${noun.many}`}
            options={(rows.length ? rows : lastEntities).map((r) => ({ id: r.entity_id, label: r.entity_id }))}
            selectedKey={shownEntity}
            onSelectionChange={(k) => update({ entity: String(k) })}
            description="Grafikda shu ko‘rinadi; ichki tuzatish faqat unga qo‘llanadi."
          />
          <NumberField
            label={INPUT_LABEL_UZ.internal}
            unit="%"
            value={inputs.internal}
            minValue={-50}
            maxValue={50}
            step={1}
            isDisabled={!shownEntity}
            onChange={(v) => update({ internal: Number.isFinite(v) ? v : 0 })}
            description={shownEntity ? `Faqat ${shownEntity} uchun; boshqalarga qo‘llanmaydi.` : `Avval ${noun.many}ni tanlang.`}
          />
          <Checkbox
            isSelected={inputs.threshold}
            onChange={(on) => update({ threshold: on })}
            description="Hisoblangan o‘zgarish sotuvchining odatiy narx qadamidan (kamida 3 ta siljish medianasi) kichik bo‘lsa, narx o‘zgarmaydi."
          >
            {INPUT_LABEL_UZ.threshold}
          </Checkbox>
        </form>

        <div className={cx(styles.scenarioResult, scenarioQ.isPlaceholderData && styles.stale)} aria-busy={scenarioQ.isFetching}>
          {scenarioQ.isError ? (
            <Notice tone="critical" live="auto" title="Ssenariy hisoblanmadi">
              {problemMessage(scenarioQ.error)}
            </Notice>
          ) : !result ? (
            <Skeleton shape="block" height="16rem" />
          ) : (
            <>
              <div className={styles.badgeRow} role="group" aria-label="Ma’lumot kelib chiqishi">
                <DataClassBadge value={context?.provenance} size="sm" />
                <span className={styles.muted}>{context?.dataset_label}</span>
                <DataClassBadge value="simulation_output" size="sm" />
                <span className={styles.muted}>bir oylik ssenariy: hisoblangan, shartli</span>
                {scenarioQ.isFetching && <span className={styles.muted}>Hisoblanmoqda…</span>}
              </div>

              <p className={cx(styles.note, styles.liveNote)} role="status">
                {previous && (what || moved.size > 0)
                  ? `${what ? `Oxirgi o‘zgarish: ${what === 'entity' ? `tanlangan ${noun.many}` : INPUT_LABEL_UZ[what]}.` : 'Bir nechta kiritma birga o‘zgardi.'} ${
                      moved.size
                        ? `Natijasi o‘zgargan ${noun.many}: ${[...moved].join(', ')} (${formatNumber(moved.size)} ta).`
                        : `Hech bir ${noun.many} natijasi o‘zgarmadi.`
                    }`
                  : ''}
              </p>

              {chosenRow && lookback ? (
                <>
                  <PriceScenarioChart lookback={lookback} row={chosenRow} entityLabel={chosenRow.entity_id} observedLabel={context?.dataset_label ?? ''} />
                  {baseSource && (
                    <p className={styles.note}>
                      {chosenRow.entity_id} asos narxi ({chosenRow.base_date ? formatDate(chosenRow.base_date) : '—'}): manba fayl{' '}
                      <code>{baseSource.file}</code>, satr {formatNumber(baseSource.line)}.
                    </p>
                  )}
                </>
              ) : (
                <p className={styles.note}>Grafik uchun {noun.many}ni tanlang.</p>
              )}

              {covered && total && (
                <p className={styles.note}>
                  Qamrab olingan: {formatNumber(Number(covered.value))} / {formatNumber(Number(total.value))} {noun.many}
                  {meanBase && meanScenario && meanBase.value !== null && meanScenario.value !== null
                    ? ` · teng vaznli o‘rtacha ${formatNumber(Number(meanBase.value), 2)} → ${formatNumber(Number(meanScenario.value), 2)} ${unit}`
                    : ''}
                  .
                </p>
              )}

              <Table
                caption={`${noun.one}lar: boshlang‘ich narx, faraz va yangi hisob`}
                columns={columns}
                rows={rows}
                getRowId={(r) => r.entity_id}
                isRowHighlighted={(r) => moved.has(r.entity_id)}
                emptyMessage={`Bu sana uchun ${noun.many} narxi yo‘q.`}
              />
              {reasons.length > 0 && (
                <ul className={styles.notes}>
                  {reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              )}

              {assumptions && (
                <Section title="Farazlar va ularning manbasi" level={3}>
                  <Table
                    caption="Farazlar"
                    hideCaption
                    columns={[
                      { id: 'name', header: 'Kiritma', isRowHeader: true, cell: (r: unknown[]) => ASSUMPTION_UZ[String(cellOf(assumptions, r, 'name'))] ?? String(cellOf(assumptions, r, 'name')) },
                      {
                        id: 'value',
                        header: 'Qiymat',
                        numeric: true,
                        cell: (r: unknown[]) => {
                          const v = cellOf(assumptions, r, 'value')
                          return typeof v === 'number' ? `${formatNumber(v, 2)} ${String(cellOf(assumptions, r, 'unit') ?? '')}`.trim() : '—'
                        },
                      },
                      { id: 'source', header: 'Manba', cell: (r: unknown[]) => String(cellOf(assumptions, r, 'source') ?? '—') },
                    ]}
                    rows={assumptions.rows}
                    getRowId={(row) => String(row[0])}
                  />
                </Section>
              )}

              {notes.length > 0 && (
                <ul className={styles.notes} aria-label="Izohlar">
                  {notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              )}

              <Section title="Agent modelida sinash" level={3}>
                <p className={styles.note}>
                  Taxminiy moslik: USD o‘zgarishi xaridning import qismiga, mahalliy xarajat ulgurji narx va tashish
                  xarajatiga beriladi. Operatsion xarajat qismi o‘zgarmaydi, ichki tuzatish o‘tkazilmaydi (agentlar
                  virtual, kuzatilgan sotuvchilar emas). Agent modeli narxni qisman va kechikib moslaydi, shuning uchun
                  uning natijasi bu formuladan farq qiladi.
                </p>
                {can('simulation.run') ? (
                  settled.fx !== 0 || settled.local !== 0 ? (
                    <Link href={agentModelHref(settled.fx, settled.local)} variant="standalone">
                      Shu farazlar bilan agent ssenariysini tuzish
                    </Link>
                  ) : (
                    <p className={styles.muted}>USD yoki mahalliy xarajat o‘zgarishini kiriting.</p>
                  )
                ) : (
                  <p className={styles.muted}>Agent ssenariysini ishga tushirish uchun simulation.run ruxsati kerak.</p>
                )}
              </Section>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

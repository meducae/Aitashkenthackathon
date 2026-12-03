/**
 * Playback of computed simulation states. The scrubber steps through the periods stored in the run artefact (the week
 * or day table of GET /runs/{id}/results, as the page's period control says); it never interpolates between them, and
 * the figures change in one step per stored period (no tweening, which would show values the model never computed). The chain shows how a day's state propagates:
 * external factors → wholesale → unit cost → shelf price of the virtual agents → consumers. A layer appears only when
 * the server's result carries its column. The parent keys this component by run, product and period, so a new run or
 * period starts at its first stored state.
 */
import { useEffect, useMemo, useState, type KeyboardEvent } from 'react'
import { IconButton, SegmentedControl } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import type { IconName } from '../../design-system/icons/registry'
import { formatDate } from '../../lib/format'
import {
  cellOf,
  columnOf,
  formatCell,
  formatInterval,
  numOf,
  pairDescriptor,
  periodsOf,
  rowAt,
  shocksActiveIn,
  sideBySide,
  tableOf,
  TARGET_LABEL_UZ,
} from './model'
import { SimChart } from './parts'
import type { AnalyticResult, Freq, ResultTable, ShockSpec } from './types'
import styles from './Simulator.module.css'

interface Stage {
  id: string
  title: string
  icon: IconName
  /** table name in the run results, the column, and an optional replicate interval */
  table: 'price_paths' | 'factors' | 'chain_paths'
  column: string
  lo?: string
  hi?: string
  extra?: { column: string; label: string }[]
  note?: string
}

/**
 * The propagation chain, in causal order (engine.py daily schedule steps 1–8). Producers and the exchange are the
 * wholesale index; distributors are a cost layer (transport and distribution), not agents in engine v1; retailers are the
 * virtual agents; consumers are the simulated sales and expenditure.
 */
const STAGES: Stage[] = [
  { id: 'fx', title: 'Import: USD/UZS', icon: 'exchange', table: 'factors', column: 'usd_uzs', lo: 'usd_uzs_lo', hi: 'usd_uzs_hi' },
  {
    id: 'wholesale',
    title: 'Ishlab chiqaruvchilar va UZEX: ulgurji indeks',
    icon: 'trade',
    table: 'chain_paths',
    column: 'wholesale_index',
    lo: 'wholesale_index_lo',
    hi: 'wholesale_index_hi',
    extra: [{ column: 'cost_procurement', label: 'Xarid tannarxi' }],
  },
  {
    id: 'distribution',
    title: 'Distribyutsiya: tashish xarajati',
    icon: 'truck',
    table: 'chain_paths',
    column: 'cost_distribution',
    note: 'Xarajat qatlami, agent emas',
  },
  {
    id: 'price',
    title: 'Chakana: V-agentlar narxi',
    icon: 'store',
    table: 'price_paths',
    column: 'price_wavg',
    lo: 'price_wavg_lo',
    hi: 'price_wavg_hi',
    extra: [
      { column: 'cost_mean', label: 'To‘liq tannarx' },
      { column: 'price_changes', label: 'Narx o‘zgarishlari' },
    ],
  },
  { id: 'consumers', title: 'Iste’molchilar', icon: 'team', table: 'price_paths', column: 'sales', extra: [{ column: 'expenditure', label: 'Xarajat' }] },
]

const SPEED_IDS = ['4', '12', '30'] as const
type Speed = (typeof SPEED_IDS)[number]

/** Words for one stored state of each period table. */
const UNIT: Record<Freq, { one: string; title: string; on: string }> = {
  day: { one: 'kun', title: 'Kunlik', on: 'Shu kuni' },
  week: { one: 'hafta', title: 'Haftalik', on: 'Shu haftada' },
}

export interface PlaybackProps {
  scenario: AnalyticResult
  baseline: AnalyticResult | null
  compare: AnalyticResult | null
  product: string | null
  /** which stored table the results are: one playback step per stored week or day */
  freq: Freq
  startDate: string | null
  shocks: readonly ShockSpec[]
}

export function Playback({ scenario, baseline, compare, product, freq, startDate, shocks }: PlaybackProps) {
  const unit = UNIT[freq]
  const sPaths = tableOf(scenario, 'price_paths')
  const frames = useMemo(() => periodsOf(sPaths, product), [sPaths, product])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState<Speed>(freq === 'day' ? '12' : '4')
  const last = frames.length - 1
  const pos = Math.max(0, Math.min(index, last))
  const current = frames[pos] ?? null

  // Playback stops on the last stored day: running is derived, the timer ends with it.
  const running = playing && pos < last
  useEffect(() => {
    if (!running) return
    const id = window.setInterval(() => setIndex((i) => Math.min(last, i + 1)), 1000 / Number(speed))
    return () => window.clearInterval(id)
  }, [running, speed, last])

  const toggle = () => {
    if (running) {
      setPlaying(false)
      return
    }
    if (pos >= last) setIndex(0)
    setPlaying(true)
  }

  const bPaths = tableOf(baseline ?? undefined, 'price_paths')
  const chart = useMemo(() => {
    if (!sPaths) return null
    return sideBySide(bPaths ?? null, sPaths, product, [{ name: 'price_wavg', lo: 'price_wavg_lo', hi: 'price_wavg_hi' }])
  }, [sPaths, bPaths, product])

  if (!sPaths || frames.length === 0 || !chart || current === null) {
    return <p className={styles.muted}>Bu hisobda {unit.title.toLowerCase()} holatlar yo‘q.</p>
  }

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === ' ') {
      e.preventDefault()
      toggle()
    }
  }

  const descriptor = pairDescriptor(chart, 'price_wavg', {
    title: `${unit.title} narx yo‘li: bazaviy va ssenariy (oraliq — replikatsiyalar 2,5–97,5%)`,
    yLabel: 'Narx',
    lo: 'price_wavg_lo',
    hi: 'price_wavg_hi',
    // The date is in the transport above the chart; a label on the line would cover the axis name at the first frame.
    marker: { x: current, label: '' },
  })

  const activeShocks = startDate ? shocksActiveIn(shocks, startDate, current, freq) : []

  const diffTable = tableOf(compare ?? undefined, 'differences')
  const diffRow = diffTable ? rowAt(diffTable, current, product) : undefined

  return (
    <div className={styles.playback}>
      <div className={styles.transport} role="group" aria-label="Hisoblangan holatlarni ijro etish">
        <IconButton
          icon={running ? 'pause' : 'play'}
          label={running ? 'To‘xtatish' : 'Ijro etish'}
          onPress={toggle}
        />
        <IconButton icon="chevron-left" label={`Oldingi ${unit.one}`} size="sm" variant="tertiary" isDisabled={pos <= 0} onPress={() => setIndex(Math.max(0, pos - 1))} />
        <IconButton icon="chevron-right" label={`Keyingi ${unit.one}`} size="sm" variant="tertiary" isDisabled={pos >= last} onPress={() => setIndex(Math.min(last, pos + 1))} />
        <label className={styles.scrubber}>
          <span className={styles.visuallyHidden}>{unit.title} holat</span>
          <input
            type="range"
            min={0}
            max={last}
            step={1}
            value={pos}
            onChange={(e) => {
              setPlaying(false)
              setIndex(Number(e.target.value))
            }}
            onKeyDown={onKey}
            aria-valuetext={`${formatDate(current)}, ${pos + 1}-${unit.one} / ${frames.length}`}
          />
        </label>
        <output className={styles.frameLabel} aria-live="off">
          <strong>{formatDate(current)}</strong>
          <span>
            {pos + 1}/{frames.length}-{unit.one}
          </span>
        </output>
        <SegmentedControl
          label="Tezlik"
          options={SPEED_IDS.map((id) => ({ id, label: `${id} ${unit.one}/s` }))}
          value={speed}
          onChange={setSpeed}
          size="sm"
        />
      </div>

      <SimChart descriptor={descriptor} table={chart} height={360} />
      {diffTable && diffRow && (
        <p className={styles.diffLine}>
          {unit.on} ssenariy − bazaviy (juftlangan replikatsiyalar):{' '}
          <strong>{formatCell(numOf(diffTable, diffRow, 'diff_pct'), columnOf(diffTable, 'diff_pct'), 2)}</strong>
          {', replikatsiya oralig‘i '}
          {formatInterval(numOf(diffTable, diffRow, 'diff_pct_lo'), numOf(diffTable, diffRow, 'diff_pct_hi'), columnOf(diffTable, 'diff_pct'), 2)}
        </p>
      )}
      {activeShocks.length > 0 && (
        <p className={styles.shockLine}>
          <Icon name="flask" size={16} />
          Faol ssenariy zarbalari: {activeShocks.map((s) => TARGET_LABEL_UZ[s.target]).join(', ')}
        </p>
      )}
      <PriceChain scenario={scenario} baseline={baseline} period={current} product={product} />
    </div>
  )
}

/**
 * The price-propagation chain at one stored period (a day of the day table, or a week of the week table): baseline and
 * scenario side by side at every layer, each layer only when the result carries its column. One signal path in causal
 * order that lays itself out by its own width (a row of stages, or a column). Shared with the dashboard.
 */
export function PriceChain({
  scenario,
  baseline,
  period,
  product,
}: {
  scenario: AnalyticResult
  baseline: AnalyticResult | null
  period: string
  product: string | null
}) {
  return (
    <div className={styles.chainBox}>
      <ol className={styles.chain} aria-label={`Narx tarqalishi, ${formatDate(period)}`}>
        {STAGES.map((stage) => (
          <ChainStage key={stage.id} stage={stage} scenario={scenario} baseline={baseline} period={period} product={product} />
        ))}
      </ol>
    </div>
  )
}

function ChainStage({
  stage,
  scenario,
  baseline,
  period,
  product,
}: {
  stage: Stage
  scenario: AnalyticResult
  baseline: AnalyticResult | null
  period: string
  product: string | null
}) {
  const sTable = tableOf(scenario, stage.table)
  if (!sTable || !columnOf(sTable, stage.column)) return null
  const bTable = tableOf(baseline ?? undefined, stage.table)
  const col = columnOf(sTable, stage.column)
  const productScoped = stage.table !== 'factors'
  const sRow = rowAt(sTable, period, productScoped ? product : null)
  const bRow = bTable ? rowAt(bTable, period, productScoped ? product : null) : undefined
  const value = (t: ResultTable | undefined, r: unknown[] | undefined, c: string) => (t && r ? numOf(t, r, c) : null)
  return (
    <li className={styles.stage}>
      <span className={styles.stageHead}>
        <Icon name={stage.icon} size={20} />
        <span>{stage.title}</span>
      </span>
      <div className={styles.stageDetail}>
        <dl className={styles.stageValues}>
          {bTable && (
            <div>
              <dt>Bazaviy</dt>
              <dd>{formatCell(value(bTable, bRow, stage.column), col)}</dd>
            </div>
          )}
          <div>
            <dt>Ssenariy</dt>
            <dd>
              <strong>{formatCell(value(sTable, sRow, stage.column), col)}</strong>
            </dd>
          </div>
          {stage.lo && stage.hi && sRow && columnOf(sTable, stage.lo) && (
            <div>
              <dt>Oraliq</dt>
              <dd>{formatInterval(value(sTable, sRow, stage.lo), value(sTable, sRow, stage.hi), col)}</dd>
            </div>
          )}
          {stage.extra?.map((x) =>
            columnOf(sTable, x.column) && sRow ? (
              <div key={x.column}>
                <dt>{x.label}</dt>
                <dd>{formatCell(value(sTable, sRow, x.column), columnOf(sTable, x.column))}</dd>
              </div>
            ) : null,
          )}
        </dl>
        {stage.note && <span className={styles.stageNote}>{stage.note}</span>}
        {stage.id === 'price' && sRow && cellOf(sTable, sRow, 'price_p10') !== null && (
          <span className={styles.stageNote}>
            Agentlar 10–90%: {formatInterval(value(sTable, sRow, 'price_p10'), value(sTable, sRow, 'price_p90'), col)}
          </span>
        )}
      </div>
    </li>
  )
}


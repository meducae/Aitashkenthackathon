/**
 * Region 2, observed against expected price. The observed series is drawn as stored (each point opens its source
 * row). Expected is the explanation model's event-level change with its prediction interval, drawn against the
 * observed change over the same window; without a defensible model the API says why and nothing expected is drawn.
 */
import { useMemo, useState } from 'react'
import { Chart } from '../../charts/Chart'
import { Notice, Select } from '../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { buildMovementComparison, buildObservedSeries, type ObservedPoint } from './charts'
import type { ExplanationOut } from '../../api/generated/contracts'
import type { MarketEvent, ObservedExpected } from './contract.draft'
import { eventMarkers, factorLabel, movementOf } from './model'
import { ObservationLineage } from './ObservationLineage'
import { Region } from './parts'
import styles from './HypothesesPage.module.css'

const NO_FACTOR = '__none'

export function ObservedExpectedRegion({ event, oe, explanation }: { event: MarketEvent; oe: ObservedExpected; explanation: ExplanationOut | undefined }) {
  const [selected, setSelected] = useState<string | null>(null)
  const factors = useMemo(() => [...new Set(oe.factor_timeline.map((f) => f.factor))], [oe.factor_timeline])
  const [factor, setFactor] = useState<string>(NO_FACTOR)
  const observed: ObservedPoint[] = useMemo(() => oe.observed.map((p) => ({ date: p.date, value: p.value, observation_id: p.observation_id })), [oe.observed])
  const markers = useMemo(() => eventMarkers(oe), [oe])
  const factorLine = useMemo(() => {
    if (factor === NO_FACTOR) return null
    const points = oe.factor_timeline.filter((f) => f.factor === factor)
    if (!points.length) return null
    return { label: factorLabel(factor), unit: points[0].unit, points: points.map((p) => ({ date: p.date, value: p.value })) }
  }, [factor, oe.factor_timeline])
  const factorClass = factor === NO_FACTOR ? null : (oe.factor_timeline.find((f) => f.factor === factor)?.data_class ?? null)
  const movement = movementOf(oe, explanation)
  const datasetId = event.source_dataset_ids[0] ?? null
  const window = { start: event.observation_start, end: event.observation_end }
  const e = oe.expected
  return (
    <Region id="narx" no={2} title="Kuzatilgan va kutilgan narx">
      <p className={styles.inline}>
        <DataClassBadge value={oe.data_class} size="sm" />
        <span className={styles.muted}>
          {formatNumber(oe.observed.length)} ta kuzatuv · {oe.unit}
        </span>
      </p>
      {factors.length > 0 && (
        <Select
          label="Iqtisodiy omil (alohida o‘qda)"
          options={[{ id: NO_FACTOR, label: 'Ko‘rsatilmaydi' }, ...factors.map((f) => ({ id: f, label: factorLabel(f) }))]}
          selectedKey={factor}
          onSelectionChange={(k) => setFactor(String(k))}
        />
      )}
      {factorClass && (
        <p className={styles.inline}>
          <span className={styles.muted}>Omil manbasi:</span>
          <DataClassBadge value={factorClass} size="sm" />
        </p>
      )}
      <Chart
        height={factorLine ? 380 : 300}
        ariaLabel={`Kuzatilgan narx: ${formatNumber(observed.length)} ta nuqta, ${formatDate(event.observation_start)} – ${formatDate(event.observation_end)} hodisa oynasi. Nuqtani tanlab manba qatorini oching; qiymatlar quyidagi jadvalda.`}
        deps={[observed, markers, factorLine, window.start, window.end, oe.unit]}
        build={(theme, base) => buildObservedSeries({ observed, markers, window, unit: oe.unit, factor: factorLine }, theme, base)}
        events={{
          click: (params) => {
            const p = params as { seriesId?: string; dataIndex?: number }
            if (p.seriesId === 'observed' && typeof p.dataIndex === 'number') setSelected(observed[p.dataIndex]?.observation_id ?? null)
          },
        }}
      />
      <h3 className={styles.subhead}>Kutilgan o‘zgarish</h3>
      {e === null ? (
        <Notice tone="info" title="Kutilgan narx ko‘rsatilmaydi">
          {oe.expected_unavailable_reason_uz ?? 'Ishonchli model moslashtirilmagan.'}
        </Notice>
      ) : (
        <>
          {movement && (
            <Chart
              height={128}
              ariaLabel={`Kutilgan o‘zgarish ${formatPercent(movement.expected_pct, 1)}, ${formatNumber(movement.level * 100)} % bashorat oralig‘i ${formatPercent(movement.low_pct, 1)} dan ${formatPercent(movement.high_pct, 1)} gacha; kuzatilgan ${formatPercent(movement.observed_pct, 1)}; qoldiq ${formatPercent(movement.residual_pct, 1)}.`}
              deps={[movement]}
              build={(theme, base) => buildMovementComparison(movement, theme, base)}
            />
          )}
          <p className={styles.text}>
            {formatDate(e.base_date)} – {formatDate(e.end_date)}: kutilgan {formatPercent(e.expected_change_pct, 2)}
            {e.interval.ci_low != null && e.interval.ci_high != null && e.interval.level != null
              ? ` (${formatNumber(e.interval.level * 100)} % bashorat oralig‘i ${formatPercent(e.interval.ci_low, 2)} … ${formatPercent(e.interval.ci_high, 2)})`
              : ''}
            ; tushuntirilmagan qoldiq {formatPercent(e.residual_change_pct, 2)}
            {e.residual_z != null ? `, z = ${formatNumber(e.residual_z, 2)}` : ''}.
          </p>
          <p className={styles.note}>
            Model: {e.model.kind}
            {e.model.model_version ? ` ${e.model.model_version}` : ''}
            {e.model.fit_window ? ` · moslash oynasi ${formatDate(e.model.fit_window.start)} – ${formatDate(e.model.fit_window.end)}` : ''}. Qoldiq —
            mavjud omillar izohlamagan qism; u kelishuv yoki qonunbuzarlik isboti emas. Oraliq bashorat oralig‘i, hodisa ehtimoli emas.
          </p>
        </>
      )}
      <h3 className={styles.subhead}>Kuzatuv manbasi</h3>
      {selected && datasetId ? (
        <ObservationLineage datasetId={datasetId} observationIds={[selected]} selectedId={selected} caption="Tanlangan kuzatuv" />
      ) : (
        <p className={styles.muted}>Grafikdagi nuqtani tanlang: kuzatuvning fayli, qatori va sha256 shu yerda ochiladi.</p>
      )}
      <ObservedTable observed={observed} unit={oe.unit} selected={selected} onSelect={setSelected} />
    </Region>
  )
}

/** The same points as a table: the chart's accessible equivalent, and a keyboard path to each source row. */
function ObservedTable({ observed, unit, selected, onSelect }: { observed: readonly ObservedPoint[]; unit: string; selected: string | null; onSelect: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className={styles.muted}>Kuzatuvlar jadvali ({formatNumber(observed.length)})</summary>
      {open && (
        <div className={styles.frame} role="region" aria-label="Kuzatuvlar jadvali" tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Sana</th>
                <th scope="col" className={styles.num}>
                  Narx, {unit}
                </th>
                <th scope="col">Manba</th>
              </tr>
            </thead>
            <tbody>
              {observed.map((p) => (
                <tr key={`${p.date}:${p.observation_id ?? ''}`} data-selected={(p.observation_id !== null && p.observation_id === selected) || undefined}>
                  <th scope="row">{formatDate(p.date)}</th>
                  <td className={styles.num}>{formatNumber(p.value, 2)}</td>
                  <td>
                    {p.observation_id ? (
                      <button type="button" className={styles.chip} onClick={() => onSelect(p.observation_id as string)}>
                        Manba qatori
                      </button>
                    ) : (
                      <span className={styles.muted}>hisoblangan nuqta</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  )
}

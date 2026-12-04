/**
 * Market DNA of the terminal's selected unit and product (directive 11 §13, §15). It reads the terminal state keys
 * entity, product_key, dataset_id, price_type, origin and frame; a replay frame is the as-of date, so the panel shows
 * only what was known on that day (GET /market-dna/decision-history and GET /market-dna/parameters with as_of). The
 * dataset's class is checked against the terminal's origin before any request: observed data under the observed
 * origin, the synthetic sample under the synthetic one, simulations never.
 */
import { problemMessage } from '../../api/client'
import { Button, DemoBadge, Link, Notice, Skeleton } from '../../design-system/components'
import { Kpi, KpiStrip, Panel } from '../../design-system/layout'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { useTerminalState } from '../../workspace/terminal'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { isNotFound, useDecisionHistory, useObservationDatasets, useParameterSet } from './api'
import { classAllowed, unitHref } from './model'
import { ParameterIntervals } from './ParameterIntervals'
import styles from './DnaPage.module.css'

export default function MarketDnaPanel() {
  const [state, update] = useTerminalState()
  const datasetsQ = useObservationDatasets()
  const ds = datasetsQ.data?.find((d) => d.dataset_id === state.dataset_id)
  const synthetic = state.origin === 'synthetic'
  const allowed = ds !== undefined && !ds.demo && state.origin !== 'simulated' && classAllowed(ds.data_class, synthetic)
  const ready = Boolean(state.entity && state.product_key && ds && allowed)
  const base = ready
    ? {
        dataset_id: state.dataset_id as string,
        entity_id: state.entity as string,
        product_key: state.product_key as string,
        price_type: state.price_type,
        as_of: state.frame,
      }
    : null
  const historyQ = useDecisionHistory(base)
  const setQ = useParameterSet(base)
  const h = historyQ.data

  const title = 'Market DNA'
  if (!state.entity || !state.product_key || !state.dataset_id) {
    return (
      <Panel level="inspector" title={title}>
        <p className={styles.muted}>Birlik, mahsulot va maʼlumotlar to‘plamini tanlang.</p>
      </Panel>
    )
  }
  if (datasetsQ.isPending) {
    return (
      <Panel level="inspector" title={title}>
        <Skeleton shape="block" height="8rem" />
      </Panel>
    )
  }
  if (!ds) {
    return (
      <Panel level="inspector" title={title}>
        <p className={styles.muted}>«{state.dataset_id}» joriy snapshotda yo‘q.</p>
      </Panel>
    )
  }
  if (!allowed) {
    const sample = ds.data_class === 'synthetic_evaluation'
    return (
      <Panel level="inspector" title={title}>
        <Notice tone="warning" title={sample ? 'Sintetik namuna' : 'Bu yerda ko‘rsatilmaydi'}>
          {sample ? 'Bu to‘plam sintetik manba rejimida ko‘rsatiladi.' : 'Simulyatsiya va baholangan parametrlar o‘z bo‘limlarida.'}
          {sample && (
            <div>
              <Button size="sm" variant="secondary" onPress={() => update({ origin: 'synthetic' })}>
                Sintetik rejimga o‘tish
              </Button>
            </div>
          )}
        </Notice>
      </Panel>
    )
  }

  const profile = unitHref(state.entity, ds.dataset_id, state.product_key, synthetic)
  return (
    <Panel
      level="inspector"
      title={title}
      meta={state.frame ? `holat: ${formatDate(state.frame)}` : undefined}
      actions={<Link href={profile}>To‘liq profil</Link>}
    >
      <p className={styles.meta}>
        <DataClassBadge value={ds.data_class} />
        {ds.demo && <DemoBadge />}
        <SourceLink url={ds.source_url} />
      </p>
      {historyQ.isPending ? (
        <Skeleton shape="block" height="5rem" />
      ) : historyQ.isError ? (
        <p className={styles.muted}>Narx qarorlari yuklanmadi: {problemMessage(historyQ.error)}</p>
      ) : h ? (
        <>
          <p className={styles.cardTitle}>{h.entity_label}</p>
          <KpiStrip label="Narx qarorlari">
            <Kpi label="O‘zgarishlar" value={formatNumber(h.changes)} meta={`▲ ${formatNumber(h.ups)} · ▼ ${formatNumber(h.downs)}`} />
            <Kpi
              label="Oshish chastotasi"
              value={h.up_frequency == null ? null : formatPercent(h.up_frequency * 100, 1, false)}
              status={h.up_frequency == null ? 'unavailable' : 'ready'}
              unavailableText="—"
            />
            <Kpi
              label="Odatiy qadam"
              value={h.typical_step_pct == null ? null : formatPercent(h.typical_step_pct, 2, false)}
              status={h.typical_step_pct == null ? 'unavailable' : 'ready'}
              unavailableText="—"
            />
          </KpiStrip>
          {h.retrospective && (
            <p className={styles.muted}>Retrospektiv: {(h.retrospective_reasons_uz ?? []).join('; ')}</p>
          )}
        </>
      ) : null}
      {setQ.isPending ? (
        <Skeleton shape="block" height="6rem" />
      ) : setQ.isError ? (
        <p className={styles.muted}>
          {isNotFound(setQ.error)
            ? 'Bu holatga saqlangan DNK parametrlari yo‘q.'
            : `DNK parametrlari yuklanmadi: ${problemMessage(setQ.error)}`}
        </p>
      ) : setQ.data ? (
        <>
          <p className={styles.muted}>
            Parametrlar oynasi: {formatDate(setQ.data.window_start)} – {formatDate(setQ.data.window_end)}
          </p>
          <ParameterIntervals parameters={setQ.data.parameters} unit="elastiklik" title="Ta’sirchanlik (elastiklik)" zeroLine />
        </>
      ) : null}
    </Panel>
  )
}

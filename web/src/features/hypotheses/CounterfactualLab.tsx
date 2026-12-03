/**
 * Region 6, counterfactual laboratory (a drawer opened from the evidence inspector): "Bozor simulyatorida sinash" asks the engine for a scenario prefilled from the
 * event and the evaluation's estimates, shows which values are observed, estimated or assumed, and opens the
 * simulator's own editor so the analyst can change assumptions before anything runs (the server validates the spec).
 * Every output is labelled Simulyatsiya; a reproduced path shows plausibility under assumptions, never the cause.
 * The comparison is the server's: it loads each run's path, checks the run's spec against one issued for this event,
 * and measures each path against the observed event (the web computes none of it).
 */
import { useState } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import { Chart } from '../../charts/Chart'
import { Badge, Button, Drawer, Link, Notice } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { SimLabel } from '../simulator/parts'
import { ScenarioEditor } from '../simulator/ScenarioEditor'
import type { ScenarioSpecIn } from '../simulator/types'
import { useCounterfactualCompare, useCounterfactualSpec, useRegistry } from './api'
import { buildSimulatedPaths, type SimPath } from './charts'
import type { AssumptionOut, CounterfactualComparison, MatrixRow } from './contract.draft'
import { QueryBlock } from './parts'
import styles from './HypothesesPage.module.css'

const SOURCE_UZ: Record<AssumptionOut['source'], { label: string; tone: 'neutral' | 'info' | 'warning' }> = {
  observed: { label: 'Kuzatuvdan', tone: 'neutral' },
  estimated: { label: 'Baholangan', tone: 'info' },
  assumption: { label: 'Faraz', tone: 'warning' },
}

/**
 * The laboratory as a separate drawer opened from the evidence inspector: the simulation is kept apart from the
 * observed evidence, and everything inside is labelled Simulyatsiya.
 */
export function CounterfactualDrawer({ row, canRun }: { row: MatrixRow; canRun: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <div className={styles.actions}>
        <Button size="sm" variant="secondary" iconStart="flask" onPress={() => setOpen(true)} aria-haspopup="dialog">
          Kontrfaktual laboratoriya
        </Button>
      </div>
      <Drawer title="Kontrfaktual laboratoriya · simulyatsiya" isOpen={open} onOpenChange={setOpen} size="lg" icon={<Icon name="flask" />}>
        {open && <CounterfactualLab row={row} canRun={canRun} />}
      </Drawer>
    </>
  )
}

export function CounterfactualLab({ row, canRun }: { row: MatrixRow; canRun: boolean }) {
  const registry = useRegistry()
  return (
    <section id="simulyator" aria-label="Kontrfaktual laboratoriya" className={styles.form}>
      <SimLabel />
      <QueryBlock q={registry} label="Gipotezalar reyestri" height="4rem">
        {(defs) => {
          const def = defs.find((d) => d.hypothesis_id === row.hypothesis_id)
          const version = def?.versions.find((v) => v.version === row.hypothesis_version) ?? def?.versions[0]
          const mechanism = version?.counterfactual_mechanism ?? null
          if (!mechanism) {
            return (
              <p className={styles.text}>
                {row.hypothesis_id} · {row.title_uz}: simulyator bu mexanizmni takrorlay olmaydi (reyestrda kontrfaktual mexanizm
                belgilanmagan).
              </p>
            )
          }
          return <Lab key={row.evaluation_id} row={row} mechanism={mechanism} canRun={canRun} />
        }}
      </QueryBlock>
    </section>
  )
}

function Lab({ row, mechanism, canRun }: { row: MatrixRow; mechanism: string; canRun: boolean }) {
  const spec = useCounterfactualSpec()
  const [runIds, setRunIds] = useState<string[]>([])
  if (!spec.data) {
    return (
      <div className={styles.form}>
        <p className={styles.text}>
          {row.hypothesis_id} · {row.title_uz}: mexanizm <code className={styles.code}>{mechanism}</code>. Hodisa va baholash
          parametrlaridan stsenariy tayyorlanadi; ishga tushirishdan oldin farazlarni ko‘rib, o‘zgartirasiz.
        </p>
        {spec.error && (
          <Notice tone="critical" title="Stsenariy tayyorlanmadi">
            {problemMessage(spec.error)}
          </Notice>
        )}
        {canRun ? (
          <div className={styles.actions}>
            <Button size="sm" variant="secondary" iconStart="diagram" isLoading={spec.isPending} onPress={() => spec.mutate(row.evaluation_id)}>
              Bozor simulyatorida sinash
            </Button>
          </div>
        ) : (
          <p className={styles.muted}>Simulyatsiyani ishga tushirish uchun simulation.run huquqi kerak.</p>
        )}
      </div>
    )
  }
  const cf = spec.data
  return (
    <div className={styles.form}>
      <Notice tone="info" title="Kontrfaktual — farazlar ostidagi imkoniyat">
        {cf.identification_note_uz}
      </Notice>
      <h3 className={styles.subhead}>Stsenariy qiymatlari va ularning manbasi</h3>
      <div className={styles.frame} role="region" aria-label="Stsenariy farazlari" tabIndex={0}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Parametr</th>
              <th scope="col" className={styles.num}>
                Qiymat
              </th>
              <th scope="col">Manba</th>
              <th scope="col">Izoh</th>
            </tr>
          </thead>
          <tbody>
            {cf.assumptions.map((a) => (
              <tr key={a.path}>
                <th scope="row">
                  <code className={styles.code}>{a.path}</code>
                </th>
                <td className={styles.num}>{typeof a.value === 'number' ? formatNumber(a.value, 4) : String(a.value ?? '–')}</td>
                <td>
                  <Badge size="sm" tone={SOURCE_UZ[a.source].tone}>
                    {SOURCE_UZ[a.source].label}
                  </Badge>
                </td>
                <td>{a.note_uz}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ScenarioEditor initial={cf.spec as ScenarioSpecIn} onStarted={(id) => setRunIds((ids) => (ids.includes(id) ? ids : [...ids, id].slice(-MAX_RUNS)))} />
      {runIds.length > 0 && <Compare evaluationId={row.evaluation_id} runIds={runIds} />}
    </div>
  )
}

const MAX_RUNS = 12

/** The runs started here, each linked to the simulator, and the server's comparison with the observed event. */
function Compare({ evaluationId, runIds }: { evaluationId: string; runIds: readonly string[] }) {
  const compare = useCounterfactualCompare()
  const result = compare.data
  return (
    <>
      <h3 className={styles.subhead}>Ishga tushirilgan simulyatsiyalar</h3>
      <ul className={styles.plain}>
        {runIds.map((id) => (
          <li key={id} className={styles.text}>
            <Link href={`/simulyator/${encodeURIComponent(id)}`}>Simulyatsiya {id.slice(0, 8)}</Link>
          </li>
        ))}
      </ul>
      <div className={styles.actions}>
        <Button
          size="sm"
          variant="secondary"
          iconStart="pulse"
          isLoading={compare.isPending}
          onPress={() => compare.mutate({ evaluation_id: evaluationId, run_ids: [...runIds] as [string, ...string[]] })}
        >
          Kuzatilgan hodisa bilan taqqoslash
        </Button>
      </div>
      {compare.error && (
        <Notice tone={compare.error instanceof ApiProblem && compare.error.code === 'run_not_ready' ? 'info' : 'critical'} title="Taqqoslanmadi">
          {problemMessage(compare.error)}
        </Notice>
      )}
      {result && <Comparison result={result} />}
    </>
  )
}

function Comparison({ result }: { result: CounterfactualComparison }) {
  const paths: SimPath[] = result.paths.map((p) => ({
    id: p.run_id,
    label: p.role === 'baseline' ? 'Bazaviy' : p.mechanism,
    role: p.role,
    // The generated tuple type is loose ([unknown, unknown, ...]); the server sends (day, percent) number pairs.
    points: p.points.map((pt) => [Number(pt[0]), Number(pt[1])] as const),
    low: p.low,
    high: p.high,
  }))
  const bands = [...new Set(result.paths.map((p) => p.interval_label).filter((l): l is string => Boolean(l)))]
  return (
    <>
      <p className={styles.inline}>
        <DataClassBadge value={result.data_class} size="sm" />
        <span className={styles.muted}>{formatDateTime(result.created_at)}</span>
      </p>
      <Notice tone="info" title="Taqqoslash — sabab emas">
        {result.note_uz}
      </Notice>
      {result.identification_limited && (
        <Notice tone="warning" title="Mexanizmlarni ajratish cheklangan">
          Kuzatilgan yo‘l bir nechta mexanizmga bir xil darajada mos keladi; simulyatsiya ulardan birini tanlab bera olmaydi.
        </Notice>
      )}
      <Chart
        height={280}
        ariaLabel={`Simulyatsiya yo‘llari, 0-kundan foiz o‘zgarish: ${paths.map((p) => p.label).join(', ')}.`}
        deps={[result]}
        build={(theme, base) => buildSimulatedPaths(paths, theme, base)}
      />
      {bands.length > 0 && <p className={styles.note}>Soyali hudud: {bands.join('; ')} (simulyatsiya takrorlari oralig‘i, bashorat oralig‘i emas).</p>}
      <div className={styles.frame} role="region" aria-label="Mexanizmlarning kuzatilgan hodisaga mosligi" tabIndex={0}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Mexanizm</th>
              <th scope="col" className={styles.num}>
                RMSE, f.p.
              </th>
              <th scope="col" className={styles.num}>
                Yakuniy farq, f.p.
              </th>
              <th scope="col" className={styles.num}>
                Vaqt farqi, kun
              </th>
              <th scope="col">Tolerantlik</th>
            </tr>
          </thead>
          <tbody>
            {result.fits.map((f) => (
              <tr key={f.run_id}>
                <th scope="row">
                  <code className={styles.code}>{f.mechanism}</code>
                </th>
                <td className={styles.num}>{formatNumber(f.rmse_pp, 2)}</td>
                <td className={styles.num}>{formatNumber(f.end_change_diff_pp, 2)}</td>
                <td className={styles.num}>{f.timing_diff_days == null ? '–' : formatNumber(f.timing_diff_days)}</td>
                <td>{f.within_tolerance ? 'Ichida: kuzatilgan yo‘lga mos' : 'Tashqarida'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result.equivalent_groups.filter((g) => g.length > 1).map((g) => (
        <p key={g.join('+')} className={styles.note}>
          Kuzatilgan yo‘l bularni bir-biridan ajrata olmaydi: {g.join(', ')}.
        </p>
      ))}
    </>
  )
}

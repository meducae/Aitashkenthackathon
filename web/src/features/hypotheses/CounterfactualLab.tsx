/**
 * Region 6, counterfactual laboratory: "Bozor simulyatorida sinash" asks the engine for a scenario prefilled from the
 * event and the evaluation's estimates, shows which values are observed, estimated or assumed, and opens the
 * simulator's own editor so the analyst can change assumptions before anything runs (the server validates the spec).
 * Every output is labelled Simulyatsiya; a reproduced path shows plausibility under assumptions, never the cause.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Link, Notice } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { SimLabel } from '../simulator/parts'
import { ScenarioEditor } from '../simulator/ScenarioEditor'
import type { ScenarioSpecIn } from '../simulator/types'
import { useCounterfactualSpec, useRegistry } from './api'
import type { AssumptionOut, MatrixRow } from './contract.draft'
import { QueryBlock, Region } from './parts'
import styles from './HypothesesPage.module.css'

const SOURCE_UZ: Record<AssumptionOut['source'], { label: string; tone: 'neutral' | 'info' | 'warning' }> = {
  observed: { label: 'Kuzatuvdan', tone: 'neutral' },
  estimated: { label: 'Baholangan', tone: 'info' },
  assumption: { label: 'Faraz', tone: 'warning' },
}

export function CounterfactualLab({ row, canRun }: { row: MatrixRow | undefined; canRun: boolean }) {
  const registry = useRegistry()
  return (
    <Region id="simulyator" no={6} title="Kontrfaktual laboratoriya">
      <SimLabel />
      {!row ? (
        <p className={styles.muted}>Matritsadan gipotezani tanlang: uning mexanizmini bozor simulyatorida sinash mumkinmi, shu yerda ko‘rinadi.</p>
      ) : (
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
      )}
    </Region>
  )
}

function Lab({ row, mechanism, canRun }: { row: MatrixRow; mechanism: string; canRun: boolean }) {
  const spec = useCounterfactualSpec()
  const [runId, setRunId] = useState<string | null>(null)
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
      {runId ? (
        <Notice tone="success" title="Simulyatsiya navbatga qo‘yildi">
          Natija bazaviy yo‘l bilan birga simulyatorda ko‘rinadi:{' '}
          <Link href={`/simulyator/${encodeURIComponent(runId)}`}>simulyatsiyani ochish</Link>. Simulyatsiya natijasi kuzatilgan
          ma’lumot bilan aralashtirilmaydi.
        </Notice>
      ) : (
        <ScenarioEditor initial={cf.spec as ScenarioSpecIn} onStarted={setRunId} />
      )}
    </div>
  )
}

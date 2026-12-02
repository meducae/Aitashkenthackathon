/**
 * Sensitivity of the scenario effect to one assumption. Each value becomes a derived scenario (same spec, same seed,
 * one parameter changed, named "<scenario> [<parameter>=<value>]"), run with its own matched baseline. The table reads
 * each pair's final-period difference from the compare service, so every number traces to stored runs.
 */
import { useQueries } from '@tanstack/react-query'
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Button, Select, Table, TextField, type TableColumn } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { fetchCompare, simKeys, useCreateScenario, useStartRun } from './api'
import { factOf, isDone, pairRuns, parseVariant, RUN_STATUS_UZ, variantName, type ParamKey, type RunPair } from './model'
import { RunStatusBadge, SimLabel } from './parts'
import type { RunList, Scenario, ScenarioSpecIn } from './types'
import styles from './Simulator.module.css'


const PARAMS: { id: ParamKey; label: string; group: 'pricing' | 'demand' }[] = [
  { id: 'adjustment_speed', label: 'Moslashish tezligi λ', group: 'pricing' },
  { id: 'markup', label: 'Ustama', group: 'pricing' },
  { id: 'menu_cost_threshold_pct', label: 'Menyu xarajati chegarasi, %', group: 'pricing' },
  { id: 'asymmetry', label: 'Assimetriya', group: 'pricing' },
  { id: 'elasticity', label: 'Narx elastikligi ε', group: 'demand' },
]

/**
 * The scenario's stored spec with one parameter changed. The server stores the normalised spec, so pricing and demand
 * are present; if one is missing the variant is refused rather than filled with values the base run did not use.
 */
function withValue(scenario: Scenario, param: ParamKey, value: number): ScenarioSpecIn | null {
  const spec: ScenarioSpecIn = { ...structuredClone(scenario.spec), evaluation: scenario.evaluation ?? null }
  const group = PARAMS.find((p) => p.id === param)?.group
  if (group === 'pricing') {
    if (!spec.pricing) return null
    spec.pricing = { ...spec.pricing, [param]: value }
  } else {
    if (!spec.demand) return null
    spec.demand = { ...spec.demand, elasticity: value }
  }
  spec.name = variantName(scenario.name, param, value)
  return spec
}

interface Variant {
  scenario: Scenario
  param: string
  value: number
  pair: RunPair | null
}

export function SensitivityPanel({
  scenario,
  scenarios,
  runs,
  canRun,
}: {
  scenario: Scenario
  scenarios: readonly Scenario[]
  runs: readonly RunList[]
  canRun: boolean
}) {
  const [param, setParam] = useState<ParamKey>('adjustment_speed')
  const [valuesText, setValuesText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const create = useCreateScenario()
  const start = useStartRun()
  const pairs = pairRuns(runs)

  // Variants of exactly this scenario (the name it would produce), the newest per parameter value.
  const seen = new Set<string>()
  const variants: Variant[] = [...scenarios]
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
    .flatMap((s) => {
      const v = parseVariant(s.name)
      if (!v || !PARAMS.some((p) => p.id === v.param)) return []
      if (s.name !== variantName(scenario.name, v.param as ParamKey, v.value)) return []
      const key = `${v.param}=${v.value}`
      if (seen.has(key)) return []
      seen.add(key)
      return [{ scenario: s, param: v.param, value: v.value, pair: pairs.find((p) => p.scenario.scenario_id === s.id) ?? null }]
    })
    .sort((a, b) => a.param.localeCompare(b.param) || a.value - b.value)

  const compares = useQueries({
    queries: variants.map((v) => ({
      queryKey: simKeys.compare(v.pair?.baseline?.id ?? '', v.pair?.scenario.id ?? '', 'week'),
      enabled: v.pair !== null && v.pair.baseline !== null && isDone(v.pair),
      staleTime: Infinity,
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchCompare(v.pair!.baseline!.id, v.pair!.scenario.id, 'week', signal),
    })),
  })

  const launch = async () => {
    if (busy) return
    setError(null)
    const values = [...new Set(valuesText.split(',').map((x) => Number(x.trim())).filter((x) => Number.isFinite(x)))].slice(0, 4)
    if (!values.length) {
      setError('Kamida bitta son kiriting (vergul bilan, ko‘pi bilan 4 ta).')
      return
    }
    setBusy(true)
    const failed: number[] = []
    const messages: string[] = []
    for (const value of values) {
      try {
        const spec = withValue(scenario, param, value)
        if (!spec) {
          failed.push(value)
          messages.push(`${value}: asl ssenariyda bu parametr bloki saqlanmagan`)
          continue
        }
        const saved = await create.mutateAsync(spec)
        if (!saved.validation?.valid) {
          failed.push(value)
          messages.push(`${value}: ${(saved.validation?.issues ?? []).filter((i) => i.severity === 'error').map((i) => i.message_uz).join('; ')}`)
          continue
        }
        await start.mutateAsync(saved.id)
      } catch (e) {
        failed.push(value)
        messages.push(`${value}: ${problemMessage(e)}`)
      }
    }
    setBusy(false)
    // Values that did not start stay in the field so the analyst can correct and retry only those.
    setValuesText(failed.join(', '))
    setError(messages.length ? messages.join(' · ') : null)
  }

  const columns: TableColumn<{ v: Variant; i: number }>[] = [
    { id: 'param', header: 'Parametr', isRowHeader: true, cell: ({ v }) => PARAMS.find((p) => p.id === v.param)?.label ?? v.param },
    { id: 'value', header: 'Qiymat', numeric: true, cell: ({ v }) => formatNumber(v.value, 3) },
    { id: 'status', header: 'Hisob', cell: ({ v }) => (v.pair ? <RunStatusBadge status={v.pair.scenario.status} /> : RUN_STATUS_UZ.queued) },
    {
      id: 'diff',
      header: 'Oxirgi davr farqi (ssenariy − bazaviy)',
      numeric: true,
      cell: ({ i }) => {
        const f = factOf(compares[i]?.data, 'final_period_diff_pct')
        return typeof f?.value === 'number' ? `${formatNumber(f.value, 2)}%` : '–'
      },
    },
    { id: 'interval', header: 'Oraliq (server izohi)', cell: ({ i }) => factOf(compares[i]?.data, 'final_period_diff_pct')?.note ?? '–' },
  ]

  return (
    <div className={styles.stackLg}>
      <p className={styles.note}>
        Har bir qiymat — bitta parametri o‘zgartirilgan alohida ssenariy, xuddi shu urug‘ bilan va o‘z bazaviy hisobi bilan.
        Natija: shu farazga ssenariy ta’sirining sezgirligi. <SimLabel compact />
      </p>
      {canRun && (
        <div className={styles.inlineForm}>
          <Select label="Parametr" options={PARAMS.map((p) => ({ id: p.id, label: p.label }))} selectedKey={param} onSelectionChange={(k) => setParam(k as ParamKey)} />
          <TextField label="Qiymatlar" description="Vergul bilan, ko‘pi bilan 4 ta: 0.1, 0.5, 0.9" value={valuesText} onChange={setValuesText} />
          <Button variant="secondary" iconStart="sliders" isLoading={busy} isDisabled={busy} onPress={() => void launch()}>
            Sezgirlik hisoblarini boshlash
          </Button>
          {error && <p className={styles.formError} role="alert">{error}</p>}
        </div>
      )}
      {variants.length === 0 ? (
        <p className={styles.muted}>Bu ssenariy uchun sezgirlik hisoblari hali yo‘q.</p>
      ) : (
        <Table
          caption="Sezgirlik: parametr qiymati bo‘yicha ssenariy ta’siri (simulyatsiya)"
          columns={columns}
          rows={variants.map((v, i) => ({ v, i }))}
          getRowId={({ v }) => v.scenario.id}
        />
      )}
    </div>
  )
}

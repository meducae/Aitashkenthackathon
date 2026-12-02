/** The analyst's runs (scenario with its matched baseline), newest first, with status, seed, horizon and size. */
import { motion } from 'motion/react'
import { useState } from 'react'
import { Badge, Button, Switch } from '../../design-system/components'
import { motionS } from '../../design-system/motion'
import { formatDateTime, formatNumber } from '../../lib/format'
import {
  calibratedSetIds,
  isEvaluationRun,
  pairRuns,
  parameterSetOf,
  progressOf,
  scenarioName,
  type RunPair,
} from './model'
import { RunStatusBadge } from './parts'
import type { CalibrationRun, RunList as Run, Scenario } from './types'
import styles from './Simulator.module.css'

export interface RunListProps {
  runs: readonly Run[]
  scenarios: readonly Scenario[] | undefined
  calibrations: readonly CalibrationRun[]
  selectedId: string | null
  onSelect: (scenarioRunId: string) => void
  onCancel?: (runId: string) => void
  cancelling?: boolean
}

export function RunList({ runs, scenarios, calibrations, selectedId, onSelect, onCancel, cancelling }: RunListProps) {
  const [withEvaluation, setWithEvaluation] = useState(false)
  const calibrated = calibratedSetIds(calibrations)
  const pairs = pairRuns(runs).filter((p) => withEvaluation || !isEvaluationRun(p.scenario) || p.scenario.id === selectedId)
  const hidden = pairRuns(runs).filter((p) => isEvaluationRun(p.scenario)).length

  return (
    <div className={styles.runList}>
      {pairs.length === 0 ? (
        <p className={styles.muted}>Hali hisob yo‘q.</p>
      ) : (
        <ul className={styles.runItems} aria-label="Simulyatsiya hisoblari">
          {pairs.map((pair) => (
            <motion.li key={pair.scenario.id} layout="position" transition={{ duration: motionS('layout') }}>
              <RunItem
                pair={pair}
                name={scenarioName(scenarios, pair.scenario)}
                calibrated={calibrated.has(parameterSetOf(pair.scenario) ?? '')}
                selected={pair.scenario.id === selectedId}
                onSelect={() => onSelect(pair.scenario.id)}
                onCancel={onCancel ? () => onCancel(pair.scenario.id) : undefined}
                cancelling={cancelling}
              />
            </motion.li>
          ))}
        </ul>
      )}
      {hidden > 0 && (
        <Switch isSelected={withEvaluation} onChange={setWithEvaluation}>
          Detektor baholash hisoblari ({formatNumber(hidden)})
        </Switch>
      )}
    </div>
  )
}

function RunItem({
  pair,
  name,
  calibrated,
  selected,
  onSelect,
  onCancel,
  cancelling,
}: {
  pair: RunPair
  name: string
  calibrated: boolean
  selected: boolean
  onSelect: () => void
  onCancel?: () => void
  cancelling?: boolean
}) {
  const run = pair.scenario
  const active = run.status === 'queued' || run.status === 'running'
  const fraction = progressOf(run)
  return (
    <div className={styles.runItem} data-selected={selected || undefined}>
      <button type="button" className={styles.runButton} onClick={onSelect} aria-current={selected ? 'true' : undefined}>
        <span className={styles.runName}>{name}</span>
        <span className={styles.runMeta}>
          <RunStatusBadge status={run.status} />
          {calibrated ? (
            <Badge tone="neutral" icon="graph" size="sm">
              Kalibrlangan to‘plam
            </Badge>
          ) : (
            <Badge tone="neutral" icon="question" size="sm">
              Boshlang‘ich farazlar
            </Badge>
          )}
          {isEvaluationRun(run) && (
            <Badge tone="neutral" icon="target" size="sm">
              Baholash
            </Badge>
          )}
        </span>
        <span className={styles.runFacts}>
          <span>urug‘ {run.seed}</span>
          <span>{formatNumber(run.horizon_days)} kun</span>
          <span>{formatNumber(run.n_agents)} agent</span>
          <span>{formatNumber(run.replicates)} replikatsiya</span>
          {pair.baseline === null && <span>bazaviysiz</span>}
        </span>
        <span className={styles.runTime}>{formatDateTime(run.created_at)}</span>
      </button>
      {active && (
        <div className={styles.runProgress}>
          <progress
            max={1}
            value={fraction ?? undefined}
            aria-label={`${name}: hisoblanmoqda`}
            className={styles.progress}
          />
          {onCancel && (
            <Button size="sm" variant="tertiary" onPress={onCancel} isLoading={cancelling}>
              Bekor qilish
            </Button>
          )}
        </div>
      )}
      {run.status === 'failed' && run.error && (
        <p className={styles.runError} role="note">
          Xato: {String((run.error as Record<string, unknown>).reason ?? (run.error as Record<string, unknown>).message ?? 'noma’lum')}
        </p>
      )}
    </div>
  )
}

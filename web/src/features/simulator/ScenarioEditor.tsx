/**
 * Scenario editor (ScenarioSpecV1). Every input names its unit; the server validates the spec (units, channels, ranges,
 * double counting) when it is saved and returns the report shown below the form, with the causal graph and the list of
 * values that are assumptions. A scenario with any error is never run. Running starts the scenario and its matched
 * baseline (same seed, common random numbers).
 */
import { parseDate } from '@internationalized/date'
import { useEffect, useState, type FormEvent } from 'react'
import { problemMessage } from '../../api/client'
import {
  Badge,
  Button,
  DateField,
  Disclosure,
  IconButton,
  Notice,
  NumberField,
  Select,
  TextField,
} from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { useCreateScenario, useStartRun } from './api'
import {
  CHANNEL_LABEL_UZ,
  newShock,
  SHOCK_OPTIONS,
  STRATEGY_UZ,
  TARGET_LABEL_UZ,
  UNIT_LABEL_UZ,
} from './model'
import type { Scenario, ScenarioSpecIn, ShockSpec, ShockTarget, ValidationReport } from './types'
import styles from './Simulator.module.css'

/** Where the editor stands with the server: checking or starting a request, rejected, or ready to run. */
export type EditorPhase = 'editing' | 'checking' | 'invalid' | 'ready' | 'starting'

export interface ScenarioEditorProps {
  initial: ScenarioSpecIn
  onStarted: (scenarioRunId: string) => void
  /** the current draft after every change, for a host that keeps it when the editor closes */
  onDraft?: (spec: ScenarioSpecIn) => void
  /** the phase whenever it changes (the simulation guide follows it) */
  onPhase?: (phase: EditorPhase) => void
}

const TARGETS = Object.keys(TARGET_LABEL_UZ) as ShockTarget[]
const STRATEGIES = Object.keys(STRATEGY_UZ)

function toCalendar(value: string) {
  try {
    return parseDate(value)
  } catch {
    return null
  }
}

const num = (v: number, fallback: number) => (Number.isFinite(v) ? v : fallback)

export function ScenarioEditor({ initial, onStarted, onDraft, onPhase }: ScenarioEditorProps) {
  const [spec, setSpec] = useState<ScenarioSpecIn>(initial)
  useEffect(() => {
    onDraft?.(spec)
  }, [spec, onDraft])
  const [newTarget, setNewTarget] = useState<ShockTarget>('usd_uzs')
  const [saved, setSaved] = useState<Scenario | null>(null)
  const [queued, setQueued] = useState(false)
  const create = useCreateScenario()
  const start = useStartRun()
  const phase: EditorPhase = create.isPending
    ? 'checking'
    : start.isPending
      ? 'starting'
      : saved?.validation
        ? saved.validation.valid
          ? 'ready'
          : 'invalid'
        : 'editing'
  useEffect(() => {
    onPhase?.(phase)
    // Closed or replaced, the editor leaves nothing to check or warn about.
    return () => onPhase?.('editing')
  }, [phase, onPhase])

  const update = (change: Partial<ScenarioSpecIn>) => {
    setSpec((s) => ({ ...s, ...change }))
    setSaved(null)
    setQueued(false)
  }
  const population = spec.population
  const pricing = spec.pricing ?? { rule: 'partial_adjustment' as const, adjustment_speed: 0.3, menu_cost_threshold_pct: 1, asymmetry: 1, markup: 0.12 }
  const demand = spec.demand ?? { model: 'constant_elasticity' as const, elasticity: -0.3 }
  const shocks = spec.shocks ?? []
  const regions = spec.regions ?? []

  const setShock = (i: number, change: Partial<ShockSpec>) =>
    update({ shocks: shocks.map((s, j) => (j === i ? { ...s, ...change } : s)) })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    create.mutate(spec, { onSuccess: (s) => setSaved(s) })
  }

  return (
    <form className={styles.editor} onSubmit={submit} aria-label="Ssenariy muharriri">
      <TextField label="Ssenariy nomi" value={spec.name} onChange={(name) => update({ name })} isRequired minLength={3} maxLength={160} />
      <div className={styles.fieldRow}>
        <TextField
          label="Mahsulot kalitlari"
          description="Vergul bilan, masalan: shakar"
          value={spec.products.join(', ')}
          onChange={(v) => update({ products: v.split(',').map((p) => p.trim()).filter(Boolean) })}
          isRequired
        />
        <NumberField
          label="Virtual hududlar"
          value={Math.max(regions.length, 1)}
          minValue={1}
          maxValue={14}
          onChange={(n) => update({ regions: Array.from({ length: num(n, 1) }, (_, i) => `virtual_${i + 1}`) })}
        />
      </div>
      <div className={styles.fieldRow}>
        <DateField label="Boshlanish sanasi" value={toCalendar(spec.start_date)} onChange={(v) => v && update({ start_date: v.toString() })} />
        <NumberField label="Gorizont" unit="kun" value={spec.horizon_days} minValue={7} maxValue={1095} onChange={(v) => update({ horizon_days: num(v, 7) })} />
      </div>
      <div className={styles.fieldRow}>
        <NumberField label="Urug‘ (seed)" value={spec.seed} minValue={0} formatOptions={{ useGrouping: false }} onChange={(v) => update({ seed: num(v, 0) })} />
        <NumberField label="Replikatsiyalar" description="Oraliqlar uchun Monte Karlo" value={spec.replicates} minValue={1} maxValue={500} onChange={(v) => update({ replicates: num(v, 1) })} />
      </div>

      <Disclosure title="Agentlar populyatsiyasi" headingLevel={3}>
        <div className={styles.stack}>
          <div className={styles.fieldRow}>
            <NumberField label="Egalar" value={population.owners} minValue={1} maxValue={2000} onChange={(v) => update({ population: { ...population, owners: num(v, 1) } })} />
            <TextField
              label="Filiallar taqsimoti"
              description="Har bir egaga filiallar, masalan 1, 1, 2, 3"
              value={(population.branches_per_owner ?? [1]).join(', ')}
              onChange={(v) => {
                const list = v.split(',').map((x) => Number(x.trim())).filter((x) => Number.isInteger(x) && x > 0)
                update({ population: { ...population, branches_per_owner: list.length ? list : [1] } })
              }}
            />
          </div>
          <fieldset className={styles.fieldset}>
            <legend>Strategiyalar ulushi</legend>
            <div className={styles.fieldGrid}>
              {STRATEGIES.map((name) => (
                <NumberField
                  key={name}
                  label={STRATEGY_UZ[name]}
                  value={population.strategy_mix?.[name] ?? 0}
                  minValue={0}
                  maxValue={1}
                  step={0.05}
                  onChange={(v) => {
                    const mix = { ...(population.strategy_mix ?? {}) }
                    if (num(v, 0) > 0) mix[name] = v
                    else delete mix[name]
                    update({ population: { ...population, strategy_mix: mix } })
                  }}
                />
              ))}
            </div>
            <p className={styles.note}>Server ulushlarni jamiga bo‘ladi; strategiyalar ssenariy farazi.</p>
          </fieldset>
        </div>
      </Disclosure>

      <Disclosure title="Narx siyosati va talab (farazlar)" headingLevel={3}>
        <div className={styles.fieldGrid}>
          <NumberField label="Moslashish tezligi λ" value={pricing.adjustment_speed} minValue={0.01} maxValue={1} step={0.05} onChange={(v) => update({ pricing: { ...pricing, adjustment_speed: num(v, 0.3) } })} />
          <NumberField label="Menyu xarajati chegarasi" unit="%" value={pricing.menu_cost_threshold_pct} minValue={0} maxValue={20} step={0.5} onChange={(v) => update({ pricing: { ...pricing, menu_cost_threshold_pct: num(v, 0) } })} />
          <NumberField label="Assimetriya" unit="×" value={pricing.asymmetry} minValue={0.2} maxValue={5} step={0.1} onChange={(v) => update({ pricing: { ...pricing, asymmetry: num(v, 1) } })} />
          <NumberField label="Ustama" unit="ulush" value={pricing.markup} minValue={0} maxValue={2} step={0.01} onChange={(v) => update({ pricing: { ...pricing, markup: num(v, 0) } })} />
          <Select
            label="Talab modeli"
            options={[
              { id: 'constant_elasticity', label: 'Doimiy elastiklik' },
              { id: 'logit', label: 'Logit tanlov' },
            ]}
            selectedKey={demand.model ?? 'constant_elasticity'}
            onSelectionChange={(k) => update({ demand: { ...demand, model: k as 'constant_elasticity' | 'logit' } })}
          />
          <NumberField label="Narx elastikligi ε" value={demand.elasticity ?? -0.3} minValue={-5} maxValue={0} step={0.05} onChange={(v) => update({ demand: { ...demand, elasticity: num(v, -0.3) } })} />
        </div>
      </Disclosure>

      <fieldset className={styles.fieldset}>
        <legend>Iqtisodiy zarbalar</legend>
        {shocks.length === 0 && <p className={styles.note}>Zarbasiz ssenariy bazaviy yo‘lni takrorlaydi.</p>}
        <ol className={styles.shocks}>
          {shocks.map((s, i) => {
            const o = SHOCK_OPTIONS[s.target]
            return (
              <li key={i} className={styles.shock}>
                <div className={styles.shockHead}>
                  <strong>{TARGET_LABEL_UZ[s.target]}</strong>
                  <IconButton icon="close" label={`${TARGET_LABEL_UZ[s.target]} zarbasini olib tashlash`} size="sm" variant="tertiary" onPress={() => update({ shocks: shocks.filter((_, j) => j !== i) })} />
                </div>
                <div className={styles.fieldGrid}>
                  <Select
                    label="Birlik"
                    options={o.units.map((u) => ({ id: u, label: UNIT_LABEL_UZ[u] }))}
                    selectedKey={s.unit}
                    onSelectionChange={(k) => setShock(i, { unit: k as ShockSpec['unit'] })}
                  />
                  <NumberField label="Qiymat" value={s.value ?? Number.NaN} onChange={(v) => setShock(i, { value: Number.isFinite(v) ? v : null })} isRequired />
                  <NumberField label="Boshlanish kuni" value={s.start_day} minValue={0} onChange={(v) => setShock(i, { start_day: num(v, 0) })} />
                  <NumberField
                    label="Tugash kuni"
                    description="Bo‘sh: gorizont oxirigacha"
                    value={s.end_day ?? Number.NaN}
                    minValue={0}
                    onChange={(v) => setShock(i, { end_day: Number.isFinite(v) ? v : null })}
                  />
                  <Select
                    label="Kanal"
                    options={o.channels.map((c) => ({ id: c, label: CHANNEL_LABEL_UZ[c] }))}
                    selectedKey={s.channel ?? o.channels[0]}
                    onSelectionChange={(k) => setShock(i, { channel: k as ShockSpec['channel'] })}
                  />
                </div>
              </li>
            )
          })}
        </ol>
        <div className={styles.inline}>
          <Select
            label="Yangi zarba"
            options={TARGETS.map((t) => ({ id: t, label: TARGET_LABEL_UZ[t] }))}
            selectedKey={newTarget}
            onSelectionChange={(k) => setNewTarget(k as ShockTarget)}
          />
          <Button
            variant="secondary"
            iconStart="plus"
            onPress={() => update({ shocks: [...shocks, newShock(newTarget, Math.min(30, spec.horizon_days - 1), spec.products)] })}
          >
            Qo‘shish
          </Button>
        </div>
      </fieldset>

      {spec.evaluation && <p className={styles.note}>Baholash mexanizmlari (aksiyalar, kuzatuv modeli) asl ssenariydan saqlanadi.</p>}

      <div className={styles.actions}>
        <Button type="submit" variant="secondary" iconStart="check-circle" isLoading={create.isPending}>
          Tekshirish va saqlash
        </Button>
        {saved?.validation?.valid && (
          <Button
            variant="primary"
            iconStart="play"
            isLoading={start.isPending}
            onPress={() =>
              start.mutate(saved.id, {
                onSuccess: ({ runs }) => {
                  const scenarioRun = runs.find((r) => r.role === 'scenario')
                  if (scenarioRun) onStarted(scenarioRun.id)
                  else setQueued(true)
                },
              })
            }
          >
            Ishga tushirish
          </Button>
        )}
      </div>
      {create.isError && <p className={styles.formError} role="alert">{problemMessage(create.error)}</p>}
      {start.isError && <p className={styles.formError} role="alert">{problemMessage(start.error)}</p>}
      {queued && (
        <p className={styles.note} role="status">
          Hisob navbatga qo‘yildi; u “Hisoblar” ro‘yxatida paydo bo‘lgach tanlang.
        </p>
      )}
      {saved?.validation && <ValidationView report={saved.validation} />}
    </form>
  )
}

export function ValidationView({ report }: { report: ValidationReport }) {
  const errors = report.issues.filter((i) => i.severity === 'error')
  const warnings = report.issues.filter((i) => i.severity === 'warning')
  return (
    <div className={styles.stack} aria-live="polite">
      {report.valid ? (
        <Notice tone="success" live="off" title="Ssenariy tekshiruvdan o‘tdi">
          Birliklar, kanallar va oraliqlar to‘g‘ri; har bir omil modelga bir marta kiradi.
        </Notice>
      ) : (
        <Notice tone="critical" live="off" title={`Tekshiruvdan o‘tmadi: ${formatNumber(errors.length)} xato`}>
          <ul className={styles.issues}>
            {errors.map((i) => (
              <li key={`${i.path}:${i.code}`}>
                <span className={styles.mono}>{i.path}</span> {i.message_uz}
              </li>
            ))}
          </ul>
        </Notice>
      )}
      {warnings.length > 0 && (
        <ul className={styles.issues}>
          {warnings.map((i) => (
            <li key={`${i.path}:${i.code}`}>
              <Badge tone="warning" icon="warning" size="sm">
                Ogohlantirish
              </Badge>{' '}
              <span className={styles.mono}>{i.path}</span> {i.message_uz}
            </li>
          ))}
        </ul>
      )}
      <details className={styles.details}>
        <summary>Sabab-oqibat grafi</summary>
        <ul className={styles.assumptions}>
          {Object.entries(report.causal_graph).map(([factor, channels]) => (
            <li key={factor}>
              <span>{TARGET_LABEL_UZ[factor as ShockTarget] ?? factor}</span>
              <span className={styles.mono}>{channels.join('; ')}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  )
}

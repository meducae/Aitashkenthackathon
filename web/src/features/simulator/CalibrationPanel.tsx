/**
 * Calibration behind a run: the observed targets with their source datasets and data classes, the estimates with their
 * check against the independent validation window, and the parameter registry with each value's identifiability.
 * Observed data enters the simulation only here, as targets (class estimated_parameters for the outputs).
 */
import { Badge, Notice, Table, type TableColumn } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import {
  calibrationEstimates,
  calibrationTargets,
  IDENTIFIABILITY_UZ,
  parameterLabel,
  targetLabel,
  type CalibrationEstimate,
  type CalibrationTarget,
} from './model'
import type { CalibrationRun, ParameterSet } from './types'
import styles from './Simulator.module.css'

export function CalibrationPanel({
  calibration,
  parameters,
  runParameterSetId,
}: {
  calibration: CalibrationRun | null
  parameters: ParameterSet | undefined
  runParameterSetId: string | null
}) {
  if (!calibration) {
    return (
      <Notice tone="info" live="off" title="Bu hisob kalibrlanmagan to‘plam bilan hisoblangan">
        Barcha parametrlar ssenariy farazlari (ro‘yxatning boshlang‘ich qiymatlari). Kalibrlash kuzatilgan maqsadlardan
        (SIAT, uzex.uz, CBU, narxtahlil) parametrlar to‘plamini baholaydi; uni simulation.run ruxsati bor foydalanuvchi
        ishga tushiradi.
      </Notice>
    )
  }
  return (
    <div className={styles.stackLg}>
      <p className={styles.meta}>
        <DataClassBadge value="estimated_parameters" size="sm" />
        <span>Kalibrlash {formatDate(String(calibration.created_at))}</span>
        <span>usul: {calibration.method}</span>
        {typeof (calibration.results as { activated?: unknown }).activated === 'boolean' && (
          <span>{(calibration.results as { activated: boolean }).activated ? 'faol to‘plam qilingan' : 'faollashtirilmagan'}</span>
        )}
        {runParameterSetId && <span>to‘plam {runParameterSetId.slice(0, 8)}</span>}
      </p>
      <ActivationRefused calibration={calibration} />
      <CalibrationTargets targets={calibrationTargets(calibration)} caption="Kalibrlash maqsadlari: kuzatilgan manba bilan" />
      <CalibrationTargets targets={calibrationTargets(calibration, 'validation')} caption="Mustaqil tekshiruv oynasi maqsadlari" />
      <CalibrationEstimates estimates={calibrationEstimates(calibration)} />
      {parameters && parameters.id === runParameterSetId && <ParameterTable parameters={parameters} />}
      {((calibration.results as { notes_uz?: string[] }).notes_uz ?? []).map((n) => (
        <p key={n} className={styles.note}>
          {n}
        </p>
      ))}
    </div>
  )
}

/** activate=true refused because an estimate could not be validated (results.activation_refused, 9d001e8). */
function ActivationRefused({ calibration }: { calibration: CalibrationRun }) {
  const refused = (calibration.results as { activation_refused?: { parameters?: string[]; reason_uz?: string } | null }).activation_refused
  if (!refused) return null
  return (
    <Notice tone="warning" live="off" title="Parametrlar to‘plami faollashtirilmadi">
      {refused.reason_uz ?? ''}
      {refused.parameters?.length ? ` (${refused.parameters.map(parameterLabel).join(', ')})` : ''}
    </Notice>
  )
}

/** Compact form for the dashboard: one line per observed target with its status, source, data class and window. */
export function CalibrationTargetList({ targets, label }: { targets: CalibrationTarget[]; label: string }) {
  return (
    <ul className={styles.targetList} aria-label={label}>
      {targets.map((t) => (
        <li key={t.name}>
          <span className={styles.targetName}>{targetLabel(t.name)}</span>
          {t.status === 'ok' ? (
            <Badge tone="success" icon="check-circle" size="sm">
              Yetarli
            </Badge>
          ) : (
            <Badge tone="neutral" icon="info" size="sm">
              Yetarli emas
            </Badge>
          )}
          <span className={styles.sourceCell}>
            <span className={styles.mono}>{t.dataset_ids.join(', ') || '–'}</span>
            {t.data_classes.map((c) => (
              <DataClassBadge key={c} value={c} size="sm" />
            ))}
          </span>
          {t.window && (
            <span className={styles.muted}>
              {formatDate(t.window.start)} – {formatDate(t.window.end)}
            </span>
          )}
          {t.status !== 'ok' && t.reason && <span className={styles.muted}>{t.reason}</span>}
        </li>
      ))}
    </ul>
  )
}

/** Observed targets of a calibration, each with its source datasets, data classes and window. */
export function CalibrationTargets({
  targets,
  caption,
  layout = 'auto',
}: {
  targets: CalibrationTarget[]
  caption: string
  layout?: 'auto' | 'stacked'
}) {
  const columns: TableColumn<CalibrationTarget>[] = [
    { id: 'name', header: 'Maqsad', isRowHeader: true, cell: (t) => targetLabel(t.name) },
    {
      id: 'status',
      header: 'Holat',
      cell: (t) =>
        t.status === 'ok' ? (
          <Badge tone="success" icon="check-circle" size="sm">
            Yetarli
          </Badge>
        ) : (
          <span className={styles.sourceCell}>
            <Badge tone="neutral" icon="info" size="sm">
              Yetarli emas
            </Badge>
            {t.reason && <span className={styles.muted}>{t.reason}</span>}
          </span>
        ),
    },
    {
      id: 'value',
      header: 'Qiymat ± SE',
      numeric: true,
      cell: (t) => (t.value === null ? '–' : `${formatNumber(t.value, 4)}${t.se !== null ? ` ± ${formatNumber(t.se, 4)}` : ''}`),
    },
    { id: 'n', header: 'n', numeric: true, cell: (t) => formatNumber(t.n) },
    { id: 'window', header: 'Oyna', cell: (t) => (t.window ? `${formatDate(t.window.start)} – ${formatDate(t.window.end)}` : '–') },
    {
      id: 'source',
      header: 'Kuzatilgan manba',
      cell: (t) =>
        t.dataset_ids.length === 0 ? (
          <span className={styles.muted}>–</span>
        ) : (
          <span className={styles.sourceCell}>
            <span>{t.dataset_ids.join(', ')}</span>
            {t.data_classes.map((c) => (
              <DataClassBadge key={c} value={c} size="sm" />
            ))}
          </span>
        ),
    },
  ]
  return <Table caption={caption} columns={columns} rows={targets} getRowId={(t) => t.name} layout={layout} />
}

/** Estimated parameters with their check on the independent validation window ("Mos emas" is shown, never hidden). */
export function CalibrationEstimates({ estimates, layout = 'auto' }: { estimates: CalibrationEstimate[]; layout?: 'auto' | 'stacked' }) {
  if (!estimates.length) return null
  const columns: TableColumn<CalibrationEstimate>[] = [
    {
      id: 'parameter',
      header: 'Parametr',
      isRowHeader: true,
      cell: (e) => (
        <span className={styles.sourceCell}>
          <span>{parameterLabel(e.parameter)}</span>
          <span className={styles.mono}>{e.parameter}</span>
        </span>
      ),
    },
    {
      id: 'target',
      header: 'Maqsad',
      cell: (e) => (e.as_of ? `${targetLabel(e.target)}, ${formatDate(e.as_of)}` : targetLabel(e.target)),
    },
    { id: 'estimate', header: 'Baho', numeric: true, cell: (e) => (e.estimate === null ? '–' : formatNumber(e.estimate, 3)) },
    { id: 'z', header: 'z (tekshiruv)', numeric: true, cell: (e) => (e.z === null ? '–' : formatNumber(e.z, 2)) },
    {
      id: 'consistent',
      header: 'Tekshiruv oynasi',
      cell: (e) =>
        e.rejected?.length ? (
          <span className={styles.sourceCell}>
            <Badge tone="warning" icon="warning" size="sm">
              Rad etildi
            </Badge>
            <span className={styles.muted}>{e.rejected.join('; ')}</span>
          </span>
        ) : e.consistent === null ? (
          <span className={styles.muted}>tekshirilmaydi</span>
        ) : e.consistent ? (
          <Badge tone="success" icon="check" size="sm">
            Mos
          </Badge>
        ) : (
          <Badge tone="warning" icon="warning" size="sm">
            Mos emas
          </Badge>
        ),
    },
  ]
  return (
    <Table
      caption="Baholar va mustaqil tekshiruv"
      columns={columns}
      rows={estimates}
      getRowId={(e) => `${e.target}:${e.parameter}`}
      layout={layout}
    />
  )
}

type ParamRecord = {
  name: string
  value: number
  unit: string
  identifiability: string
  source: string
  uncertainty?: Record<string, number> | null
  /** calibrated values: the check on the independent window (session/simulation 516ad0f adds label_uz, the interval,
   * the detectable difference and their unit, which is the target's unit, not the parameter's) */
  validation?: {
    status: string
    label_uz?: string | null
    z?: number | null
    reason?: string | null
    validation_interval?: [number, number] | null
    detectable_difference?: number | null
    unit?: string | null
  } | null
  /** where the value came from in this set (session/simulation 61dd2f5): re-estimated here, inherited from the active
   * set (with the server's reason) or the registry default */
  origin?: { status: string; label_uz: string; source?: string | null; reason_uz?: string | null } | null
}

/** record.validation.status when the server sends no label_uz (before 516ad0f); otherwise its label is shown as given. */
const VALIDATION_UZ: Record<string, string> = {
  passed: 'O‘tdi (|z| ≤ 2)',
  passed_low_power: 'Tasdiqlandi (kuchsiz test)',
  validation_insufficient: 'Tekshiruv uchun ma’lumot yetarli emas: faollashtirilmaydi',
  not_tested: 'Tekshiruv belgilanmagan',
}

/** The check's interval and detectable difference, in the target's unit (not the parameter's), or null. */
function validationScale(v: NonNullable<ParamRecord['validation']>): string | null {
  const unit = v.unit ? ` ${v.unit}` : ''
  const parts: string[] = []
  const iv = v.validation_interval
  if (Array.isArray(iv) && iv.length === 2 && iv.every((x) => typeof x === 'number'))
    parts.push(`tekshiruv oralig‘i ${formatNumber(iv[0], 3)} … ${formatNumber(iv[1], 3)}${unit}`)
  if (typeof v.detectable_difference === 'number') parts.push(`aniqlanadigan farq ${formatNumber(v.detectable_difference, 3)}${unit}`)
  return parts.length ? `${parts.join('; ')} (maqsad birligida)` : null
}

function ParameterTable({ parameters }: { parameters: ParameterSet }) {
  const rows = parameters.parameters as unknown as ParamRecord[]
  const columns: TableColumn<ParamRecord>[] = [
    { id: 'name', header: 'Parametr', isRowHeader: true, cell: (p) => p.name },
    { id: 'value', header: 'Qiymat', numeric: true, cell: (p) => `${formatNumber(p.value, Math.abs(p.value) < 10 ? 3 : 0)} ${p.unit}` },
    { id: 'status', header: 'Aniqlanuvchanlik', cell: (p) => IDENTIFIABILITY_UZ[p.identifiability] ?? p.identifiability },
    {
      id: 'origin',
      header: 'Kelib chiqishi',
      cell: (p) =>
        p.origin ? (
          <span className={styles.sourceCell}>
            <span>{p.origin.label_uz || p.origin.status}</span>
            {p.origin.reason_uz && <span className={styles.muted}>{p.origin.reason_uz}</span>}
          </span>
        ) : (
          '–'
        ),
    },
    {
      id: 'uncertainty',
      header: 'Noaniqlik',
      cell: (p) =>
        p.uncertainty
          ? Object.entries(p.uncertainty)
              .map(([k, v]) => `${k}: ${formatNumber(v, 3)}`)
              .join(', ')
          : '–',
    },
    {
      id: 'validation',
      header: 'Tekshiruv',
      cell: (p) =>
        p.validation ? (
          <span className={styles.sourceCell}>
            <span>
              {p.validation.label_uz || (VALIDATION_UZ[p.validation.status] ?? p.validation.status)}
              {typeof p.validation.z === 'number' ? ` · z ${formatNumber(p.validation.z, 2)}` : ''}
            </span>
            {validationScale(p.validation) && <span className={styles.muted}>{validationScale(p.validation)}</span>}
            {p.validation.reason && <span className={styles.muted}>{p.validation.reason}</span>}
          </span>
        ) : (
          '–'
        ),
    },
    { id: 'source', header: 'Manba', cell: (p) => <span className={styles.sourceText}>{p.source}</span> },
  ]
  return (
    <Table
      caption={`Parametrlar to‘plami: ${parameters.name}`}
      columns={columns}
      rows={rows}
      getRowId={(p) => p.name}
      layout="auto"
    />
  )
}

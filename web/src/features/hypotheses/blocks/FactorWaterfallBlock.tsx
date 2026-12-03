/**
 * Factor explanation of a price change from one explanation run: a waterfall in additive log points only when the
 * engine marks the decomposition valid, then the factor comparison (evidence state, contribution, interval) with the
 * factors it could not include and its limitations. Contributions are model estimates (estimated_parameters).
 * When the engine finds the attribution not defensible (the drivers do not forecast better than drift out of sample,
 * directive 09 §10) no contribution is shown at all: the engine's reason stands in the waterfall's place.
 * Takes the explanation object as the API returns it.
 */
import type { ExplanationOut } from '../../../api/generated/contracts'
import { Chart } from '../../../charts/Chart'
import { Badge, Notice } from '../../../design-system/components'
import { formatNumber, formatPercent } from '../../../lib/format'
import { sourceText } from '../../dna/explanation'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { buildWaterfall } from '../charts'
import styles from '../HypothesesPage.module.css'
import { decompositionOf, modelLabel } from '../model'
import { BlockHeading } from './BlockHeading'
import type { HeadingLevel } from './types'

export type WaterfallSource = Pick<
  ExplanationOut,
  'factors' | 'observed_change_pct' | 'expected_change_pct' | 'residual_change_pct' | 'decomposition_valid' | 'prediction_interval' | 'unavailable_variables' | 'model_version' | 'limitations'
> & {
  diagnostics?: ExplanationOut['diagnostics']
  /** False when attributing the move to drivers is not defensible (xray-dna 2bd25e5); absent on older runs: true. */
  attribution_defensible?: boolean
  attribution_note_uz?: string | null
}

export interface FactorWaterfallBlockProps {
  explanation: WaterfallSource
  title?: string
  headingLevel?: HeadingLevel
}

const STATE_TONE: Record<string, 'success' | 'warning' | 'neutral'> = {
  supported_by_available_data: 'success',
  consistent_with_available_data: 'success',
  insufficient_evidence: 'warning',
  contradicted_by_available_data: 'neutral',
  not_evaluated: 'neutral',
}

const CLASS_UZ: Record<string, string> = { external: 'tashqi', internal: 'ichki', competition: 'raqobat' }

const text = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)

export function FactorWaterfallBlock({ explanation: ex, title, headingLevel }: FactorWaterfallBlockProps) {
  const attributable = ex.attribution_defensible !== false
  const d = attributable ? decompositionOf(ex) : null
  const sumCheck = ex.diagnostics?.['decomposition_check']
  // A factor the model left unevaluated, with no contribution, is a name rather than a row of dashes; one the
  // explanation lists as unavailable is named once, with its reason, under «Hisobga olinmagan omillar».
  const unavailable = new Set(ex.unavailable_variables.map((u) => u['factor']))
  const idleFactor = (f: (typeof ex.factors)[number]) => f.evidence_state === 'not_evaluated' && f.contribution_pct == null
  const assessed = ex.factors.filter((f) => !idleFactor(f))
  const idle = ex.factors.filter((f) => idleFactor(f) && !unavailable.has(f.factor))
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      <p className={styles.inline}>
        <DataClassBadge value="estimated_parameters" size="sm" />
        <span className={styles.muted}>
          <span title={ex.model_version}>{modelLabel(ex.model_version)}</span> · kuzatilgan {formatPercent(ex.observed_change_pct, 2)}
        </span>
      </p>
      {!attributable ? (
        <Notice tone="info" title="Omillar bo‘yicha taqsimot ko‘rsatilmaydi">
          {ex.attribution_note_uz ?? 'Omillar modeli namunadan tashqari prognozda drift modelidan ishonchli darajada aniqroq emas.'}
        </Notice>
      ) : d ? (
        <>
          <Chart
            height={Math.max(160, 44 + 32 * (d.contributions.length + 2))}
            ariaLabel={`Narx o‘zgarishining omillarga ajratilishi, log-punktlarda: ${d.contributions.map((c) => `${c.label} ${formatNumber(c.log_points, 1)}`).join(', ')}; tushuntirilmagan ${formatNumber(d.unexplained_log_points, 1)}; jami ${formatNumber(d.total_log_points, 1)}.`}
            deps={[d]}
            build={(theme, base) => buildWaterfall(d, theme, base)}
          />
          <p className={styles.note}>
            Omillar va tushuntirilmagan qism log-punktda (100 × Δln) kuzatilgan o‘zgarishga teng
            {typeof sumCheck === 'number' ? ` (farq ${formatNumber(sumCheck, 6)})` : ''}; foizlar qo‘shilmaydi.
          </p>
        </>
      ) : (
        <Notice tone="info" title="Narx o‘zgarishi omillarga ajratilmadi">
          Model to‘g‘ri dekompozitsiya bermadi: sharshara chizilmaydi, omillar alohida taqqoslanadi.
        </Notice>
      )}
      {assessed.length > 0 && (
        <div className={styles.frame} role="region" aria-label="Omillar taqqoslanishi" tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Omil</th>
                <th scope="col">Dalil holati</th>
                {attributable && (
                  <>
                    <th scope="col" className={styles.num}>
                      Hissa
                    </th>
                    <th scope="col" className={styles.num}>
                      Oraliq, log-punkt
                    </th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {assessed.map((f) => {
                const label = text(f.details['label_uz']) ?? f.factor
                const state = text(f.details['state_uz']) ?? f.evidence_state
                const minor = Boolean(f.details['minor_contribution'])
                return (
                  <tr key={f.factor}>
                    <th scope="row">
                      {label} <span className={styles.muted}>· {CLASS_UZ[f.factor_class] ?? f.factor_class}</span>
                    </th>
                    <td>
                      <Badge size="sm" tone={STATE_TONE[f.evidence_state] ?? 'neutral'}>
                        {state}
                      </Badge>
                      {minor && attributable && <span className={styles.muted}> · kichik hissa</span>}
                    </td>
                    {attributable && (
                      <>
                        <td className={styles.num}>{f.contribution_pct == null ? '–' : formatPercent(f.contribution_pct, 2)}</td>
                        <td className={styles.num}>
                          {f.interval?.ci_low != null && f.interval.ci_high != null
                            ? `${formatNumber(100 * f.interval.ci_low, 1)} … ${formatNumber(100 * f.interval.ci_high, 1)}${f.interval.level != null ? ` (${formatNumber(f.interval.level * 100)} %)` : ''}`
                            : '–'}
                        </td>
                      </>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {idle.length > 0 && (
        <p className={styles.note}>
          Baholanmagan omillar ({formatNumber(idle.length)}): {idle.map((f) => text(f.details['label_uz']) ?? f.factor).join(', ')}.
        </p>
      )}
      {ex.unavailable_variables.length > 0 && (
        <>
          <p className={styles.note}>Hisobga olinmagan omillar:</p>
          <ul className={styles.list} aria-label="Hisobga olinmagan omillar">
            {ex.unavailable_variables.map((u) => (
              <li key={u['factor']}>
                {u['label_uz'] ?? u['factor']}:{' '}
                {/* A run stored before F1 names the old warehouse tables; dna's sourceText states them in Uzbek. */}
                <span className={styles.muted}>{u['missing_source'] ? sourceText(u['missing_source']) : 'manba yo‘q'}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {ex.limitations.length > 0 && (
        <details>
          <summary className={styles.muted}>Cheklovlar ({formatNumber(ex.limitations.length)})</summary>
          <ul className={styles.list}>
            {ex.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

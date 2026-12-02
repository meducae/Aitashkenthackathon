/**
 * Region 5, factor explanation from the price explanation run the evaluation used (GET /price-explanations/{id}). A
 * waterfall only when the engine marks the decomposition valid; otherwise the factor comparison with its limitations.
 * Contributions are model estimates (class "Baholangan"), each with its evidence state and interval.
 */
import { Badge, Notice } from '../../design-system/components'
import { Chart } from '../../charts/Chart'
import { formatNumber, formatPercent } from '../../lib/format'
import type { ExplanationOut } from '../../api/generated/contracts'
import { DataClassBadge } from '../shared/DataClassBadge'
import { buildWaterfall } from './charts'
import { decompositionOf } from './model'
import { QueryBlock, Region, RetrospectiveLabel } from './parts'
import styles from './HypothesesPage.module.css'

const STATE_TONE: Record<string, 'success' | 'warning' | 'neutral'> = {
  supported_by_available_data: 'success',
  consistent_with_available_data: 'success',
  insufficient_evidence: 'warning',
  contradicted_by_available_data: 'neutral',
  not_evaluated: 'neutral',
}

const CLASS_UZ: Record<string, string> = { external: 'tashqi', internal: 'ichki', competition: 'raqobat' }

export function FactorRegion({
  explanationId,
  q,
  retrospective,
}: {
  explanationId: string | null
  q: { isPending: boolean; error: unknown; data: ExplanationOut | undefined; refetch: () => unknown }
  /** The current run's retrospective reasons when its results are a retrospective reconstruction; null otherwise. */
  retrospective: readonly string[] | null
}) {
  return (
    <Region id="omillar" no={5} title="Omillar tushuntirishi">
      {retrospective && <RetrospectiveLabel reasons={retrospective} />}
      {!explanationId ? (
        <p className={styles.muted}>Bu hodisa uchun narx izohi modeli ishga tushirilmagan: omillar hissasi hisoblanmagan.</p>
      ) : (
        <QueryBlock q={q} label="Narx izohi" height="14rem">
          {(ex) => <Explanation ex={ex} />}
        </QueryBlock>
      )}
    </Region>
  )
}

function Explanation({ ex }: { ex: ExplanationOut }) {
  const d = decompositionOf(ex)
  const sumCheck = ex.diagnostics['decomposition_check']
  return (
    <>
      <p className={styles.inline}>
        <DataClassBadge value="estimated_parameters" size="sm" />
        <span className={styles.muted}>
          model {ex.model_version} · kuzatilgan {formatPercent(ex.observed_change_pct, 2)}
        </span>
      </p>
      {d ? (
        <>
          <Chart
            height={Math.max(160, 44 + 32 * (d.contributions.length + 2))}
            ariaLabel={`Narx o‘zgarishining omillarga ajratilishi, log-punktlarda: ${d.contributions.map((c) => `${c.label} ${formatNumber(c.log_points, 1)}`).join(', ')}; tushuntirilmagan ${formatNumber(d.unexplained_log_points, 1)}; jami ${formatNumber(d.total_log_points, 1)}.`}
            deps={[d]}
            build={(theme, base) => buildWaterfall(d, theme, base)}
          />
          <p className={styles.note}>
            Log-punkt (100 × Δln narx) qo‘shiladi: omillar hissasi va tushuntirilmagan qism yig‘indisi kuzatilgan o‘zgarishga teng
            {typeof sumCheck === 'number' ? ` (tekshiruv farqi ${formatNumber(sumCheck, 6)})` : ''}. Foizlar qo‘shilmaydi.
          </p>
        </>
      ) : (
        <Notice tone="info" title="Narx o‘zgarishi omillarga ajratilmadi">
          Model to‘g‘ri dekompozitsiya bermadi, shuning uchun sharshara grafigi chizilmaydi. Quyida omillar alohida taqqoslanadi.
        </Notice>
      )}
      <div className={styles.frame} role="region" aria-label="Omillar taqqoslanishi" tabIndex={0}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Omil</th>
              <th scope="col">Dalil holati</th>
              <th scope="col" className={styles.num}>
                Hissa
              </th>
              <th scope="col" className={styles.num}>
                95 % oraliq, log-punkt
              </th>
            </tr>
          </thead>
          <tbody>
            {ex.factors.map((f) => {
              const label = typeof f.details['label_uz'] === 'string' ? f.details['label_uz'] : f.factor
              const state = typeof f.details['state_uz'] === 'string' ? f.details['state_uz'] : f.evidence_state
              return (
                <tr key={f.factor}>
                  <th scope="row">
                    {label} <span className={styles.muted}>· {CLASS_UZ[f.factor_class] ?? f.factor_class}</span>
                  </th>
                  <td>
                    <Badge size="sm" tone={STATE_TONE[f.evidence_state] ?? 'neutral'}>
                      {state}
                    </Badge>
                  </td>
                  <td className={styles.num}>{f.contribution_pct == null ? '–' : formatPercent(f.contribution_pct, 2)}</td>
                  <td className={styles.num}>
                    {f.interval?.ci_low != null && f.interval.ci_high != null
                      ? `${formatNumber(100 * f.interval.ci_low, 1)} … ${formatNumber(100 * f.interval.ci_high, 1)}`
                      : '–'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {ex.unavailable_variables.length > 0 && (
        <>
          <h3 className={styles.subhead}>Hisobga olinmagan omillar</h3>
          <ul className={styles.list}>
            {ex.unavailable_variables.map((u) => (
              <li key={u['factor']}>
                {u['label_uz'] ?? u['factor']}: <span className={styles.muted}>{u['missing_source']}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {ex.limitations.length > 0 && (
        <>
          <h3 className={styles.subhead}>Cheklovlar</h3>
          <ul className={styles.list}>
            {ex.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

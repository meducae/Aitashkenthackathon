/**
 * Region 5, factor explanation from the price explanation run the evaluation used (GET /price-explanations/{id}),
 * through the shared FactorWaterfallBlock: a waterfall only when the engine marks the decomposition valid, otherwise
 * the factor comparison with its limitations. Contributions are model estimates, each with its evidence state.
 */
import type { ExplanationOut } from '../../api/generated/contracts'
import { FactorWaterfallBlock } from './blocks'
import { QueryBlock, Region, RetrospectiveLabel } from './parts'
import styles from './HypothesesPage.module.css'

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
      {retrospective && explanationId && <RetrospectiveLabel reasons={retrospective} />}
      {!explanationId ? (
        <p className={styles.muted}>Bu hodisa uchun narx izohi modeli ishga tushirilmagan: omillar hissasi hisoblanmagan.</p>
      ) : (
        <QueryBlock q={q} label="Narx izohi" height="14rem">
          {(ex) => <FactorWaterfallBlock explanation={ex} />}
        </QueryBlock>
      )}
    </Region>
  )
}

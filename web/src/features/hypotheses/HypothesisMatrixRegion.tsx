/**
 * Region 3, the hypothesis matrix, through the shared HypothesisMatrixBlock: two separate status dimensions per
 * hypothesis, evidence for and against (shared evidence counted once), what is missing and the next evidence request.
 * No score and no probability: there is none to show.
 */
import { useMemo } from 'react'
import { HypothesisMatrixBlock, matrixProps } from './blocks'
import type { EvidenceRequest, HypothesisMatrix } from '../../api/generated/contracts'
import { Region } from './parts'

export function HypothesisMatrixRegion({
  matrix,
  requests,
  selectedId,
  onSelect,
}: {
  matrix: HypothesisMatrix
  requests: ReadonlyMap<string, EvidenceRequest>
  selectedId: string | null
  onSelect: (hypothesisId: string) => void
}) {
  const props = useMemo(() => matrixProps(matrix, requests), [matrix, requests])
  return (
    <Region id="gipotezalar" no={3} title="Gipotezalar matritsasi">
      <HypothesisMatrixBlock {...props} selectedId={selectedId} onSelect={onSelect} />
    </Region>
  )
}

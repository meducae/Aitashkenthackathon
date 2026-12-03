/**
 * The shared analytical blocks (directives 08 and 09): the single implementation of the observed-vs-expected chart,
 * the factor waterfall, the hypothesis matrix, the evidence inspector, the investigation action queue, the simulation
 * comparison, the notes history, the investigation flow and the market replay, used by the hypotheses workspace,
 * /narx-izohi, the simulator lab and the case canvas. Props are plain data, nothing fetches inside; the adapters map
 * the API objects onto them. Import this module from a lazily loaded page only: it carries ECharts.
 */
export { ObservedExpectedBlock, type ObservedExpectedBlockProps } from './blocks/ObservedExpectedBlock'
export { FactorWaterfallBlock, type FactorWaterfallBlockProps, type WaterfallSource } from './blocks/FactorWaterfallBlock'
export { HypothesisMatrixBlock, type HypothesisMatrixBlockProps } from './blocks/HypothesisMatrixBlock'
export { EvidenceInspectorBlock, type EvidenceInspectorBlockProps } from './blocks/EvidenceInspectorBlock'
export { InvestigationActionBlock, type InvestigationActionBlockProps } from './blocks/InvestigationActionBlock'
export { SimulationComparisonBlock, type SimulationComparisonBlockProps } from './blocks/SimulationComparisonBlock'
export { NotesBlock, type NotesBlockProps } from './blocks/NotesBlock'
export { InvestigationFlowBlock, type InvestigationFlowBlockProps } from './blocks/InvestigationFlowBlock'
export { MarketReplayBlock, type MarketReplayBlockProps } from './blocks/MarketReplayBlock'
export { ReplayController, type ReplayControllerProps } from './blocks/ReplayController'
export { annotationsOf, recordedDates, REPLAY_LABEL, REPLAY_SPEEDS, REPLAY_STEP_MS, replayView, snapToRecorded, type ReplayAnnotation } from './blocks/replay'
export {
  actionProps,
  counterfactualProps,
  flowSteps,
  fromExplanation,
  inspectorProps,
  matrixProps,
  matrixRows,
  notesFromEvaluation,
  notesFromRecords,
  observedExpectedProps,
  requestViews,
  PERCENT_FROM_BASE,
  runPathsProps,
  type ExplanationLike,
  type RunPathsLike,
} from './blocks/adapters'
export type * from './blocks/types'

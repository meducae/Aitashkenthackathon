/**
 * The shared analytical blocks (directive 08): the single implementation of the observed-vs-expected chart, the
 * factor waterfall, the hypothesis matrix, the evidence inspector and the investigation action queue, used by the
 * hypotheses workspace, /narx-izohi and the analyst's canvas. Props are plain data, nothing fetches inside; the
 * adapters map the API objects onto them. Import this module from a lazily loaded page only: it carries ECharts.
 */
export { ObservedExpectedBlock, type ObservedExpectedBlockProps } from './blocks/ObservedExpectedBlock'
export { FactorWaterfallBlock, type FactorWaterfallBlockProps, type WaterfallSource } from './blocks/FactorWaterfallBlock'
export { HypothesisMatrixBlock, type HypothesisMatrixBlockProps } from './blocks/HypothesisMatrixBlock'
export { EvidenceInspectorBlock, type EvidenceInspectorBlockProps } from './blocks/EvidenceInspectorBlock'
export { InvestigationActionBlock, type InvestigationActionBlockProps } from './blocks/InvestigationActionBlock'
export { actionProps, inspectorProps, matrixProps, matrixRows, observedExpectedProps, requestViews } from './blocks/adapters'
export type * from './blocks/types'

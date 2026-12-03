/** Simulation laboratory API types (contracts/simulation.py and modules/simulation), from the generated OpenAPI types. */
import type { components } from '../../api/generated/openapi'

type Schemas = components['schemas']

export type { AnalyticResult, ResultColumn, ResultTable, Fact } from '../../api/generated/contracts'

export type RunList = Schemas['RunList']
export type RunStatus = RunList['status']
export type Scenario = Schemas['ScenarioWithMechanisms']
export type ScenarioSpecIn = Schemas['ScenarioSpecIn']
export type ScenarioSpec = Schemas['ScenarioSpecV1']
export type ShockSpec = Schemas['ShockSpec']
export type ShockTarget = ShockSpec['target']
export type ShockUnit = ShockSpec['unit']
export type ShockChannel = NonNullable<ShockSpec['channel']>
export type ValidationReport = Schemas['ValidationReport']
export type ValidationIssue = Schemas['ValidationIssue']
export type CalibrationRun = Schemas['CalibrationRunOut']
export type DetectorEvaluation = Schemas['DetectorEvaluationOut']
export type DetectorEvaluationRequest = Schemas['DetectorEvaluationRequest']
export type EvaluationRef = Schemas['EvaluationRef']
export type ParameterSet = Schemas['ParameterSetOut']
export type Admissibility = Schemas['Admissibility']
export type ObservationPage = Schemas['ObservationPage']
export type SimObservation = Schemas['SimObservation']
export type JobRef = Schemas['JobRef']

/** core/schemas.py Page. */
export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type Freq = 'day' | 'week'
export type ImpactGroup = 'product' | 'region' | 'month' | 'product_region' | 'total'

/** GET /simulation/runs/{id}/agents: virtual agents with their assumed behaviour and where each field comes from. */
export type SimAgent = Schemas['AgentOut']
export type AgentFieldSource = Schemas['BehaviourSource']
export type AgentPage = Schemas['AgentPage']

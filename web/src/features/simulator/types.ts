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

/**
 * GET /simulation/runs/{id}/agents (modules/simulation, session/simulation 63ae841). Declared here until the generated
 * types include it (`npm run gen:api` after the merge); the shape follows the server's AgentPage.
 */
export interface SimAgent {
  entity_id: string
  region_id: string
  owner_id: string | null
  branch_id: string | null
  owner_disclosed: boolean
  entrant: boolean
  active_from: string | null
  active_until: string | null
  behaviour_withheld: boolean
  strategy: string | null
  adjustment_speed: number | null
  response_lag_days: number | null
  markup: Record<string, number> | null
  procurement_multiplier: Record<string, number> | null
  demand_weight: Record<string, number> | null
}

export interface AgentFieldSource {
  field: string
  label_uz: string
  base: number | null
  base_source: string
  dispersion_parameter: string | null
  dispersion_value: number | null
  identifiability: string
  source: string
}

export interface AgentPage {
  run_id: string
  role: string
  items: SimAgent[]
  total: number
  limit: number
  offset: number
  sources: AgentFieldSource[]
  notes_uz: string[]
  data_class: 'simulation_output'
}

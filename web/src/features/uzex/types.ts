/** Surveillance API types used by the workspace screens: the generated contracts, plus a few derived names. */
import type { MatrixCell, MatrixRequest } from '../../api/generated/contracts'

export type {
  DataContext,
  EnterpriseSeries,
  Episode,
  EpisodeSummary,
  LegendItem,
  MatrixCell,
  MatrixRequest,
  MatrixResponse,
  MatrixRow,
  MonitoringRule,
  RejectedRow,
  SurveillanceDataset,
  SurveillanceRunOut,
  SurveillanceSignal,
  UploadVerification,
} from '../../api/generated/contracts'

export type CellStatus = MatrixCell['status']
export type CellFlag = NonNullable<MatrixCell['flags']>[number]
export type EpisodeMode = NonNullable<MatrixRequest['mode']>

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

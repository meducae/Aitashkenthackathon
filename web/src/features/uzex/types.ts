/** Surveillance API types used by the workspace screens: the generated contracts, plus a few derived names. */
import type { MatrixCell, MatrixRequest } from '../../api/generated/contracts'

export type {
  DataContext,
  EnterpriseSeries,
  Episode,
  EpisodeQuery,
  EpisodeSummary,
  LegendItem,
  MatrixCell,
  MatrixRequest,
  MatrixResponse,
  MatrixRow,
  MonitoringRule,
  RejectedRow,
  SignalQuery,
  SourcePage,
  SurveillanceDataset,
  SurveillanceRunOut,
  SurveillanceSignal,
  UploadVerification,
} from '../../api/generated/contracts'

export type CellStatus = MatrixCell['status']
export type CellFlag = NonNullable<MatrixCell['flags']>[number]
export type EpisodeMode = NonNullable<MatrixRequest['mode']>

/** core/schemas.py Page: `total` is null when the server does not count. */
export interface Page<T> {
  items: T[]
  total?: number | null
  limit: number
  offset?: number
  next_cursor?: string | null
}

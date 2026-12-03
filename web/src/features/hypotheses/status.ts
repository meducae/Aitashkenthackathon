/**
 * The two separate status dimensions of a hypothesis evaluation (directive 07, hypothesis_evaluation_protocol) as the
 * workspace shows them. Never a probability, never one combined score.
 *
 * Colour (README decision 17): green is supporting evidence, never innocence; amber is unresolved; red only for a
 * validation failure or a documented rule deviation; neutral is untested or unavailable. Every status carries its own
 * glyph and words, so colour never carries the meaning alone.
 */
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import type { HypothesisEvaluation } from '../../api/generated/contracts'

/** Whether and how the hypothesis was evaluated (the process). Labels are the contract's EVALUATION_STATUS_LABELS_UZ. */
export type EvaluationStatus = HypothesisEvaluation['evaluation_status']

/** What the evidence says (the result), set only when evaluated. Labels are the contract's EVIDENCE_ASSESSMENT_LABELS_UZ. */
export type EvidenceAssessment = NonNullable<HypothesisEvaluation['evidence_assessment']>

export interface StatusPresentation {
  label: string
  /** One sentence for the tooltip and the detail view: what the state means and what it does not. */
  meaning: string
  tone: BadgeTone
  icon: IconName
}

export const EVALUATION_STATUS: Record<EvaluationStatus, StatusPresentation> = {
  NOT_APPLICABLE: {
    label: 'Qo‘llanmaydi',
    meaning: 'Bu gipoteza ushbu hodisa turiga taalluqli emas.',
    tone: 'neutral',
    icon: 'minus',
  },
  NOT_EVALUATED: {
    label: 'Baholanmagan',
    meaning: 'Gipoteza hali tekshirilmagan.',
    tone: 'neutral',
    icon: 'hourglass',
  },
  INSUFFICIENT_DATA: {
    label: 'Ma’lumot yetarli emas',
    meaning: 'Talab qilingan ma’lumot yo‘q. Yetishmayotgan ma’lumot gipotezaga qarshi dalil emas.',
    tone: 'neutral',
    icon: 'link-off',
  },
  EVALUATED: {
    label: 'Baholandi',
    meaning: 'Ro‘yxatdagi usul mavjud ma’lumot ustida bajarildi; natija dalil bahosida.',
    tone: 'neutral',
    icon: 'check',
  },
  FAILED: {
    // Red is allowed here: a failed evaluation is a validation or execution failure of the analysis, not a finding
    // about any enterprise (decision 17).
    label: 'Hisob xatosi',
    meaning: 'Baholash bajarilmadi yoki manba tekshiruvidan o‘tmadi; sababi yozib qo‘yilgan.',
    tone: 'critical',
    icon: 'critical',
  },
}

export const EVIDENCE_ASSESSMENT: Record<EvidenceAssessment, StatusPresentation> = {
  SUPPORTING_EVIDENCE: {
    label: 'Qo‘llab-quvvatlovchi dalil bor',
    meaning: 'Dalil bu tushuntirishni qo‘llab-quvvatlaydi. Bu qonunbuzarlik yo‘qligini ham, borligini ham bildirmaydi.',
    tone: 'success',
    icon: 'check-circle',
  },
  CONSISTENT_WITH_AVAILABLE_DATA: {
    label: 'Mavjud ma’lumotga zid emas',
    meaning: 'Mavjud ma’lumot bu tushuntirishga zid emas, lekin uni boshqalaridan ajratib bermaydi.',
    tone: 'success',
    icon: 'check',
  },
  MIXED_EVIDENCE: {
    label: 'Dalillar aralash',
    meaning: 'Qo‘llab-quvvatlovchi va zid dalillar bor; masala ochiq.',
    tone: 'warning',
    icon: 'swap',
  },
  CONTRADICTING_EVIDENCE: {
    label: 'Mavjud ma’lumot zid',
    meaning: 'Dalil bu tushuntirishga zid. Bu boshqa tushuntirishni avtomatik tasdiqlamaydi.',
    tone: 'neutral',
    icon: 'close-circle',
  },
  INCONCLUSIVE: {
    label: 'Xulosa chiqarib bo‘lmaydi',
    meaning: 'Dalil gipotezani tasdiqlash yoki rad etish uchun yetarli emas; masala ochiq.',
    tone: 'warning',
    icon: 'question',
  },
}

/** The assessment cell when there is no assessment: it exists only for evaluated hypotheses. */
export const NO_ASSESSMENT: StatusPresentation = {
  label: 'Baho yo‘q',
  meaning: 'Dalil bahosi faqat baholangan gipoteza uchun beriladi.',
  tone: 'neutral',
  icon: 'minus',
}

export function assessmentOf(status: EvaluationStatus, assessment: EvidenceAssessment | null | undefined): StatusPresentation {
  if (status !== 'EVALUATED' || !assessment) return NO_ASSESSMENT
  return EVIDENCE_ASSESSMENT[assessment]
}

/** Unresolved: what the action queue works on (amber states, and hypotheses that could not be evaluated for lack of data). */
export function isUnresolved(status: EvaluationStatus, assessment: EvidenceAssessment | null | undefined): boolean {
  if (status === 'INSUFFICIENT_DATA' || status === 'NOT_EVALUATED') return true
  return status === 'EVALUATED' && (assessment === 'MIXED_EVIDENCE' || assessment === 'INCONCLUSIVE')
}

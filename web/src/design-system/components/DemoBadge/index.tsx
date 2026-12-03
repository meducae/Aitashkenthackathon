import { Badge } from '../Badge';
import { VisuallyHidden } from '../VisuallyHidden';

/** The visible words of the demo badge (README decision 53). */
export const DEMO_LABEL = 'Namuna maʼlumot';
/** What the badge means, for assistive technology. */
export const DEMO_DESCRIPTION = 'sintetik namuna, haqiqiy bozor maʼlumoti emas';

export interface DemoBadgeProps {
  /** Visible words; keep them short and neutral ("Namuna maʼlumot" by default). */
  label?: string;
  /**
   * Read after the label by assistive technology: what the demo data is. Defaults to "sintetik namuna, haqiqiy bozor
   * maʼlumoti emas"; a host may name its sample ("tashkilotchining sintetik birja bitimlari").
   */
  description?: string;
  size?: 'sm' | 'md';
  className?: string;
}

/**
 * Marks figures computed from labelled synthetic demo data (README decision 53): where a feature has no real data it
 * runs on a synthetic demo dataset through the same services, and this small neutral badge says so. One look for every
 * owner: a flask glyph and a word, never colour alone. It sits beside the data class badge (DataClassBadge) where the
 * screen shows one and never replaces it. Never on observed data.
 */
export function DemoBadge({ label = DEMO_LABEL, description = DEMO_DESCRIPTION, size = 'sm', className }: DemoBadgeProps) {
  return (
    <Badge tone="neutral" icon="flask" size={size} className={className}>
      {label}
      <VisuallyHidden>: {description}</VisuallyHidden>
    </Badge>
  );
}

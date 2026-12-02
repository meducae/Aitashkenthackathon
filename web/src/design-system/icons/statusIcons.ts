import type { IconName } from './registry';

export type StatusTone = 'info' | 'success' | 'warning' | 'critical';

/**
 * One shape per status so colour never carries meaning alone (CVD: critical, warning and BOR text converge):
 * critical = octagon, warning = triangle, success = circle with check, info = circle with i.
 */
export const STATUS_ICON: Record<StatusTone, IconName> = {
  info: 'info',
  success: 'check-circle',
  warning: 'warning',
  critical: 'critical',
};

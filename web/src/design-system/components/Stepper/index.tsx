import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Stepper.module.css';

export interface StepperStep {
  id: string;
  label: ReactNode;
  description?: ReactNode;
}

export interface StepperProps {
  steps: readonly StepperStep[];
  /** The step the person is on. Steps before it are complete, steps after it upcoming. */
  currentStepId: string;
  /** Names the list; defaults to "Qadamlar". */
  label?: string;
  orientation?: 'horizontal' | 'vertical';
  className?: string;
}

type StepStatus = 'complete' | 'current' | 'upcoming';

/**
 * Progress through a form flow (onboarding, a multi-step form). Not for a process whose position only the backend
 * decides.
 */
export function Stepper({ steps, currentStepId, label, orientation = 'horizontal', className }: StepperProps) {
  const t = useTranslations('ds.stepper');
  const currentIndex = steps.findIndex((step) => step.id === currentStepId);
  const statusOf = (index: number): StepStatus =>
    index < currentIndex ? 'complete' : index === currentIndex ? 'current' : 'upcoming';

  return (
    <ol aria-label={label ?? t('label')} className={cx(styles.stepper, className)} data-orientation={orientation}>
      {steps.map((step, index) => {
        const status = statusOf(index);
        return (
          <li key={step.id} className={styles.step} data-status={status} aria-current={status === 'current' ? 'step' : undefined}>
            <span className={styles.marker} aria-hidden="true">
              {status === 'complete' ? <Icon name="check" size={16} /> : index + 1}
            </span>
            <span className={styles.text}>
              <VisuallyHidden>{`${t('position', { position: index + 1, total: steps.length })}, ${t(status)}: `}</VisuallyHidden>
              <span className={styles.label}>{step.label}</span>
              {step.description ? <span className={styles.description}>{step.description}</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

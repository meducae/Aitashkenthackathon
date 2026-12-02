import { cx } from '../cx';
import { PRODUCT_GLYPHS, type ProductIconName } from './product-glyphs';
import styles from './ProductIcon.module.css';

export type { ProductIconName };

/** Balance state of the tarozi glyph: level, tipped to one side, or weighing (a slow sway while work is in progress). */
export type TaroziTilt = 'level' | 'left' | 'right' | 'weighing';

export interface ProductIconProps {
  name: ProductIconName;
  size?: 16 | 20 | 24 | 32 | 40 | 48;
  /** Accessible name. Without one the icon is decorative. */
  label?: string;
  /** Selected or active state. */
  filled?: boolean;
  /** Only for name="tarozi". "weighing" stops under reduced motion. */
  tilt?: TaroziTilt;
  className?: string;
}

/**
 * BOR, KERAK, Vakil, Vakolat, Guard and Tarozi: the product's own icons, drawn on the 24-unit grid of the Iconsax
 * family with the same 1.5-unit round stroke, so they sit beside it as one set.
 */
export function ProductIcon({ name, size = 24, label, filled = false, tilt = 'level', className }: ProductIconProps) {
  const a11y = label ? ({ role: 'img', 'aria-label': label } as const) : ({ 'aria-hidden': true } as const);
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cx(styles.icon, className)}
      data-icon={name}
      data-tilt={name === 'tarozi' ? tilt : undefined}
      {...a11y}
    >
      {PRODUCT_GLYPHS[name](filled)}
    </svg>
  );
}

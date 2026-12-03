import { Suspense, type ReactNode } from 'react'
import { footer, PRODUCT_NAME } from '../content'
import styles from './Boot.module.css'

/** The emblem's final-frame still at 400 px (scripts/derive-splash-still.mjs), loaded only when the splash shows. */
export const SPLASH_STILL = '/brand/emblem-still-400.webp'

/**
 * Suspense boundary for lazily loaded app roots (login, workspace) while their code loads. Plain, it is a blank canvas;
 * with `splash` (the workspace's first load, decision 55) it is the State Emblem on the navy shell with the product name.
 */
export function Boot({ children, splash = false }: { children: ReactNode; splash?: boolean }) {
  return <Suspense fallback={splash ? <BootSplash /> : <div className="ws-boot" role="status" aria-label="Yuklanmoqda" />}>{children}</Suspense>
}

/**
 * Shown only while the code is loading, with no minimum time: it never holds back the workspace. National context
 * only, so the disclaimer stays beside the emblem.
 */
export function BootSplash() {
  return (
    <div className={styles.splash} role="status">
      <img className={styles.emblem} src={SPLASH_STILL} alt="" width={400} height={400} decoding="async" />
      <p className={styles.product}>{PRODUCT_NAME}</p>
      <p className={styles.state}>Yuklanmoqda</p>
      <p className={styles.disclaimer}>{footer.disclaimer}</p>
    </div>
  )
}

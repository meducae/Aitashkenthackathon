/**
 * What the district map slot and the region map share outside the lazy MapLibre chunk: the error boundary around the
 * lazy chunk, and the attribution line with the boundary file's sha256 state (the WebGL check is in `webgl.ts`).
 */
import { Component, type ReactNode } from 'react'
import { BOUNDARIES_ATTRIBUTION } from './districts'
import styles from './Local.module.css'

export class MapBoundary extends Component<{ onError: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidCatch() {
    this.props.onError()
  }
  render() {
    return this.state.failed ? null : this.props.children
  }
}

/** «Tuman chegaralari: © OpenStreetMap contributors (ODbL 1.0) · fayl sha256 bilan tekshirildi» (undefined: not loaded). */
export function BoundaryAttribution({ what, verified }: { what: string; verified: boolean | null | undefined }) {
  return (
    <p className={styles.attribution}>
      {what}: {BOUNDARIES_ATTRIBUTION} (ODbL 1.0)
      {verified === true
        ? ' · fayl sha256 bilan tekshirildi'
        : verified === false
          ? ' · fayl sha256 ga mos emas'
          : verified === null
            ? ' · sha256 tekshirilmadi: bu sahifada brauzer xesh hisoblay olmaydi (faqat HTTPS yoki localhost)'
            : ''}
    </p>
  )
}

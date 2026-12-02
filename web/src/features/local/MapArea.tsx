/**
 * The map slot: loads the MapLibre chunk only when WebGL is available, and otherwise says so plainly. Without the map
 * the dated table below carries the same selection and evidence path. Legends are HTML, beside the map: one for the
 * price level, one for the change since the previous observation (marks and numbers, not colour).
 */
import { Component, lazy, Suspense, useState, type ReactNode } from 'react'
import { Notice, Skeleton } from '../../design-system/components'
import { formatPrice } from './format'
import { BOUNDARIES_ATTRIBUTION } from './districts'
import { LEVEL_CLASSES } from './model'
import type { MapDistrict } from './DistrictMap'
import styles from './Local.module.css'

const DistrictMap = lazy(() => import('./DistrictMap'))

function webglAvailable(): boolean {
  if (typeof window === 'undefined' || typeof WebGLRenderingContext === 'undefined') return false
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}

class MapBoundary extends Component<{ onError: () => void; children: ReactNode }, { failed: boolean }> {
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

export interface MapAreaProps {
  districts: readonly MapDistrict[]
  selected: string | null
  onSelect: (soato: string) => void
  /** Observed minimum and maximum of the period (exact texts), for the level legend. */
  range: { min: string; max: string; unit: string } | null
}

export function MapArea({ districts, selected, onSelect, range }: MapAreaProps) {
  const [failure, setFailure] = useState<string | null>(() => (webglAvailable() ? null : 'Bu brauzerda WebGL yo‘q.'))
  const [verified, setVerified] = useState<boolean | null | undefined>(undefined)

  return (
    <div className={styles.mapArea}>
      {failure ? (
        <Notice tone="info" title="Xarita ko‘rsatilmadi" live="off">
          {failure} Quyidagi tumanlar jadvali xuddi shu tanlov, qiymat va manba bilan ishlaydi.
        </Notice>
      ) : (
        <div className={styles.mapFrame}>
          <MapBoundary onError={() => setFailure('Xarita moduli yuklanmadi.')}>
            <Suspense fallback={<Skeleton shape="block" height="100%" />}>
              <DistrictMap districts={districts} selected={selected} onSelect={onSelect} onFailure={setFailure} onVerified={setVerified} />
            </Suspense>
          </MapBoundary>
        </div>
      )}
      <div className={styles.legends}>
        <div className={styles.legend}>
          <span className={styles.legendTitle}>Narx darajasi{range ? `, ${range.unit}` : ''}</span>
          <span className={styles.legendScale} aria-hidden="true">
            {Array.from({ length: LEVEL_CLASSES }, (_, i) => (
              <span key={i} className={styles.legendSwatch} style={{ ['--step' as string]: `${(i / (LEVEL_CLASSES - 1)) * 100}%` }} />
            ))}
          </span>
          {range ? (
            <span className={styles.legendRange}>
              {formatPrice(range.min)} – {formatPrice(range.max)}
            </span>
          ) : null}
          <span className={styles.legendNoData}>
            <span className={styles.legendHatch} aria-hidden="true" /> kuzatuv yo‘q
          </span>
        </div>
        <div className={styles.legend}>
          <span className={styles.legendTitle}>Oldingi kuzatuvdan o‘zgarish</span>
          <span>
            <span aria-hidden="true">▲</span> o‘sish
          </span>
          <span>
            <span aria-hidden="true">▼</span> pasayish
          </span>
          <span>
            <span aria-hidden="true">=</span> o‘zgarmagan
          </span>
        </div>
        <p className={styles.attribution}>
          Tuman chegaralari: {BOUNDARIES_ATTRIBUTION} (ODbL 1.0)
          {verified === true
            ? ' · fayl sha256 bilan tekshirildi'
            : verified === false
              ? ' · fayl sha256 ga mos emas'
              : verified === null
                ? ' · sha256 tekshirilmadi: bu sahifada brauzer xesh hisoblay olmaydi (faqat HTTPS yoki localhost)'
                : ''}
        </p>
      </div>
    </div>
  )
}

/**
 * The national heat view: the 14 units of Uzbekistan coloured by one value per region (SOATO code, as narx.stat.uz
 * `viloyat_saoto`), a legend, and a ranked table that is both the keyboard path and the view without WebGL. Every value
 * and text comes from the host, which reads it from an analytics service; this component only ranks and colours them.
 * MapLibre loads in a lazy chunk; import this module from lazy pages only. No frame or title chrome: the host places it
 * in its own panel; `title` is the accessible name and the table caption. The map's height is the host's
 * `--region-map-height` (default 16rem, 26rem from 768 px). Hosts whose rows carry server region ids key `values` with
 * `soatoByRegionId` (regions.ts).
 */
import { lazy, Suspense, useMemo, useState } from 'react'
import type { Provenance } from '../../api/generated/contracts'
import { Notice, Skeleton } from '../../design-system/components'
import { DataClassBadge } from '../shared/DataClassBadge'
import { DIRECTION_MARK, DIRECTION_WORD } from './format'
import { BoundaryAttribution, MapBoundary } from './mapSupport'
import { webglAvailable } from './webgl'
import { LEVEL_CLASSES, levelClasses } from './model'
import type { CanvasRegion } from './RegionMapCanvas'
import { UZBEKISTAN_REGIONS, regionBySoato, type RegionKey } from './regions'
import styles from './Local.module.css'

const RegionMapCanvas = lazy(() => import('./RegionMapCanvas'))

export interface RegionValue {
  /** For the colour scale only. */
  value: number
  /** Shown as given (formatted by the host from the analytics service's value). */
  text: string
  /** Shown with its direction mark, e.g. "+2,1%"; never colour alone. */
  changeText?: string
  direction?: 'up' | 'down' | 'flat'
  /** One short line for the tooltip, e.g. "3 ta kuzatuv · 23-noyabr". */
  note?: string
}

export interface RegionMapProps {
  /** One value per region, keyed by the 4-digit SOATO code (1703 … 1735). */
  values: ReadonlyMap<string, RegionValue>
  /** Map name and table caption, e.g. "Shakar · 25-noyabr 2026". */
  title: string
  legend: { label: string; unit: string }
  selected?: string | null
  onSelect?: (soato: string) => void
  /** The values' data class (one class per map). */
  dataClass: Provenance
  /** Where the ranked table goes: below the map (default), or beside it from 1280 px. */
  tableLayout?: 'below' | 'side'
}

interface Ranked {
  key: RegionKey
  entry: RegionValue | null
}

export function RegionMap({ values, title, legend, selected = null, onSelect, dataClass, tableLayout = 'below' }: RegionMapProps) {
  const [failure, setFailure] = useState<string | null>(() => (webglAvailable() ? null : 'Bu brauzerda WebGL yo‘q.'))
  const [verified, setVerified] = useState<boolean | null | undefined>(undefined)
  const [hover, setHover] = useState<{ soato: string; point: { x: number; y: number } } | null>(null)
  const [focused, setFocused] = useState<string | null>(null)

  const { regions, ranked, extremes, unmatched } = useMemo(() => {
    const usable = new Map([...values].filter(([soato, v]) => regionBySoato(soato) && Number.isFinite(v.value)))
    const { classes } = levelClasses(new Map([...usable].map(([soato, v]) => [soato, v.value])))
    const regions: CanvasRegion[] = UZBEKISTAN_REGIONS.map((r) => ({
      soato: r.soato,
      relation: r.osmRelation,
      observed: usable.has(r.soato),
      level: classes.get(r.soato) ?? null,
    }))
    const ranked: Ranked[] = UZBEKISTAN_REGIONS.map((key) => ({ key, entry: usable.get(key.soato) ?? null })).sort(
      (a, b) =>
        (a.entry === null ? 1 : 0) - (b.entry === null ? 1 : 0) ||
        (b.entry?.value ?? 0) - (a.entry?.value ?? 0) ||
        a.key.label.localeCompare(b.key.label, 'uz'),
    )
    const observed = ranked.filter((r) => r.entry)
    const extremes = observed.length ? { max: observed[0].entry!.text, min: observed.at(-1)!.entry!.text } : null
    const unmatched = [...values.keys()].filter((soato) => !regionBySoato(soato)).length
    return { regions, ranked, extremes, unmatched }
  }, [values])

  const hovered = hover ? ranked.find((r) => r.key.soato === hover.soato) : undefined

  return (
    <section className={styles.regionMap} aria-label={title} data-layout={tableLayout}>
      <div className={styles.regionMain}>
      {failure ? (
        <Notice tone="info" title="Xarita ko‘rsatilmadi" live="off">
          {failure} Quyidagi jadval xuddi shu qiymatlar va tanlov bilan ishlaydi.
        </Notice>
      ) : (
        <div className={styles.regionFrame}>
          <MapBoundary onError={() => setFailure('Xarita moduli yuklanmadi.')}>
            <Suspense fallback={<Skeleton shape="block" height="100%" />}>
              <RegionMapCanvas
                regions={regions}
                selected={selected}
                focused={focused}
                onSelect={(soato) => onSelect?.(soato)}
                onHover={(soato, point) => setHover(soato && point ? { soato, point } : null)}
                onFailure={setFailure}
                onVerified={setVerified}
              />
            </Suspense>
          </MapBoundary>
          {hovered ? (
            // Pointer-only: the table below carries the same name, value and change for everyone.
            <div className={styles.regionTooltip} style={{ left: hover!.point.x, top: hover!.point.y }} aria-hidden="true">
              <strong>{hovered.key.label}</strong>
              <span>{hovered.entry ? hovered.entry.text : 'kuzatuv yo‘q'}</span>
              {hovered.entry?.direction && hovered.entry.changeText ? (
                <span>
                  {DIRECTION_MARK[hovered.entry.direction]} {hovered.entry.changeText}
                </span>
              ) : null}
              {hovered.entry?.note ? <span className={styles.muted}>{hovered.entry.note}</span> : null}
            </div>
          ) : null}
        </div>
      )}

      <div className={styles.legends}>
        <DataClassBadge value={dataClass} size="sm" />
        <div className={styles.legend}>
          <span className={styles.legendTitle}>
            {legend.label}, {legend.unit}
          </span>
          <span className={styles.legendScale} aria-hidden="true">
            {Array.from({ length: LEVEL_CLASSES }, (_, i) => (
              <span key={i} className={styles.legendSwatch} style={{ ['--step' as string]: `${(i / (LEVEL_CLASSES - 1)) * 100}%` }} />
            ))}
          </span>
          {extremes ? (
            <span className={styles.legendRange}>
              {extremes.min} – {extremes.max}
            </span>
          ) : null}
          <span className={styles.legendNoData}>
            <span className={styles.legendHatch} aria-hidden="true" /> kuzatuv yo‘q
          </span>
        </div>
        <BoundaryAttribution what="Viloyat chegaralari" verified={verified} />
      </div>
      {unmatched ? (
        <p className={styles.caption}>{unmatched} ta qiymatning kodi viloyatlar ro‘yxatida yo‘q: xaritada ko‘rsatilmadi.</p>
      ) : null}
      </div>

      <div className={styles.regionTable}>
        <table className={styles.table}>
          {/* The host's panel shows the title; the caption names the table for assistive technology. */}
          <caption className={styles.visuallyHidden}>{title}</caption>
          <thead>
            <tr>
              <th scope="col">Hudud</th>
              <th scope="col" className={styles.num}>
                {legend.label}
              </th>
              <th scope="col" className={styles.num}>
                O‘zgarish
              </th>
            </tr>
          </thead>
          <tbody>
            {ranked.map(({ key, entry }) => {
              const isSelected = key.soato === selected
              const name =
                entry && onSelect ? (
                  <button
                    type="button"
                    className={styles.rowButton}
                    aria-pressed={isSelected}
                    onClick={() => onSelect(key.soato)}
                    onFocus={() => setFocused(key.soato)}
                    onBlur={() => setFocused(null)}
                  >
                    {key.label}
                  </button>
                ) : (
                  key.label
                )
              return (
                <tr
                  key={key.soato}
                  data-selected={isSelected || undefined}
                  className={entry ? undefined : styles.rowEmpty}
                  onPointerEnter={() => setFocused(key.soato)}
                  onPointerLeave={() => setFocused(null)}
                >
                  <th scope="row">{name}</th>
                  {entry ? (
                    <>
                      <td className={styles.num}>{entry.text}</td>
                      <td className={styles.num}>
                        {entry.direction && entry.changeText ? (
                          <span className={styles.change} data-direction={entry.direction}>
                            <span aria-hidden="true">
                              {DIRECTION_MARK[entry.direction]} {entry.changeText}
                            </span>
                            <span className={styles.visuallyHidden}>
                              {DIRECTION_WORD[entry.direction]}, {entry.changeText}
                            </span>
                          </span>
                        ) : (
                          <span className={styles.muted}>–</span>
                        )}
                      </td>
                    </>
                  ) : (
                    <td colSpan={2} className={styles.muted}>
                      kuzatuv yo‘q
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

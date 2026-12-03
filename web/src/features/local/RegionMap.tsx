/**
 * The national heat view: the 14 units of Uzbekistan coloured by one value per region (SOATO code, as narx.stat.uz
 * `viloyat_saoto`), a legend, and a ranked table that is both the keyboard path and the view without WebGL. Every value
 * and text comes from the host, which reads it from an analytics service; this component only ranks and colours them.
 * MapLibre loads in a lazy chunk; import this module from lazy pages only. No frame or title chrome: the host places it
 * in its own panel; `title` is the accessible name and the table caption. The map's height is the host's
 * `--region-map-height` (default 16rem, 26rem from 768 px). Hosts whose rows carry server region ids key `values` with
 * `soatoByRegionId` (regions.ts).
 */
import { lazy, Suspense, useMemo, useRef, useState, type CSSProperties } from 'react'
import type { Provenance } from '../../api/generated/contracts'
import { Notice, Skeleton } from '../../design-system/components'
import { DataClassBadge } from '../shared/DataClassBadge'
import { DIRECTION_MARK, DIRECTION_WORD } from './format'
import { BoundaryAttribution, MapBoundary } from './mapSupport'
import { webglAvailable } from './webgl'
import { LEVEL_CLASSES, levelClasses } from './model'
import { swatchBackground } from './spatial/ramps'
import { DIVERGING_CLASSES, divergingClasses } from './spatial/scales'
import type { CanvasRegion } from './RegionMapCanvas'
import { UZBEKISTAN_REGIONS, regionBySoato, type RegionKey } from './regions'
import styles from './Local.module.css'

const RegionMapCanvas = lazy(() => import('./RegionMapCanvas'))

export interface RegionValue {
  /** For the colour scale and the ranking. Leave a region without a value out of `values` (it shows «kuzatuv yo‘q»
   * and cannot be selected); a non-finite value is treated the same way. */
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
  /** The value's name and unit; no unit when the map has no values (a region chooser). */
  legend: { label: string; unit?: string }
  selected?: string | null
  onSelect?: (soato: string) => void
  /** The values' data class (one class per map). */
  dataClass: Provenance
  /** Where the ranked table goes: below the map (default), or beside it from 1280 px. */
  tableLayout?: 'below' | 'side'
  /** Every region can be chosen, with or without a value (a host that opens a region's districts). Default: only a
   * region with a value. */
  selectWithoutValue?: boolean
  /** `sequential` (default): levels, equal steps between the shown minimum and maximum. `diverging`: signed values in
   * graded steps a side (spatial/scales.ts), zero alone in the middle, ± `bound` at the ends. */
  scale?: 'sequential' | 'diverging'
  /** Diverging only: a fixed bound for the steps (a series-wide domain, so colours compare across periods); default the
   * shown values' largest absolute value. */
  bound?: number | null
  /** The words for a region without a value, in the legend, the tooltip and the table (default «kuzatuv yo‘q»). */
  missingLabel?: string
  /** Lines under the legend: the method and the scale's scope. */
  notes?: readonly string[]
  /** The table's change column (default shown); off when the value itself is the change. */
  changeColumn?: boolean
  /** A region another view hovers (the terminal's shared hover): outlined on the map, its row marked. */
  hovered?: string | null
  /** The region under the pointer, on the map or its table row (null when it leaves), once per change. */
  onHoverRegion?: (soato: string | null) => void
}

interface Ranked {
  key: RegionKey
  entry: RegionValue | null
}

/** The pointer tooltip's anchor: it opens toward the frame's centre, so it is never cut at the frame's edge. */
interface Hover {
  soato: string
  x: number
  y: number
  width: number
  height: number
}

export function RegionMap({
  values,
  title,
  legend,
  selected = null,
  onSelect,
  dataClass,
  tableLayout = 'below',
  selectWithoutValue = false,
  scale = 'sequential',
  bound = null,
  missingLabel = 'kuzatuv yo‘q',
  notes = [],
  changeColumn = true,
  hovered: hoveredElsewhere = null,
  onHoverRegion,
}: RegionMapProps) {
  const [failure, setFailure] = useState<string | null>(() => (webglAvailable() ? null : 'Bu brauzerda WebGL yo‘q.'))
  const [verified, setVerified] = useState<boolean | null | undefined>(undefined)
  const [hover, setHover] = useState<Hover | null>(null)
  // The table row under the pointer and the row button with keyboard focus, kept apart so that the pointer crossing
  // a row does not clear the keyboard's highlight on the map. The pointer wins while it is over a row.
  const [hoverRow, setHoverRow] = useState<string | null>(null)
  const [focusRow, setFocusRow] = useState<string | null>(null)
  const frame = useRef<HTMLDivElement>(null)
  const shared = useRef<string | null>(null)
  const shareHover = (soato: string | null) => {
    if (shared.current === soato) return
    shared.current = soato
    onHoverRegion?.(soato)
  }

  const { regions, ranked, extremes, unmatched, selectable } = useMemo(() => {
    const usable = new Map([...values].filter(([soato, v]) => regionBySoato(soato) && Number.isFinite(v.value)))
    const numbers = new Map([...usable].map(([soato, v]) => [soato, v.value]))
    const { classes } = scale === 'diverging' ? divergingClasses(numbers, bound) : levelClasses(numbers)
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
    const withValue = ranked.filter((r) => r.entry)
    const extremes = withValue.length ? { max: withValue[0].entry!.text, min: withValue.at(-1)!.entry!.text } : null
    const unmatched = [...values.keys()].filter((soato) => !regionBySoato(soato)).length
    const selectable = new Set(selectWithoutValue ? UZBEKISTAN_REGIONS.map((r) => r.soato) : usable.keys())
    return { regions, ranked, extremes, unmatched, selectable }
  }, [values, selectWithoutValue, scale, bound])

  const hovered = hover ? ranked.find((r) => r.key.soato === hover.soato) : undefined
  const unselectRow = (setter: typeof setHoverRow, soato: string) => setter((current) => (current === soato ? null : current))

  return (
    <div className={styles.regionHost}>
      <section className={styles.regionMap} aria-label={title} data-layout={tableLayout}>
        <div className={styles.regionMain}>
        {failure ? (
          <Notice tone="info" title="Xarita ko‘rsatilmadi" live="off">
            {failure} Jadval xuddi shu qiymatlar va tanlov bilan ishlaydi.
          </Notice>
        ) : (
          <div className={styles.regionFrame} ref={frame}>
            <MapBoundary onError={() => setFailure('Xarita moduli yuklanmadi.')}>
              <Suspense fallback={<Skeleton shape="block" height="100%" />}>
                <RegionMapCanvas
                  regions={regions}
                  selected={selected}
                  focused={hoverRow ?? focusRow ?? hoveredElsewhere}
                  // As in the table: only a region with a value can be selected, unless the host opens every region.
                  onSelect={(soato) => {
                    if (selectable.has(soato)) onSelect?.(soato)
                  }}
                  onHover={(soato, point) => {
                    const el = frame.current
                    setHover(soato && point && el ? { soato, ...point, width: el.clientWidth, height: el.clientHeight } : null)
                    shareHover(soato)
                  }}
                  onFailure={setFailure}
                  onVerified={setVerified}
                  scale={scale}
                />
              </Suspense>
            </MapBoundary>
            {hover && hovered ? (
              // Pointer-only: the table carries the same name, value and change for everyone.
              <div className={styles.regionTooltip} style={tooltipPosition(hover)} aria-hidden="true">
                <strong>{hovered.key.label}</strong>
                <span>{hovered.entry ? hovered.entry.text : missingLabel}</span>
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
          <div className={styles.legend} data-scale={scale}>
            <span className={styles.legendTitle}>
              {legend.label}
              {legend.unit ? `, ${legend.unit}` : ''}
            </span>
            <span className={styles.legendScale} aria-hidden="true">
              {Array.from({ length: scale === 'diverging' ? DIVERGING_CLASSES : LEVEL_CLASSES }, (_, i) => (
                <span key={i} className={styles.legendSwatch} style={{ background: swatchBackground(scale, i) }} />
              ))}
            </span>
            {extremes ? (
              <span className={styles.legendRange}>
                {extremes.min} – {extremes.max}
              </span>
            ) : null}
            <span className={styles.legendNoData}>
              <span className={styles.legendHatch} aria-hidden="true" /> {missingLabel}
            </span>
          </div>
          <BoundaryAttribution what="Viloyat chegaralari" verified={verified} />
        </div>
        {notes.map((line) => (
          <p key={line} className={styles.caption}>
            {line}
          </p>
        ))}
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
                {changeColumn ? (
                  <th scope="col" className={styles.num}>
                    O‘zgarish
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {ranked.map(({ key, entry }) => {
                const isSelected = key.soato === selected
                const name =
                  selectable.has(key.soato) && onSelect ? (
                    <button
                      type="button"
                      className={styles.rowButton}
                      aria-pressed={isSelected}
                      onClick={() => onSelect(key.soato)}
                      onFocus={() => setFocusRow(key.soato)}
                      onBlur={() => unselectRow(setFocusRow, key.soato)}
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
                    data-hovered={key.soato === hoveredElsewhere || undefined}
                    onPointerEnter={() => {
                      setHoverRow(key.soato)
                      shareHover(key.soato)
                    }}
                    onPointerLeave={() => {
                      unselectRow(setHoverRow, key.soato)
                      shareHover(null)
                    }}
                  >
                    <th scope="row">{name}</th>
                    {entry ? (
                      <>
                        <td className={styles.num}>{entry.text}</td>
                        {changeColumn ? (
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
                        ) : null}
                      </>
                    ) : (
                      <td colSpan={changeColumn ? 2 : 1} className={styles.muted}>
                        {missingLabel}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

const TOOLTIP_GAP = 12

function tooltipPosition({ x, y, width, height }: Hover): CSSProperties {
  return {
    ...(x > width / 2 ? { right: width - x + TOOLTIP_GAP } : { left: x + TOOLTIP_GAP }),
    ...(y > height / 2 ? { bottom: height - y + TOOLTIP_GAP } : { top: y + TOOLTIP_GAP }),
  }
}

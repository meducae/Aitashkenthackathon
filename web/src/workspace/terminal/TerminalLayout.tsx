/**
 * The terminal composition every mode shares (directive 11 §6): a toolbar (title, mode switch, the mode's controls),
 * the market ticker, a market watch on the left, a dominant canvas, a resizable chart and replay dock under it and a
 * contextual inspector on the right.
 *
 * - Desktop (from 1280 px): one screen, no page scroll; the watch, dock and inspector fold and resize (drag or keys)
 *   within a share of the terminal, so the canvas stays dominant; the canvas and dock fill the window on demand. Sizes
 *   and folds are kept per browser; the inspector starts folded under 1440 px until the analyst opens it.
 * - Tablet (768-1279 px): canvas and dock full width, then the watch and inspector side by side; the page scrolls.
 * - Phone (under 768 px): one panel at a time, chosen from a segmented control; the canvas first.
 *
 * A mode passes only the panels it has; a missing panel takes no space.
 */
import { useEffect, useId, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from 'react'
import { IconButton, SegmentedControl } from '../../design-system/components'
import { ModeSwitch } from './ModeSwitch'
import { LIMITS, clampSize, maxSize, useTerminalLayoutPrefs, type FoldablePanel, type SizedPanel } from './layoutPrefs'
import { Splitter } from './Splitter'
import styles from './TerminalLayout.module.css'

export interface TerminalSlot {
  /** The panel's heading (one or two words). */
  title: string
  content: ReactNode
  /** One short line beside the title: what the panel shows (a product, a region, a period). */
  subject?: ReactNode
  /** Controls of the panel itself, before its fold and fullscreen buttons. */
  actions?: ReactNode
  /** Nothing to show yet (no selection it can use): starts folded until the analyst opens it. */
  idle?: boolean
}

export interface TerminalLayoutProps {
  /** The page's heading (h1). */
  title: string
  /** The mode's own controls in the toolbar (range, market type, data origin). */
  controls?: ReactNode
  ticker?: ReactNode
  watch?: TerminalSlot
  canvas: TerminalSlot
  dock?: TerminalSlot
  inspector?: TerminalSlot
}

type PanelId = 'watch' | 'canvas' | 'dock' | 'inspector'

/** Whether the window is at least 1440 px wide (where the inspector opens by default). */
function useWide(): boolean {
  return useSyncExternalStore(
    (notify) => {
      window.addEventListener('resize', notify)
      return () => window.removeEventListener('resize', notify)
    },
    () => window.innerWidth >= 1440,
    () => true,
  )
}

/** The terminal's own size, measured; 0 until known (the limits then apply alone). */
function useSize(ref: React.RefObject<HTMLElement | null>): { width: number; height: number } {
  const [size, setSize] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const el = ref.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      setSize((prev) => (prev.width === Math.round(width) && prev.height === Math.round(height) ? prev : { width: Math.round(width), height: Math.round(height) }))
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [ref])
  return size
}

export function TerminalLayout({ title, controls, ticker, watch, canvas, dock, inspector }: TerminalLayoutProps) {
  const [prefs, setPrefs] = useTerminalLayoutPrefs()
  const root = useRef<HTMLDivElement>(null)
  const size = useSize(root)
  const wide = useWide()
  const [resizing, setResizing] = useState(false)
  const [phonePanel, setPhonePanel] = useState<PanelId>('canvas')
  const id = useId()
  const panelId = (p: PanelId) => `${id}-${p}`

  const slots: [PanelId, TerminalSlot | undefined][] = [
    ['canvas', canvas],
    ['dock', dock],
    ['watch', watch],
    ['inspector', inspector],
  ]
  const present = slots.filter((s): s is [PanelId, TerminalSlot] => s[1] !== undefined)
  const shownOnPhone = present.some(([p]) => p === phonePanel) ? phonePanel : 'canvas'

  const idle = (p: FoldablePanel): boolean => ({ watch, dock, inspector })[p]?.idle === true
  const folded = (p: FoldablePanel): boolean => prefs.folded[p] ?? ((p === 'inspector' && !wide) || idle(p))
  const fold = (p: FoldablePanel) => setPrefs((prev) => ({ ...prev, folded: { ...prev.folded, [p]: !folded(p) } }))
  const resize = (p: SizedPanel) => (value: number) => setPrefs((prev) => ({ ...prev, [p]: clampSize(p, value) }))
  // The size shown: the stored one, within the share of this terminal a panel may take.
  const cap = (p: SizedPanel) => maxSize(p, p === 'dock' ? size.height : size.width)
  const shown = (p: SizedPanel) => Math.min(prefs[p], cap(p))

  const style = {
    '--terminal-watch': `${shown('watch')}px`,
    '--terminal-inspector': `${shown('inspector')}px`,
    '--terminal-dock': `${shown('dock')}px`,
  } as CSSProperties

  const splitter = (p: SizedPanel, label: string, orientation: 'vertical' | 'horizontal', direction: 1 | -1) =>
    folded(p) ? null : (
      <Splitter
        label={label}
        controls={panelId(p)}
        orientation={orientation}
        direction={direction}
        value={shown(p)}
        min={LIMITS[p].min}
        max={cap(p)}
        initial={LIMITS[p].initial}
        onChange={resize(p)}
        onDragging={setResizing}
      />
    )

  return (
    <div
      ref={root}
      className={styles.terminal}
      style={style}
      data-terminal
      data-watch={watch ? (folded('watch') ? 'folded' : 'open') : undefined}
      data-inspector={inspector ? (folded('inspector') ? 'folded' : 'open') : undefined}
      data-dock={dock ? (folded('dock') ? 'folded' : 'open') : undefined}
      data-resizing={resizing || undefined}
      data-phone-panel={shownOnPhone}
    >
      <div className={styles.toolbar}>
        <h1 className={styles.title}>{title}</h1>
        <ModeSwitch />
        {controls && <div className={styles.controls}>{controls}</div>}
      </div>
      {ticker && <div className={styles.ticker}>{ticker}</div>}
      {present.length > 1 && (
        <SegmentedControl
          label="Ko‘rsatiladigan panel"
          size="sm"
          className={styles.phoneSwitch}
          options={present.map(([p, slot]) => ({ id: p, label: slot.title }))}
          value={shownOnPhone}
          onChange={setPhonePanel}
        />
      )}
      {watch && (
        <Panel area="watch" id={panelId('watch')} slot={watch} folded={folded('watch')} onFold={() => fold('watch')} />
      )}
      {watch && <div className={styles.splitWatch}>{splitter('watch', 'Kuzatuv paneli kengligi', 'vertical', 1)}</div>}
      <Panel area="canvas" id={panelId('canvas')} slot={canvas} fullscreen />
      {dock && <div className={styles.splitDock}>{splitter('dock', 'Pastki panel balandligi', 'horizontal', -1)}</div>}
      {dock && (
        <Panel area="dock" id={panelId('dock')} slot={dock} folded={folded('dock')} onFold={() => fold('dock')} fullscreen />
      )}
      {inspector && (
        <div className={styles.splitInspector}>{splitter('inspector', 'Inspektor kengligi', 'vertical', -1)}</div>
      )}
      {inspector && (
        <Panel
          area="inspector"
          id={panelId('inspector')}
          slot={inspector}
          folded={folded('inspector')}
          onFold={() => fold('inspector')}
          landmark
        />
      )}
    </div>
  )
}

const FOLD_LABELS: Record<FoldablePanel, [fold: string, unfold: string]> = {
  watch: ['Panelni yig‘ish', 'Panelni ochish'],
  dock: ['Panelni yig‘ish', 'Panelni ochish'],
  inspector: ['Inspektorni yig‘ish', 'Inspektorni ochish'],
}

const FOLD_ICONS: Record<FoldablePanel, [folded: 'chevron-right' | 'chevron-left' | 'chevron-up' | 'chevron-down', open: 'chevron-right' | 'chevron-left' | 'chevron-up' | 'chevron-down']> = {
  watch: ['chevron-right', 'chevron-left'],
  dock: ['chevron-up', 'chevron-down'],
  inspector: ['chevron-left', 'chevron-right'],
}

function Panel({
  area,
  id,
  slot,
  folded = false,
  onFold,
  fullscreen = false,
  landmark = false,
}: {
  area: PanelId
  id: string
  slot: TerminalSlot
  folded?: boolean
  onFold?: () => void
  fullscreen?: boolean
  landmark?: boolean
}) {
  const headingId = `${id}-title`
  const [maximised, setMaximised] = useMaximised()
  const foldable = area === 'watch' || area === 'dock' || area === 'inspector'
  const Tag = landmark ? 'aside' : 'section'
  return (
    <Tag
      id={id}
      className={styles.panel}
      data-area={area}
      data-folded={folded || undefined}
      data-maximised={maximised || undefined}
      aria-labelledby={headingId}
    >
      <header className={styles.panelHead}>
        <h2 id={headingId} className={styles.panelTitle}>
          {slot.title}
        </h2>
        {/* Subject and actions stay in the document when folded; CSS hides them on screens where folding applies, so a
            phone (where it does not) keeps them. */}
        {slot.subject && <span className={styles.panelSubject}>{slot.subject}</span>}
        <span className={styles.panelActions}>
          {slot.actions && <span className={styles.slotActions}>{slot.actions}</span>}
          {fullscreen && (
            <span className={styles.fullscreenButton}>
              <IconButton
                size="sm"
                variant="tertiary"
                icon={maximised ? 'collapse' : 'fullscreen'}
                label={maximised ? 'Oynani kichraytirish' : 'Oyna bo‘ylab ochish'}
                aria-pressed={maximised}
                onPress={() => setMaximised(!maximised)}
              />
            </span>
          )}
          {foldable && onFold && !maximised && (
            <span className={styles.foldButton}>
              <IconButton
                size="sm"
                variant="tertiary"
                icon={FOLD_ICONS[area][folded ? 0 : 1]}
                label={FOLD_LABELS[area][folded ? 1 : 0]}
                aria-expanded={!folded}
                aria-controls={`${id}-body`}
                onPress={onFold}
              />
            </span>
          )}
        </span>
      </header>
      <div id={`${id}-body`} className={styles.panelBody} hidden={folded && !maximised}>
        {slot.content}
      </div>
    </Tag>
  )
}

/**
 * A panel filling the window over the page (the canvas or the dock, for a closer look). The page behind does not
 * scroll; Escape (unless something inside handled it first) or the same button returns. Not the browser's fullscreen:
 * React Aria's popovers, menus and tooltips render at the end of the body and would be hidden behind it.
 */
function useMaximised(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(false)
  useEffect(() => {
    if (!on) return
    const root = document.documentElement
    const overflow = root.style.overflow
    root.style.overflow = 'hidden'
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) setOn(false)
    }
    document.addEventListener('keydown', onKey)
    return () => {
      root.style.overflow = overflow
      document.removeEventListener('keydown', onKey)
    }
  }, [on])
  return [on, setOn]
}

/**
 * The terminal composition every mode shares (directive 11 §6): a toolbar (title, mode switch, the mode's controls),
 * the market ticker, a market watch on the left, a dominant canvas, a resizable chart and replay dock under it and a
 * contextual inspector on the right.
 *
 * - Desktop (from 1280 px): one screen, no page scroll; the watch, dock and inspector fold and resize (drag or keys),
 *   the canvas and dock go fullscreen. Sizes and folds are kept per browser.
 * - Tablet (768-1279 px): canvas and dock full width, then the watch and inspector side by side; the page scrolls.
 * - Phone (under 768 px): one panel at a time, chosen from a segmented control; the canvas first.
 *
 * A mode passes only the panels it has; a missing panel takes no space.
 */
import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { IconButton, SegmentedControl } from '../../design-system/components'
import { ModeSwitch } from './ModeSwitch'
import { LIMITS, clampSize, useTerminalLayoutPrefs, type FoldablePanel, type SizedPanel } from './layoutPrefs'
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

export function TerminalLayout({ title, controls, ticker, watch, canvas, dock, inspector }: TerminalLayoutProps) {
  const [prefs, setPrefs] = useTerminalLayoutPrefs()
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

  const fold = (p: FoldablePanel) => setPrefs((prev) => ({ ...prev, folded: { ...prev.folded, [p]: !prev.folded[p] } }))
  const resize = (p: SizedPanel) => (value: number) => setPrefs((prev) => ({ ...prev, [p]: clampSize(p, value) }))
  const folded = (p: FoldablePanel) => prefs.folded[p]

  const style = {
    '--terminal-watch': `${prefs.watch}px`,
    '--terminal-inspector': `${prefs.inspector}px`,
    '--terminal-dock': `${prefs.dock}px`,
  } as CSSProperties

  const splitter = (p: SizedPanel, label: string, orientation: 'vertical' | 'horizontal', direction: 1 | -1) =>
    folded(p) ? null : (
      <Splitter
        label={label}
        controls={panelId(p)}
        orientation={orientation}
        direction={direction}
        value={prefs[p]}
        min={LIMITS[p].min}
        max={LIMITS[p].max}
        initial={LIMITS[p].initial}
        onChange={resize(p)}
        onDragging={setResizing}
      />
    )

  return (
    <div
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
  const ref = useRef<HTMLElement>(null)
  const headingId = `${id}-title`
  const [isFull, toggleFull] = useFullscreen(ref)
  const foldable = area === 'watch' || area === 'dock' || area === 'inspector'
  const Tag = landmark ? 'aside' : 'section'
  return (
    <Tag
      ref={ref}
      id={id}
      className={styles.panel}
      data-area={area}
      data-folded={folded || undefined}
      data-maximised={isFull === 'css' || undefined}
      aria-labelledby={headingId}
    >
      <header className={styles.panelHead}>
        <h2 id={headingId} className={styles.panelTitle}>
          {slot.title}
        </h2>
        {slot.subject && !folded && <span className={styles.panelSubject}>{slot.subject}</span>}
        <span className={styles.panelActions}>
          {!folded && slot.actions}
          {fullscreen && !folded && (
            <IconButton
              size="sm"
              variant="tertiary"
              icon={isFull ? 'collapse' : 'fullscreen'}
              label={isFull ? 'To‘liq ekrandan chiqish' : 'To‘liq ekran'}
              onPress={toggleFull}
            />
          )}
          {foldable && onFold && (
            <IconButton
              size="sm"
              variant="tertiary"
              icon={FOLD_ICONS[area][folded ? 0 : 1]}
              label={FOLD_LABELS[area][folded ? 1 : 0]}
              aria-expanded={!folded}
              aria-controls={`${id}-body`}
              onPress={onFold}
            />
          )}
        </span>
      </header>
      <div id={`${id}-body`} className={styles.panelBody} hidden={folded}>
        {slot.content}
      </div>
    </Tag>
  )
}

/**
 * The browser's fullscreen for a panel where it exists; otherwise (iOS Safari) the panel fills the window over the
 * page until Escape or the same button. Returns the current form: 'native', 'css' or false.
 */
function useFullscreen(ref: React.RefObject<HTMLElement | null>): ['native' | 'css' | false, () => void] {
  const [state, setState] = useState<'native' | 'css' | false>(false)
  useEffect(() => {
    const onChange = () => setState(document.fullscreenElement === ref.current && ref.current ? 'native' : false)
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [ref])
  useEffect(() => {
    if (state !== 'css') return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setState(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [state])
  const toggle = () => {
    const el = ref.current
    if (!el) return
    if (state === 'native') void document.exitFullscreen?.()
    else if (state === 'css') setState(false)
    else if (document.fullscreenEnabled && el.requestFullscreen) el.requestFullscreen().catch(() => setState('css'))
    else setState('css')
  }
  return [state, toggle]
}

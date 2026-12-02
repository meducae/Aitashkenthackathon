/**
 * The one ECharts host. Owns init, resize, theme, reduced motion, events and disposal; callers pass an option.
 *
 * - `notMerge` defaults to false so a data update animates from the previous state (same series identities)
 *   instead of replaying an entrance animation on every filter change. Series, axes and data zoom are replace-merged
 *   by id (REPLACE_MERGE): what the new option still has morphs, what it no longer has is removed. Builders give those
 *   components stable ids (see buildOption); without ids they are recreated, which is correct but not animated.
 * - Reduced motion (OS or user setting) turns animation off entirely.
 * - The container has a fixed height so streaming or loading never shifts the layout.
 */
import { useEffect, useEffectEvent, useRef, type CSSProperties } from 'react'
import { MOTION_MS, prefersReducedMotion } from '../design-system/motion'
import { echarts, type ChartOption, type ECharts } from './echarts'
import { baseOption, readTheme, type ChartTheme } from './theme'

/** Component types whose old instances must not survive an update that no longer lists them. */
export const REPLACE_MERGE = ['series', 'xAxis', 'yAxis', 'dataZoom', 'visualMap'] as const

export interface ChartEvents {
  click?: (params: unknown, chart: ECharts) => void
  dataZoom?: (params: unknown, chart: ECharts) => void
  legendSelectChanged?: (params: unknown, chart: ECharts) => void
}

export interface ChartProps {
  /** Build the option from the resolved theme and the base option (typography, tooltip, animation). */
  build: (theme: ChartTheme, base: object) => ChartOption | object
  height?: number | string
  ariaLabel: string
  events?: ChartEvents
  notMerge?: boolean
  renderer?: 'canvas' | 'svg'
  className?: string
  style?: CSSProperties
  onReady?: (chart: ECharts) => void
  /** Dependencies that should trigger a rebuild of the option. */
  deps: readonly unknown[]
}

export function Chart({ build, height = 320, ariaLabel, events, notMerge = false, renderer = 'canvas', className, style, onReady, deps }: ChartProps) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)
  // Effect events always see the latest props without re-running the effects that use them.
  const buildLatest = useEffectEvent((theme: ChartTheme, base: object) => build(theme, base))
  const onClick = useEffectEvent((p: unknown, c: ECharts) => events?.click?.(p, c))
  const onZoom = useEffectEvent((p: unknown, c: ECharts) => events?.dataZoom?.(p, c))
  const onLegend = useEffectEvent((p: unknown, c: ECharts) => events?.legendSelectChanged?.(p, c))
  const onReadyLatest = useEffectEvent((c: ECharts) => onReady?.(c))

  useEffect(() => {
    const node = el.current
    if (!node) return
    const instance = echarts.init(node, undefined, { renderer })
    chart.current = instance
    const handlers: [string, (p: unknown) => void][] = [
      ['click', (p) => onClick(p, instance)],
      ['datazoom', (p) => onZoom(p, instance)],
      ['legendselectchanged', (p) => onLegend(p, instance)],
    ]
    handlers.forEach(([name, fn]) => instance.on(name, fn))
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(node)
    onReadyLatest(instance)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [renderer])

  useEffect(() => {
    const instance = chart.current
    const node = el.current
    if (!instance || !node) return
    const theme = readTheme(node)
    const animate = !prefersReducedMotion()
    const option = buildLatest(theme, baseOption(theme, animate, MOTION_MS.chart))
    instance.setOption(option as ChartOption, notMerge ? { notMerge: true } : { replaceMerge: [...REPLACE_MERGE], lazyUpdate: false })
    // `deps` is the caller's declaration of what the option depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notMerge, ...deps])

  return (
    <div
      ref={el}
      role="img"
      aria-label={ariaLabel}
      className={className}
      style={{ width: '100%', height, ...style }}
    />
  )
}

/**
 * Chart theme from design tokens. Colours, type and lines are read from the chart container's computed style, so a
 * chart inside a compact or future dark surface follows that surface. No colour is hard-coded here.
 */
export interface ChartTheme {
  font: string
  text: string
  textMuted: string
  grid: string
  axis: string
  crosshair: string
  background: string
  tooltipBg: string
  tooltipText: string
  tooltipBorder: string
  categorical: string[]
  /** scenario: a simulated or estimated path, always in the simulation violet (and dashed by buildOption). */
  roles: { primary: string; group: string; control: string; benchmark: string; muted: string; scenario?: string }
  up: string
  down: string
  critical: string
  warning: string
  sequential: [string, string]
}

const CATEGORICAL = 8

export function readTheme(el: Element): ChartTheme {
  const css = getComputedStyle(el)
  const v = (name: string, fallback = '') => css.getPropertyValue(name).trim() || fallback
  const categorical = Array.from({ length: CATEGORICAL }, (_, i) => v(`--tz-chart-cat-${i + 1}`)).filter(Boolean)
  return {
    font: v('--tz-font-sans', 'sans-serif'),
    text: v('--tz-color-ink'),
    textMuted: v('--tz-chart-axis-text', v('--tz-color-ink-3')),
    grid: v('--tz-chart-grid'),
    axis: v('--tz-color-border-strong'),
    crosshair: v('--tz-chart-crosshair'),
    background: v('--tz-chart-bg'),
    tooltipBg: v('--tz-color-surface'),
    tooltipText: v('--tz-color-ink'),
    tooltipBorder: v('--tz-color-border-strong'),
    categorical,
    roles: {
      primary: v('--tz-chart-role-primary'),
      group: v('--tz-chart-role-group'),
      control: v('--tz-chart-role-control'),
      benchmark: v('--tz-chart-role-benchmark'),
      muted: v('--tz-chart-role-muted'),
      scenario: v('--tz-chart-sim'),
    },
    up: v('--tz-chart-up'),
    down: v('--tz-chart-down'),
    critical: v('--tz-color-critical'),
    warning: v('--tz-color-warning-fill'),
    sequential: [v('--tz-chart-seq-low'), v('--tz-chart-seq-high')],
  }
}

/** Base option shared by every chart: typography, tooltip and axis styling. */
export function baseOption(theme: ChartTheme, animate: boolean, durationMs: number) {
  return {
    animation: animate,
    animationDuration: animate ? durationMs : 0,
    animationDurationUpdate: animate ? durationMs : 0,
    animationEasing: 'cubicOut',
    animationEasingUpdate: 'cubicOut',
    color: theme.categorical,
    backgroundColor: 'transparent',
    textStyle: { fontFamily: theme.font, color: theme.text, fontSize: 12 },
    // ECharts' aria writes its own English description ("This is a chart…") into the container's aria-label. The
    // accessible name is the caller's Uzbek title and summary on <Chart>'s role="img" element, so ECharts' is off.
    aria: { enabled: false },
    tooltip: {
      backgroundColor: theme.tooltipBg,
      borderColor: theme.tooltipBorder,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: theme.tooltipText, fontFamily: theme.font, fontSize: 12 },
      extraCssText: 'box-shadow:none;border-radius:6px;',
      confine: true,
    },
  }
}

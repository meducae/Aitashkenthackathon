/**
 * Renders a chart descriptor (chart.v1) against its result table. Used by the dashboard and the AI analyst alike,
 * so the same result always looks the same. A descriptor that does not fit its result shows the reason instead of
 * a misleading chart.
 */
import { useMemo } from 'react'
import type { ChartDescriptor } from '../api/generated/contracts'
import { Chart, type ChartEvents } from './Chart'
import { buildOption, ChartBuildError, type TableLike } from './buildOption'
import styles from './ResultChart.module.css'

export interface ResultChartProps {
  descriptor: ChartDescriptor
  table: TableLike
  height?: number
  events?: ChartEvents
}

export function ResultChart({ descriptor, table, height = 320, events }: ResultChartProps) {
  const problem = useMemo(() => {
    try {
      // Validate column references up front with a neutral theme; the real build happens inside <Chart>.
      const probe = { font: '', text: '', textMuted: '', grid: '', axis: '', crosshair: '', background: '', tooltipBg: '', tooltipText: '', tooltipBorder: '', categorical: ['#000'], roles: { primary: '', group: '', control: '', benchmark: '', muted: '' }, up: '', down: '', critical: '', warning: '', sequential: ['', ''] as [string, string] }
      if (descriptor.chart_type !== 'heatmap') buildOption(descriptor, table, probe, {})
      return null
    } catch (error) {
      return error instanceof ChartBuildError ? error.message : 'Grafikni chizib bo‘lmadi.'
    }
  }, [descriptor, table])

  if (problem) {
    return (
      <div className={styles.problem} role="alert">
        <strong>Grafik ko‘rsatilmadi.</strong> {problem}
      </div>
    )
  }

  return (
    <Chart
      ariaLabel={descriptor.description ? `${descriptor.title}. ${descriptor.description}` : descriptor.title}
      height={height}
      events={events}
      build={(theme, base, size) => buildOption(descriptor, table, theme, base, size)}
      deps={[descriptor, table]}
    />
  )
}

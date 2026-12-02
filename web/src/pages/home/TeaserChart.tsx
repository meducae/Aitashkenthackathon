import { useMemo } from 'react'
import { Chart } from '../../charts/Chart'
import type { ChartTheme } from '../../charts/theme'
import { formatCompact, formatDate, formatMoney, formatMonth } from '../../lib/format'
import type { AnalyticResult } from '../../api/generated/openapi'
import { num, seriesRows } from './publicData'

/** Scenario against baseline on the same random numbers, with the scenario's 95% band. Simulated, labelled so. */
export default function TeaserChart({ result, title }: { result: AnalyticResult; title: string }) {
  const data = useMemo(() => {
    const table = result.tables?.find((t) => t.name === 'series')
    const col = (name: string) => table?.columns.find((c) => c.name === name)
    const rows = seriesRows(result)
    const lo = rows.map((r) => num(r.value_lo))
    const hi = rows.map((r) => num(r.value_hi))
    return {
      periods: rows.map((r) => String(r.period)),
      value: rows.map((r) => num(r.value)),
      baseline: rows.map((r) => num(r.baseline)),
      lo,
      width: lo.map((v, i) => (v === null || hi[i] === null ? null : (hi[i] as number) - v)),
      hasBand: lo.some((v) => v !== null),
      unit: col('value')?.unit ?? '',
      labels: { value: col('value')?.label_uz ?? 'Ssenariy', baseline: col('baseline')?.label_uz ?? 'Bazaviy' },
    }
  }, [result])

  const label = `Simulyatsiya: ${title}. ${data.labels.value} va ${data.labels.baseline}, ${formatDate(data.periods[0])} – ${formatDate(data.periods.at(-1))}.`

  const build = (theme: ChartTheme, base: object) => ({
    ...base,
    // ECharts' aria module writes the container's label; give it ours instead of its generated English summary.
    aria: { enabled: true, decal: { show: false }, label: { description: label } },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    legend: {
      top: 0,
      left: 0,
      textStyle: { color: theme.textMuted, fontFamily: theme.font, fontSize: 12 },
      data: [data.labels.value, data.labels.baseline],
    },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      formatter: (params: { dataIndex: number }[]) => {
        const i = params[0]?.dataIndex ?? 0
        return `Simulyatsiya · ${formatDate(data.periods[i])}<br/>${data.labels.value}: ${formatMoney(data.value[i], data.unit)}<br/>${data.labels.baseline}: ${formatMoney(data.baseline[i], data.unit)}`
      },
    },
    xAxis: {
      type: 'category',
      data: data.periods,
      boundaryGap: false,
      axisLine: { lineStyle: { color: theme.axis } },
      axisTick: { show: false },
      axisLabel: { color: theme.textMuted, hideOverlap: true, formatter: (v: string) => formatMonth(v) },
    },
    yAxis: {
      type: 'value',
      scale: true,
      splitNumber: 4,
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatCompact(v) },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [
      ...(data.hasBand
        ? [
            { id: 'lo', type: 'line', data: data.lo, stack: 'band', lineStyle: { opacity: 0 }, showSymbol: false, silent: true, tooltip: { show: false } },
            {
              id: 'band',
              type: 'line',
              data: data.width,
              stack: 'band',
              lineStyle: { opacity: 0 },
              areaStyle: { color: theme.roles.muted, opacity: 0.25 },
              showSymbol: false,
              silent: true,
              tooltip: { show: false },
            },
          ]
        : []),
      { id: 'value', name: data.labels.value, type: 'line', data: data.value, showSymbol: false, lineStyle: { width: 2, color: theme.warning }, itemStyle: { color: theme.warning } },
      {
        id: 'baseline',
        name: data.labels.baseline,
        type: 'line',
        data: data.baseline,
        showSymbol: false,
        lineStyle: { width: 1.5, type: 'dashed', color: theme.roles.muted },
        itemStyle: { color: theme.roles.muted },
      },
    ],
  })

  return (
    <Chart
      ariaLabel={label}
      height="100%"
      build={build}
      deps={[data]}
    />
  )
}

import { useMemo } from 'react'
import { Chart } from '../../charts/Chart'
import type { ChartTheme } from '../../charts/theme'
import { formatCompact, formatDate, formatMoney, formatMonth, formatNumber } from '../../lib/format'
import { columnUnit, num, seriesRows, type Comparison, type StoryStep } from './publicData'
import type { AnalyticResult } from '../../api/generated/openapi'

/**
 * The story chart: published daily minimum and maximum as two lines (gaps stay gaps), with the active beat marked.
 * Same series identities on every beat, so ECharts animates the marker between beats (static under reduced motion).
 */
export default function StoryChart({
  result,
  steps,
  compare,
  active,
  title,
}: {
  result: AnalyticResult
  steps: StoryStep[]
  compare: Comparison | null
  active: number
  title: string
}) {
  const data = useMemo(() => {
    const rows = seriesRows(result)
    const observed = rows.map((r) => Number(r.observations ?? 0) > 0)
    return {
      periods: rows.map((r) => String(r.period)),
      min: rows.map((r, i) => (observed[i] ? num(r.value_min) : null)),
      max: rows.map((r, i) => (observed[i] ? num(r.value_max) : null)),
      sellers: rows.map((r) => Number(r.entities ?? 0)),
      unit: columnUnit(result, 'value_min') ?? '',
      labels: {
        min: result.tables?.find((t) => t.name === 'series')?.columns.find((c) => c.name === 'value_min')?.label_uz ?? 'Minimal',
        max: result.tables?.find((t) => t.name === 'series')?.columns.find((c) => c.name === 'value_max')?.label_uz ?? 'Maksimal',
      },
    }
  }, [result])

  const step = steps[Math.min(active, steps.length - 1)]
  const shown = steps.slice(0, Math.min(active, steps.length - 1) + 1)
  const end = steps.at(-1)

  const label = `${title}: kunlik minimal va maksimal narx, ${formatDate(steps[0].period)} – ${formatDate(steps.at(-1)?.period)}. Belgilangan kun: ${formatDate(step.period)}.`

  const build = (theme: ChartTheme, base: object) => {
    const marker = {
      symbol: 'circle',
      symbolSize: 9,
      label: { show: false },
      itemStyle: { color: theme.roles.primary, borderColor: theme.background || theme.tooltipBg, borderWidth: 2 },
    }
    // The comparison span appears once the story reaches its end; the rest of the period once it reaches the last day.
    const areas: object[] = []
    if (compare && shown.some((s) => s.kind === 'compare_end')) {
      areas.push([
        { name: 'Bir xil sotuvchilar', xAxis: compare.start, itemStyle: { color: theme.grid, opacity: 0.55 } },
        { xAxis: compare.end },
      ])
    }
    if (compare && end && step.kind === 'end' && end.period !== compare.end) {
      areas.push([
        { name: 'Boshqa sotuvchilar tarkibi', xAxis: compare.end, itemStyle: { color: theme.warning, opacity: 0.18 } },
        { xAxis: end.period },
      ])
    }
    return {
      ...base,
      // ECharts' aria module writes the container's label; give it ours instead of its generated English summary.
      aria: { enabled: true, decal: { show: false }, label: { description: label } },
      grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      legend: {
        top: 0,
        left: 0,
        itemWidth: 18,
        itemHeight: 2,
        textStyle: { color: theme.textMuted, fontFamily: theme.font, fontSize: 12 },
        data: [data.labels.min, data.labels.max],
      },
      tooltip: {
        ...(base as { tooltip: object }).tooltip,
        trigger: 'axis',
        formatter: (params: { dataIndex: number }[]) => {
          const i = params[0]?.dataIndex ?? 0
          const lo = data.min[i]
          const hi = data.max[i]
          if (lo === null || hi === null) return `${formatDate(data.periods[i])}<br/>Kuzatuv yo‘q`
          return `${formatDate(data.periods[i])}<br/>${data.labels.min}: ${formatMoney(lo, data.unit)}<br/>${data.labels.max}: ${formatMoney(hi, data.unit)}<br/>${formatNumber(data.sellers[i])} sotuvchi`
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
        // The maximum first, so the minimum (the line the story talks about) is drawn on top where they meet.
        {
          id: 'max',
          name: data.labels.max,
          type: 'line',
          data: data.max,
          connectNulls: false,
          showSymbol: false,
          lineStyle: { width: 1.5, color: theme.roles.group, type: 'solid' },
          itemStyle: { color: theme.roles.group },
          markPoint: { data: [{ coord: [step.period, Number(step.max)], ...marker, itemStyle: { ...marker.itemStyle, color: theme.roles.group } }] },
        },
        {
          id: 'min',
          name: data.labels.min,
          type: 'line',
          data: data.min,
          connectNulls: false,
          showSymbol: false,
          lineStyle: { width: 2, color: theme.roles.primary },
          itemStyle: { color: theme.roles.primary },
          markPoint: { data: [{ coord: [step.period, Number(step.min)], ...marker }] },
          markLine: {
            symbol: 'none',
            silent: true,
            label: { formatter: formatDate(step.period), color: theme.text, fontFamily: theme.font, position: 'insideEndTop' },
            lineStyle: { color: theme.crosshair || theme.axis, type: 'dashed', width: 1 },
            data: [{ xAxis: step.period }],
          },
          markArea: {
            silent: true,
            label: { color: theme.textMuted, fontFamily: theme.font, fontSize: 11, position: 'insideTop' },
            data: areas,
          },
        },
      ],
    }
  }

  return (
    <Chart
      ariaLabel={label}
      height="100%"
      build={build}
      deps={[data, active, compare]}
    />
  )
}

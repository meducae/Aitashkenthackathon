// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { beforeAll, describe, expect, it } from 'vitest'
import { Chart } from './Chart'
import { baseOption, type ChartTheme } from './theme'

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
})

describe('Chart accessibility', () => {
  it('is one image named by the caller, even when an option turns ECharts aria on', () => {
    const label = 'Shakar narxi, so‘m/t. Haftalik mediana, 12 hafta.'
    render(
      <Chart
        renderer="svg"
        ariaLabel={label}
        deps={[]}
        build={(_theme, base) => ({
          ...base,
          aria: { enabled: true },
          xAxis: { type: 'category', data: ['1-hafta', '2-hafta'] },
          yAxis: { type: 'value' },
          series: [{ type: 'line', data: [100, 120] }],
        })}
      />,
    )
    const images = screen.getAllByRole('img')
    expect(images).toHaveLength(1)
    expect(images[0].getAttribute('aria-label')).toBe(label)
    expect(images[0].getAttribute('aria-label')).not.toMatch(/This is a chart/)
  })

  it('keeps ECharts aria off in the base option', () => {
    const theme = { categorical: [], font: 'Onest', text: '#111' } as unknown as ChartTheme
    expect((baseOption(theme, false, 0) as { aria: unknown }).aria).toEqual({ enabled: false })
  })
})

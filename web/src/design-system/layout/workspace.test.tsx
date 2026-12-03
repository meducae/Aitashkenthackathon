// @vitest-environment jsdom
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../testing/render'
import { Inspector, Kpi, KpiStrip, PageGrid, Panel, Region, WithInspector } from '.'

describe('workspace layout primitives', () => {
  it('lays regions on unequal spans of the page grid', () => {
    render(
      <PageGrid data-testid="grid">
        <Region span={8} rows={2} data-testid="main">
          a
        </Region>
        <Region span={4} spanMd={3} fill data-testid="side">
          b
        </Region>
      </PageGrid>,
    )
    const main = screen.getByTestId('main')
    expect(main.style.getPropertyValue('--tz-region-span')).toBe('8')
    expect(main.style.getPropertyValue('--tz-region-rows')).toBe('2')
    const side = screen.getByTestId('side')
    expect(side.style.getPropertyValue('--tz-region-span-md')).toBe('3')
    expect(side.hasAttribute('data-fill')).toBe(true)
  })

  it('names a titled panel by its heading and marks its level', () => {
    render(
      <Panel level="secondary" title="Hududlar" meta="2026-11-23 holatiga" actions={<button type="button">Eksport</button>}>
        jadval
      </Panel>,
    )
    const region = screen.getByRole('region', { name: 'Hududlar' })
    expect(region.getAttribute('data-level')).toBe('secondary')
    expect(within(region).getByRole('heading', { level: 2, name: 'Hududlar' })).toBeTruthy()
    expect(within(region).getByText('2026-11-23 holatiga')).toBeTruthy()
    expect(within(region).getByRole('button', { name: 'Eksport' })).toBeTruthy()
  })

  it('renders an untitled panel without a head, named only when given a label', () => {
    const { container } = render(<Panel level="utility">filtrlar</Panel>)
    expect(screen.queryByRole('region')).toBeNull()
    expect(container.querySelector('h2')).toBeNull()
    render(<Panel aria-label="Filtrlar">filtrlar</Panel>)
    expect(screen.getByRole('region', { name: 'Filtrlar' })).toBeTruthy()
  })

  it('labels simulation output on the panel itself', () => {
    render(
      <Panel title="Ssenariy" simulated>
        natija
      </Panel>,
    )
    const region = screen.getByRole('region', { name: 'Ssenariy' })
    expect(region.hasAttribute('data-simulated')).toBe(true)
    expect(within(region).getByText('Simulyatsiya')).toBeTruthy()
  })

  it('marks demo data with one small neutral badge on a panel and on a key figure', () => {
    render(
      <>
        <Panel title="Epizodlar" demo>
          jadval
        </Panel>
        <KpiStrip label="Holat">
          <Kpi label="Epizodlar" value="428" demo />
          <Kpi label="Tekshiruvlar" value="0" />
        </KpiStrip>
      </>,
    )
    const region = screen.getByRole('region', { name: 'Epizodlar' })
    expect(region.hasAttribute('data-demo')).toBe(true)
    // The word is visible; assistive technology also hears that it is not real market data.
    expect(within(region).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(region).getByText(/haqiqiy bozor maʼlumoti emas/)).toBeTruthy()
    const strip = screen.getByLabelText('Holat')
    const cells = within(strip).getAllByRole('term').map((t) => t.parentElement!)
    expect(within(cells[0]).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(cells[1]).queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('shows key figures with units and worded trends, and says when a figure is missing', () => {
    render(
      <KpiStrip label="Bozor holati">
        <Kpi label="Ochiq signallar" value="12" trend={{ direction: 'up', text: '+3 hafta ichida', tone: 'negative' }} alert />
        <Kpi label="Shakar, Toshkent" value="14 200" unit="so‘m/kg" meta="narx.stat.uz · 2026-11-23" />
        <Kpi label="Asosiy stavka" status="loading" />
        <Kpi label="Kunlik birja kuzatuvi" status="unavailable" unavailableText="Joriy snapshotda yo‘q" />
      </KpiStrip>,
    )
    const strip = screen.getByLabelText('Bozor holati')
    expect(strip.tagName).toBe('DL')
    const terms = within(strip).getAllByRole('term').map((t) => t.textContent)
    expect(terms).toEqual(['Ochiq signallar', 'Shakar, Toshkent', 'Asosiy stavka', 'Kunlik birja kuzatuvi'])
    expect(within(strip).getByText('+3 hafta ichida').closest('dd')?.getAttribute('data-tone')).toBe('negative')
    expect(within(strip).getByText('so‘m/kg')).toBeTruthy()
    expect(within(strip).getByText('Joriy snapshotda yo‘q')).toBeTruthy()
    const loading = within(strip).getByText('Asosiy stavka').parentElement!
    expect(loading.getAttribute('aria-busy')).toBe('true')
    expect(within(strip).getByText('Ochiq signallar').parentElement!.hasAttribute('data-alert')).toBe(true)
  })

  it('puts the inspector beside the analysis as a named complementary landmark', () => {
    render(
      <WithInspector inspector={<Inspector title="Dalillar" subject="E-0007 · 8–10-iyul">qatorlar</Inspector>}>
        <p>tahlil</p>
      </WithInspector>,
    )
    const aside = screen.getByRole('complementary', { name: 'Dalillar' })
    expect(within(aside).getByText('E-0007 · 8–10-iyul')).toBeTruthy()
    expect(aside.parentElement?.getAttribute('data-inspector')).toBe('default')
    // Its body scrolls on its own beside the analysis, so a keyboard user can reach and scroll it.
    const body = within(aside).getByRole('group', { name: 'Dalillar' })
    expect(body.tabIndex).toBe(0)
    expect(body.textContent).toBe('qatorlar')
  })
})

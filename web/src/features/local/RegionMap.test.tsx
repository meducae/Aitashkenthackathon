// @vitest-environment jsdom
import { configure, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { RegionMap, type RegionValue } from './RegionMap'
import type { RegionMapCanvasProps } from './RegionMapCanvas'
import { soatoByRegionId } from './regions'
import { webglAvailable } from './webgl'

// The canvas is a lazy chunk: on a loaded machine its import can take longer than the default second (as the page's).
configure({ asyncUtilTimeout: 5000 })

// jsdom has no WebGL; the canvas-path tests switch this on and get the stub canvas below instead of MapLibre.
vi.mock('./webgl', () => ({ webglAvailable: vi.fn(() => false) }))
vi.mock('./RegionMapCanvas', () => ({
  default: (props: RegionMapCanvasProps) => (
    <div data-testid="canvas" data-focused={props.focused ?? ''}>
      {props.regions.map((r) => (
        <button key={r.soato} type="button" onClick={() => props.onSelect(r.soato)}>
          {`xarita ${r.soato}`}
        </button>
      ))}
      <button type="button" onClick={() => props.onHover('1735', { x: 900, y: 50 })}>
        ustida 1735 yuqori o‘ngda
      </button>
      <button type="button" onClick={() => props.onHover('1712', { x: 100, y: 350 })}>
        ustida 1712 pastki chapda
      </button>
      <button type="button" onClick={() => props.onHover(null, null)}>
        chiqish
      </button>
    </div>
  ),
}))

afterEach(() => vi.mocked(webglAvailable).mockReturnValue(false))

// Values as a host would pass them (texts formatted by the host from a service's values).
const VALUES = new Map<string, RegionValue>([
  // Keyed from a server region id, as a host whose rows carry region ids would.
  [soatoByRegionId('toshkent_shahri')!, { value: 12419.26, text: '12 419', changeText: '+83', direction: 'up', note: '23-noyabr' }],
  ['1703', { value: 11850, text: '11 850', changeText: '0', direction: 'flat' }],
  ['1735', { value: 12990.5, text: '12 991', changeText: '−120', direction: 'down' }],
  ['9999', { value: 1, text: '1' }],
])

function renderMap(onSelect = vi.fn(), selected: string | null = null, tableLayout: 'below' | 'side' = 'below') {
  render(
    <RegionMap
      tableLayout={tableLayout}
      values={VALUES}
      title="Shakar · 25-noyabr 2026"
      legend={{ label: 'O‘rtacha narx', unit: 'so‘m/kg' }}
      selected={selected}
      onSelect={onSelect}
      dataClass="aggregated_observations"
    />,
  )
  return onSelect
}

describe('RegionMap', () => {
  it('without WebGL says so and ranks all 14 regions in the table, observed first, highest value first', () => {
    renderMap()
    expect(screen.getByText('Xarita ko‘rsatilmadi')).toBeTruthy()
    const table = screen.getByRole('table', { name: 'Shakar · 25-noyabr 2026' })
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(14)
    expect(rows.slice(0, 3).map((r) => within(r).getByRole('rowheader').textContent)).toEqual(['Qoraqalpog‘iston', 'Toshkent shahri', 'Andijon'])
    expect(rows[0].textContent).toContain('12 991')
    expect(rows[0].textContent).toContain('pasayish, −120')
    expect(rows[3].textContent).toContain('kuzatuv yo‘q')
  })

  it('gives the legend the extreme texts, the data class, the boundary attribution and the unmatched count', () => {
    renderMap()
    expect(screen.getByText('11 850 – 12 991')).toBeTruthy()
    expect(screen.getByText(/O‘rtacha narx, so‘m\/kg/)).toBeTruthy()
    expect(screen.getByText(/Viloyat chegaralari: © OpenStreetMap contributors/)).toBeTruthy()
    expect(screen.getByText(/1 ta qiymatning kodi viloyatlar ro‘yxatida yo‘q/)).toBeTruthy()
  })

  it('selects by the row buttons (keyboard path) and marks the selection', () => {
    const onSelect = renderMap(vi.fn(), '1726')
    const city = screen.getByRole('button', { name: 'Toshkent shahri' })
    expect(city.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Andijon' }))
    expect(onSelect).toHaveBeenCalledWith('1703')
    // Regions without a value are not selectable.
    expect(screen.queryByRole('button', { name: 'Navoiy' })).toBeNull()
  })

  it('keeps the table in the DOM in the side layout, and has no frame title of its own', () => {
    renderMap(vi.fn(), null, 'side')
    const section = screen.getByRole('region', { name: 'Shakar · 25-noyabr 2026' })
    expect(section.getAttribute('data-layout')).toBe('side')
    expect(within(section).getAllByRole('row')).toHaveLength(15)
    expect(within(section).queryByRole('heading')).toBeNull()
    expect(soatoByRegionId('qoraqalpogiston')).toBe('1735')
    expect(soatoByRegionId('nowhere')).toBeNull()
  })

  it('sits in its own host, the size container the layout rule reads, in both table layouts', () => {
    // The rule itself (side only when the host is at least 48rem wide) is checked in RegionMap.layout.test.ts.
    for (const layout of ['side', 'below'] as const) {
      const { unmount } = render(
        <RegionMap tableLayout={layout} values={VALUES} title={`Xarita: ${layout}`} legend={{ label: 'O‘rtacha narx', unit: 'so‘m/kg' }} dataClass="aggregated_observations" />,
      )
      const section = screen.getByRole('region', { name: `Xarita: ${layout}` })
      expect(section.getAttribute('data-layout')).toBe(layout)
      // The section is the only child of its host, the size container the query reads.
      expect(section.parentElement?.tagName).toBe('DIV')
      expect(section.parentElement?.children).toHaveLength(1)
      unmount()
    }
  })

  describe('with WebGL (stub canvas)', () => {
    async function renderWithCanvas(onSelect = vi.fn()) {
      vi.mocked(webglAvailable).mockReturnValue(true)
      renderMap(onSelect)
      return { onSelect, canvas: await screen.findByTestId('canvas') }
    }

    it('selects from the map only regions that have a value, as the table does', async () => {
      const { onSelect } = await renderWithCanvas()
      fireEvent.click(screen.getByRole('button', { name: 'xarita 1703' }))
      expect(onSelect).toHaveBeenCalledWith('1703')
      // Navoiy (1712) has no value: hatched on the map, no button in the table, so no selection from the map either.
      fireEvent.click(screen.getByRole('button', { name: 'xarita 1712' }))
      expect(onSelect).toHaveBeenCalledTimes(1)
    })

    it('opens the tooltip toward the frame’s centre, so it is never cut at an edge', async () => {
      const width = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
      const height = vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(400)
      try {
        const { canvas } = await renderWithCanvas()
        const frame = canvas.parentElement!
        fireEvent.click(screen.getByRole('button', { name: 'ustida 1735 yuqori o‘ngda' }))
        let tip = frame.querySelector<HTMLElement>('[aria-hidden="true"]')!
        expect(tip.textContent).toBe('Qoraqalpog‘iston12 991▼ −120')
        expect([tip.style.right, tip.style.top, tip.style.left, tip.style.bottom]).toEqual(['112px', '62px', '', ''])
        fireEvent.click(screen.getByRole('button', { name: 'ustida 1712 pastki chapda' }))
        tip = frame.querySelector<HTMLElement>('[aria-hidden="true"]')!
        expect(tip.textContent).toBe('Navoiykuzatuv yo‘q')
        expect([tip.style.left, tip.style.bottom, tip.style.right, tip.style.top]).toEqual(['112px', '62px', '', ''])
        fireEvent.click(screen.getByRole('button', { name: 'chiqish' }))
        expect(frame.querySelector('[aria-hidden="true"]')).toBeNull()
      } finally {
        width.mockRestore()
        height.mockRestore()
      }
    })

    it('keeps the keyboard’s highlight on the map when the pointer crosses another row', async () => {
      const { canvas } = await renderWithCanvas()
      const andijon = screen.getByRole('button', { name: 'Andijon' })
      fireEvent.focus(andijon)
      expect(canvas.dataset.focused).toBe('1703')
      const cityRow = screen.getByRole('button', { name: 'Toshkent shahri' }).closest('tr')!
      fireEvent.pointerEnter(cityRow)
      expect(canvas.dataset.focused).toBe('1726')
      fireEvent.pointerLeave(cityRow)
      expect(canvas.dataset.focused).toBe('1703')
      fireEvent.blur(andijon)
      expect(canvas.dataset.focused).toBe('')
    })
  })
})

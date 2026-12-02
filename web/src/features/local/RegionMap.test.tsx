// @vitest-environment jsdom
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { RegionMap, type RegionValue } from './RegionMap'
import { soatoByRegionId } from './regions'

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
})

// @vitest-environment jsdom
import { fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { matrix, row } from './fixtures.test-helpers'
import { MatrixGrid, type GridPosition } from './MatrixGrid'
import { installLayoutStubs } from './testEnv.test-helpers'
import type { MatrixResponse } from './types'

beforeAll(() => installLayoutStubs())

type Props = Parameters<typeof MatrixGrid>[0]

function Harness({ data, onOpenEpisode = () => {}, onOpenSeries = () => {}, onSortChange = () => {} }: {
  data: MatrixResponse
  onOpenEpisode?: Props['onOpenEpisode']
  onOpenSeries?: Props['onOpenSeries']
  onSortChange?: Props['onSortChange']
}) {
  const [active, setActive] = useState<GridPosition | null>(null)
  return (
    <MatrixGrid
      data={data}
      view="both"
      sort="consecutive_desc"
      onSortChange={onSortChange}
      active={active}
      onActiveChange={setActive}
      onOpenEpisode={onOpenEpisode}
      onOpenSeries={onOpenSeries}
      caption="Narx matritsasi"
    />
  )
}

const plain = (s: string | null) => (s ?? '').replace(/ /g, ' ')

describe('MatrixGrid', () => {
  it('names the product with the catalogue’s Uzbek label, keeping the exchange’s own spec in the title (web9)', () => {
    const data = matrix()
    const first = data.rows[0]
    render(
      <MatrixGrid
        data={data}
        view="both"
        sort="consecutive_desc"
        onSortChange={() => {}}
        active={null}
        onActiveChange={() => {}}
        onOpenEpisode={() => {}}
        onOpenSeries={() => {}}
        caption="Narx matritsasi"
        productLabel={(key) => (key === first.product_key ? 'Ammiak selitrasi · marki «B», v meshkax' : undefined)}
      />,
    )
    const header = screen.getAllByRole('rowheader')[0]
    expect(header.textContent).toContain('Ammiak selitrasi · marki «B», v meshkax')
    expect(header.textContent).not.toContain(first.spec_label)
    expect(header.getAttribute('title')).toBe(`${first.entity_label} · Ammiak selitrasi · marki «B», v meshkax · Manba matni: ${first.spec_label}`)
  })

  it('is a labelled grid with date headers, a row header and cells named by the API legend', () => {
    render(<Harness data={matrix()} />)
    const grid = screen.getByRole('grid', { name: 'Narx matritsasi' })
    expect(grid.getAttribute('aria-rowcount')).toBe('2')
    expect(grid.getAttribute('aria-colcount')).toBe(String(1 + 6 + 4))
    expect(within(grid).getByRole('columnheader', { name: '02.01.2024' })).toBeTruthy()
    expect(within(grid).getByRole('columnheader', { name: '06.01.2024, savdo kuni emas' })).toBeTruthy()
    expect(within(grid).getByRole('rowheader', { name: /Korxona E1/ })).toBeTruthy()

    const cells = within(grid).getAllByRole('gridcell')
    const critical = cells.find((c) => c.getAttribute('data-tone') === 'critical')!
    expect(plain(critical.getAttribute('aria-label'))).toContain('Keskin o‘sish')
    expect(critical.getAttribute('data-span')).toBe('end')
    const missing = cells.find((c) => c.getAttribute('data-status') === 'missing')!
    expect(missing.textContent).toBe('yo‘q')
    expect(missing.getAttribute('data-span')).toBe('mid')
  })

  it('moves an active cell with the keyboard and opens the episode or series with Enter', () => {
    const onOpenEpisode = vi.fn()
    const onOpenSeries = vi.fn()
    render(<Harness data={matrix()} onOpenEpisode={onOpenEpisode} onOpenSeries={onOpenSeries} />)
    const grid = screen.getByRole('grid')
    fireEvent.focus(grid)
    // Focus lands on the latest date of the first row.
    const activeLabel = () => plain(document.getElementById(grid.getAttribute('aria-activedescendant')!)?.getAttribute('aria-label') ?? '')
    expect(activeLabel()).toContain('08.01.2024')

    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    expect(activeLabel()).toContain('05.01.2024')
    fireEvent.keyDown(grid, { key: 'Enter' })
    expect(onOpenEpisode).toHaveBeenCalledWith(expect.objectContaining({ entity_id: 'E1' }), '2024-01-05')

    fireEvent.keyDown(grid, { key: 'Home' })
    expect(activeLabel()).toBe('')
    expect(grid.getAttribute('aria-activedescendant')).toMatch(/-r0-c0$/)
    fireEvent.keyDown(grid, { key: 'Enter' })
    expect(onOpenSeries).toHaveBeenCalledTimes(1)

    // A cell outside any episode opens the series, not an episode.
    fireEvent.keyDown(grid, { key: 'ArrowRight' })
    fireEvent.keyDown(grid, { key: 'Enter' })
    expect(onOpenSeries).toHaveBeenCalledTimes(2)
    expect(onOpenEpisode).toHaveBeenCalledTimes(1)
  })

  it('moves between rows and clamps at the edges', () => {
    const data = matrix([row(), row({ series_key: 's2', entity_id: 'E2', entity_label: 'Korxona E2' })])
    render(<Harness data={data} />)
    const grid = screen.getByRole('grid')
    fireEvent.focus(grid)
    fireEvent.keyDown(grid, { key: 'ArrowDown' })
    fireEvent.keyDown(grid, { key: 'ArrowDown' })
    expect(grid.getAttribute('aria-activedescendant')).toMatch(/-r1-c6$/)
    fireEvent.keyDown(grid, { key: 'Home', ctrlKey: true })
    expect(grid.getAttribute('aria-activedescendant')).toMatch(/-r0-c0$/)
  })

  it('sorts by a metric through its header button', () => {
    const onSortChange = vi.fn()
    render(<Harness data={matrix()} onSortChange={onSortChange} />)
    fireEvent.click(screen.getByRole('button', { name: 'Epizod R bo‘yicha saralash' }))
    expect(onSortChange).toHaveBeenCalledWith('cumulative_desc')
    expect(screen.getByRole('columnheader', { name: /Ketma-ket/ }).getAttribute('aria-sort')).toBe('descending')
  })
})

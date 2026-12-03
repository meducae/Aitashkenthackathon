// @vitest-environment jsdom
import { act, render, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createChoropleth, loadBoundaries, setAreaState, type ChoroplethOptions } from './choropleth'
import RegionMapCanvas, { type CanvasRegion } from './RegionMapCanvas'
import { REGION_BOUNDARIES_SHA256, REGION_BOUNDARIES_URL, regionBySoato } from './regions'

// The MapLibre core is replaced: these tests cover the canvas's lifecycle and its mapping of relations to codes.
vi.mock('./choropleth', () => ({ loadBoundaries: vi.fn(), createChoropleth: vi.fn(), setAreaState: vi.fn() }))

const relation = (soato: string) => regionBySoato(soato)!.osmRelation
const REGIONS: CanvasRegion[] = [
  { soato: '1703', relation: relation('1703'), observed: true, level: 0 },
  { soato: '1712', relation: relation('1712'), observed: false, level: null },
  { soato: '1726', relation: relation('1726'), observed: true, level: 4 },
]

function fakeMap() {
  const handlers: Record<string, () => void> = {}
  return { handlers, on: vi.fn((event: string, cb: () => void) => void (handlers[event] = cb)), remove: vi.fn() }
}

function renderCanvas(overrides: Partial<Parameters<typeof RegionMapCanvas>[0]> = {}) {
  const props = {
    regions: REGIONS,
    selected: '1726',
    focused: '1703',
    onSelect: vi.fn(),
    onHover: vi.fn(),
    onFailure: vi.fn(),
    onVerified: vi.fn(),
    ...overrides,
  }
  const view = render(
    <StrictMode>
      <RegionMapCanvas {...props} />
    </StrictMode>,
  )
  return { props, view }
}

afterEach(() => vi.resetAllMocks())

describe('RegionMapCanvas', () => {
  it('builds one map under StrictMode, sets every region’s state after load, and removes the map on unmount', async () => {
    const map = fakeMap()
    vi.mocked(loadBoundaries).mockResolvedValue({ data: { type: 'FeatureCollection', features: [] }, verified: true })
    vi.mocked(createChoropleth).mockReturnValue(map as never)
    const { props, view } = renderCanvas()
    await waitFor(() => expect(createChoropleth).toHaveBeenCalledTimes(1))
    expect(loadBoundaries).toHaveBeenCalledWith(REGION_BOUNDARIES_URL, REGION_BOUNDARIES_SHA256)
    expect(props.onVerified).toHaveBeenCalledWith(true)
    // No feature state before the map's load event.
    expect(setAreaState).not.toHaveBeenCalled()
    act(() => map.handlers.load())
    expect(vi.mocked(setAreaState).mock.calls.map(([, rel, state]) => [rel, state])).toEqual([
      [relation('1703'), { observed: true, level: 0, selected: false, focus: true }],
      [relation('1712'), { observed: false, level: null, selected: false, focus: false }],
      [relation('1726'), { observed: true, level: 4, selected: true, focus: false }],
    ])
    view.unmount()
    expect(map.remove).toHaveBeenCalledTimes(1)
    expect(props.onFailure).not.toHaveBeenCalled()
  })

  it('maps clicks and hover from OSM relations to SOATO codes', async () => {
    const map = fakeMap()
    vi.mocked(loadBoundaries).mockResolvedValue({ data: { type: 'FeatureCollection', features: [] }, verified: null })
    vi.mocked(createChoropleth).mockReturnValue(map as never)
    const { props } = renderCanvas()
    await waitFor(() => expect(createChoropleth).toHaveBeenCalledTimes(1))
    const options = vi.mocked(createChoropleth).mock.calls[0][2] as ChoroplethOptions
    options.onClickArea(relation('1712'))
    expect(props.onSelect).toHaveBeenCalledWith('1712')
    options.onClickArea(1)
    expect(props.onSelect).toHaveBeenCalledTimes(1)
    options.onHoverArea!(relation('1726'), { x: 5, y: 6 })
    expect(props.onHover).toHaveBeenLastCalledWith('1726', { x: 5, y: 6 })
    options.onHoverArea!(null, null)
    expect(props.onHover).toHaveBeenLastCalledWith(null, null)
    expect(props.onVerified).toHaveBeenCalledWith(null)
  })

  it('reports a boundary file that does not match its sha256 and builds no map', async () => {
    vi.mocked(loadBoundaries).mockResolvedValue({ data: { type: 'FeatureCollection', features: [] }, verified: false })
    const { props } = renderCanvas()
    await waitFor(() => expect(props.onFailure).toHaveBeenCalledWith('Chegara fayli saqlangan sha256 yozuviga mos kelmadi.'))
    expect(props.onVerified).toHaveBeenCalledWith(false)
    expect(createChoropleth).not.toHaveBeenCalled()
  })

  it('reports a file that does not load, and a map that WebGL cannot start', async () => {
    // Every call rejects: under StrictMode the first, cancelled effect run makes a call too.
    vi.mocked(loadBoundaries).mockRejectedValue(new Error('boundaries: HTTP 404'))
    const first = renderCanvas()
    await waitFor(() => expect(first.props.onFailure).toHaveBeenCalledWith('Chegara fayli yuklanmadi.'))
    first.view.unmount()

    vi.mocked(loadBoundaries).mockResolvedValue({ data: { type: 'FeatureCollection', features: [] }, verified: true })
    vi.mocked(createChoropleth).mockImplementation(() => {
      throw new Error('WebGL context lost')
    })
    const second = renderCanvas()
    await waitFor(() => expect(second.props.onFailure).toHaveBeenCalledWith('Brauzer WebGL xaritasini ishga tushira olmadi.'))
  })
})

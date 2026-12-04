// @vitest-environment jsdom
import { act, render, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createChoropleth, loadBoundaries, type Boundaries } from './choropleth'
import DistrictMap, { type MapDistrict } from './DistrictMap'
import { TASHKENT_DISTRICTS } from './districts.test-helpers'

// MapLibre is replaced: markers are appended to the map's container, and the map core is a stub whose events the tests
// fire. These tests cover the label layout wiring: measure at full size, shrink the losers, and lay out again on the
// map's load, moveend and resize events, on a new selection and on new values.
vi.mock('maplibre-gl', () => ({
  Marker: class {
    element: HTMLElement
    map: { container: HTMLElement } | null = null
    constructor({ element }: { element: HTMLElement }) {
      this.element = element
    }
    setLngLat() {
      return this
    }
    addTo(map: { container: HTMLElement }) {
      this.map = map
      map.container.append(this.element)
      return this
    }
    remove() {
      this.element.remove()
    }
  },
}))
vi.mock('./choropleth', () => ({ loadBoundaries: vi.fn(), createChoropleth: vi.fn(), setAreaState: vi.fn() }))

const district = (label: string) => TASHKENT_DISTRICTS.find((d) => d.label === label)!
const YASHNOBOD = district('Yashnobod')
const MIROBOD = district('Mirobod')
const CHILONZOR = district('Chilonzor')

const square = (x: number, y: number, size: number) => ({
  type: 'Polygon' as const,
  coordinates: [[[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]] as [number, number][]],
})
// Areas rank the labels: Yashnobod (4) before Chilonzor (2) before Mirobod (1).
const BOUNDARIES: Boundaries = {
  type: 'FeatureCollection',
  features: [
    { type: 'Feature', properties: { osm_id: YASHNOBOD.osmRelation }, geometry: square(0, 0, 2) },
    { type: 'Feature', properties: { osm_id: CHILONZOR.osmRelation }, geometry: square(5, 5, Math.SQRT2) },
    { type: 'Feature', properties: { osm_id: MIROBOD.osmRelation }, geometry: square(9, 9, 1) },
  ],
}

// Where each label sits on screen at full size (left, top, width, height); the frame is 400 × 300.
const boxes: Record<string, [number, number, number, number]> = {}
const FRAME = { left: 0, top: 0, right: 400, bottom: 300 }
let container: HTMLElement | null = null

function rect(left: number, top: number, width: number, height: number): DOMRect {
  return { left, top, width, height, right: left + width, bottom: top + height, x: left, y: top, toJSON: () => ({}) } as DOMRect
}

const value = (d: typeof YASHNOBOD, valueText: string): MapDistrict => ({
  soato: d.soato,
  relation: d.osmRelation,
  label: d.label,
  observed: true,
  valueText,
  changeMark: null,
  changeText: null,
  direction: null,
  level: 2,
  spoken: `${d.label}: ${valueText} so‘m/kg`,
})
const DISTRICTS = [value(YASHNOBOD, '12 917'), value(CHILONZOR, '12 400'), value(MIROBOD, '12 250')]
const FILE = { url: '/geo/tumanlar/test.osm.geojson', sha256: 'f'.repeat(64) }

function fakeMap() {
  const handlers: Record<string, () => void> = {}
  return { handlers, container: null as HTMLElement | null, on: vi.fn((event: string, cb: () => void) => void (handlers[event] = cb)), remove: vi.fn() }
}

function collapsed(root: ParentNode) {
  return Object.fromEntries(
    [...root.querySelectorAll<HTMLButtonElement>('button')].map((b) => [b.querySelector('span')?.textContent ?? b.textContent, b.dataset.collapsed]),
  )
}

beforeEach(() => {
  Object.assign(boxes, { Yashnobod: [100, 100, 80, 40], Mirobod: [150, 110, 80, 40], Chilonzor: [10, 10, 80, 40] })
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    if (this === container) return rect(FRAME.left, FRAME.top, FRAME.right, FRAME.bottom)
    const name = this.querySelector('span')?.textContent ?? this.textContent ?? ''
    const box = boxes[name]
    if (!box) return rect(0, 0, 0, 0)
    const [left, top, width, height] = box
    // A shrunk label is a 12 px dot at its label point, as the CSS draws it.
    if (this.dataset.collapsed === 'true') return rect(left + width / 2 - 6, top + height / 2 - 6, 12, 12)
    return rect(left, top, width, height)
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.mocked(createChoropleth).mockReset()
  vi.mocked(loadBoundaries).mockReset()
  container = null
})

async function renderMap(selected: string | null = null) {
  const map = fakeMap()
  vi.mocked(loadBoundaries).mockResolvedValue({ data: BOUNDARIES, verified: true })
  vi.mocked(createChoropleth).mockImplementation((el) => {
    container = el
    map.container = el
    return map as never
  })
  const props = { file: FILE, title: 'Toshkent shahri tumanlari xaritasi', districts: DISTRICTS, selected, onSelect: vi.fn(), onFailure: vi.fn() }
  const view = render(
    <StrictMode>
      <DistrictMap {...props} />
    </StrictMode>,
  )
  await waitFor(() => expect(createChoropleth).toHaveBeenCalledTimes(1))
  act(() => map.handlers.load())
  return { map, view, props, root: container! }
}

describe('DistrictMap', () => {
  it('loads the region’s own boundary file and names the map after the region', async () => {
    await renderMap()
    expect(loadBoundaries).toHaveBeenCalledWith(FILE.url, FILE.sha256)
    expect(vi.mocked(createChoropleth).mock.calls[0][2]).toMatchObject({ title: 'Toshkent shahri tumanlari xaritasi' })
  })
})

describe('DistrictMap label layout', () => {
  it('shrinks the smaller of two overlapping labels to a dot once the map has loaded, and keeps every label a named button', async () => {
    const { root } = await renderMap()
    expect(collapsed(root)).toEqual({ Yashnobod: 'false', Chilonzor: 'false', Mirobod: 'true' })
    const mirobod = [...root.querySelectorAll('button')].find((b) => b.textContent?.startsWith('Mirobod'))!
    expect(mirobod.getAttribute('aria-label')).toBe('Mirobod: 12 250 so‘m/kg')
  })

  it('shows the selected label in full, even over a larger district', async () => {
    const { view, props, root } = await renderMap()
    view.rerender(
      <StrictMode>
        <DistrictMap {...props} selected={MIROBOD.soato} />
      </StrictMode>,
    )
    expect(collapsed(root)).toEqual({ Yashnobod: 'true', Chilonzor: 'false', Mirobod: 'false' })
  })

  it('measures labels at full size on every layout, so a dot neither grows back nor flickers as the map moves', async () => {
    const { map, root } = await renderMap()
    // Measured as a dot, Mirobod would clear Yashnobod and come back in full on the first move, then shrink on the next.
    for (let move = 0; move < 3; move++) {
      act(() => map.handlers.moveend())
      expect(collapsed(root), `move ${move + 1}`).toEqual({ Yashnobod: 'false', Chilonzor: 'false', Mirobod: 'true' })
    }
  })

  it('lays the labels out again after a move or resize: apart again, or cut by the frame', async () => {
    const { map, root } = await renderMap()
    boxes.Mirobod = [300, 200, 80, 40]
    act(() => map.handlers.moveend())
    expect(collapsed(root)).toEqual({ Yashnobod: 'false', Chilonzor: 'false', Mirobod: 'false' })
    boxes.Chilonzor = [-20, 10, 80, 40]
    act(() => map.handlers.resize())
    expect(collapsed(root)).toEqual({ Yashnobod: 'false', Chilonzor: 'true', Mirobod: 'false' })
  })

  it('lays the labels out again when the values change, with no map event', async () => {
    const { view, props, root } = await renderMap()
    // New values make Mirobod's label narrower (here: moved clear of Yashnobod); only the value change can notice.
    boxes.Mirobod = [300, 200, 80, 40]
    view.rerender(
      <StrictMode>
        <DistrictMap {...props} districts={[...DISTRICTS.slice(0, 2), value(MIROBOD, '12 100')]} />
      </StrictMode>,
    )
    expect(collapsed(root)).toEqual({ Yashnobod: 'false', Chilonzor: 'false', Mirobod: 'false' })
    expect(root.querySelector('[aria-label="Mirobod: 12 100 so‘m/kg"]')).toBeTruthy()
  })

  it('removes the map and its labels on unmount', async () => {
    const { map, view, root } = await renderMap()
    view.unmount()
    expect(map.remove).toHaveBeenCalledTimes(1)
    expect(root.querySelectorAll('button')).toHaveLength(0)
  })
})

/**
 * Planar helpers for district label positions (lon/lat treated as planar: districts are a few km wide). A label goes on
 * the centroid of the largest part when that point is inside the district, else on the middle of the widest inside
 * segment of the horizontal line through it, so it never lands in a neighbour.
 */
export type Position = [number, number]
export type Ring = Position[]
export interface PolygonGeometry {
  type: 'Polygon'
  coordinates: Ring[]
}
export interface MultiPolygonGeometry {
  type: 'MultiPolygon'
  coordinates: Ring[][]
}
export type AreaGeometry = PolygonGeometry | MultiPolygonGeometry

function ringArea(ring: Ring): number {
  let sum = 0
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) sum += ring[j][0] * ring[i][1] - ring[i][0] * ring[j][1]
  return sum / 2
}

function ringCentroid(ring: Ring): Position {
  let x = 0
  let y = 0
  let area = 0
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const cross = ring[j][0] * ring[i][1] - ring[i][0] * ring[j][1]
    area += cross
    x += (ring[j][0] + ring[i][0]) * cross
    y += (ring[j][1] + ring[i][1]) * cross
  }
  if (area === 0) return ring[0]
  return [x / (3 * area), y / (3 * area)]
}

function insideRing(point: Position, ring: Ring): boolean {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]
    const [xj, yj] = ring[j]
    if (yi > point[1] !== yj > point[1] && point[0] < ((xj - xi) * (point[1] - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** Inside the outer ring and outside every hole. */
export function insidePolygon(point: Position, polygon: Ring[]): boolean {
  const [outer, ...holes] = polygon
  return Boolean(outer) && insideRing(point, outer) && !holes.some((h) => insideRing(point, h))
}

function polygons(geometry: AreaGeometry): Ring[][] {
  return geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
}

/** Planar area in square degrees, outer rings less their holes: for ranking areas of one map against each other. */
export function planarArea(geometry: AreaGeometry): number {
  return polygons(geometry).reduce((sum, [outer, ...holes]) => sum + Math.abs(ringArea(outer ?? [])) - holes.reduce((h, r) => h + Math.abs(ringArea(r)), 0), 0)
}

export function labelPoint(geometry: AreaGeometry): Position {
  const parts = polygons(geometry).filter((p) => p[0]?.length >= 4)
  const largest = parts.reduce((best, p) => (Math.abs(ringArea(p[0])) > Math.abs(ringArea(best[0])) ? p : best), parts[0])
  const centroid = ringCentroid(largest[0])
  if (insidePolygon(centroid, largest)) return centroid
  const y = centroid[1]
  const xs: number[] = []
  for (const ring of largest) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i]
      const [xj, yj] = ring[j]
      if (yi > y !== yj > y) xs.push(((xj - xi) * (y - yi)) / (yj - yi) + xi)
    }
  }
  xs.sort((a, b) => a - b)
  let best: Position = largest[0][0]
  let width = -1
  for (let i = 0; i + 1 < xs.length; i += 2) {
    if (xs[i + 1] - xs[i] > width) {
      width = xs[i + 1] - xs[i]
      best = [(xs[i] + xs[i + 1]) / 2, y]
    }
  }
  return best
}

/** [west, south, east, north] of all geometries. */
export function bounds(geometries: readonly AreaGeometry[]): [number, number, number, number] {
  let w = Infinity
  let s = Infinity
  let e = -Infinity
  let n = -Infinity
  for (const g of geometries) {
    for (const polygon of polygons(g)) {
      for (const [x, y] of polygon[0] ?? []) {
        w = Math.min(w, x)
        s = Math.min(s, y)
        e = Math.max(e, x)
        n = Math.max(n, y)
      }
    }
  }
  return [w, s, e, n]
}

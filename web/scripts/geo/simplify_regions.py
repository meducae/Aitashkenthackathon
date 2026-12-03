"""Topology-preserving simplification of OSM boundary polygons (regions, districts; stdlib only, deterministic).

Usage: python3 -I simplify_regions.py <raw nominatim geojson> <key table json> <out geojson> <tolerance deg> <decimals>
The key table lists {"relation": <OSM id>, "soato": <code>} for every feature of the raw file.

Shared borders are split into arcs where the set of rings containing a point changes (junctions); each arc is
simplified once (Douglas-Peucker, endpoints kept) and reused by every ring that has it, so neighbours keep identical
edges. Coordinates are rounded after simplification. The tolerance belongs to the arc, not the ring: when a ring would
keep fewer than 3 distinct points after rounding, every arc of that ring is simplified again at a quarter of the
tolerance, for every ring that shares it, until the ring holds. A ring that still collapses at 1/64 of the tolerance
stops the run with an error; no ring is dropped or kept unsimplified on one side of a shared edge.

Simplified arcs must not cross: two arcs whose rounded segments properly cross (an arc that cut a corner through a
neighbour, or through another part of its own ring) are simplified again at a quarter of their tolerance, then below
1/64 of it at tolerance 0 (the source line itself: only points exactly on the line between their neighbours are
dropped), until no segment crosses. A crossing that the source line itself has (after rounding) cannot be repaired
here: it is kept as it is and counted in the summary line. The crossing test uses floating-point orientation, exact
for coordinates rounded to at most 5 decimals over this project's extents; more decimals would need exact arithmetic.
"""

import json
import sys
from collections import defaultdict


def perpendicular(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    px, py = x1 + t * dx, y1 + t * dy
    return ((x - px) ** 2 + (y - py) ** 2) ** 0.5


def douglas_peucker(points, tol):
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        best, index = -1.0, None
        for k in range(i + 1, j):
            d = perpendicular(points[k], points[i], points[j])
            if d > best:
                best, index = d, k
        if index is not None and best > tol:
            keep[index] = True
            stack.append((i, index))
            stack.append((index, j))
    return [p for p, k in zip(points, keep) if k]


def orient(p, q, r):
    v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (v > 0) - (v < 0)


def crosses(a, b, c, d):
    """A proper crossing of segments ab and cd: they cut through each other, sharing no end point."""
    if len({a, b, c, d}) < 4:
        return False
    return orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0


def crossing_pairs(arcs, cell):
    """Index pairs of arcs (lists of points) with segments that properly cross, found through a uniform grid."""
    segments = [(n, a, b) for n, arc in enumerate(arcs) for a, b in zip(arc, arc[1:]) if a != b]
    grid = defaultdict(list)
    for s, (_, a, b) in enumerate(segments):
        for gx in range(int(min(a[0], b[0]) // cell), int(max(a[0], b[0]) // cell) + 1):
            for gy in range(int(min(a[1], b[1]) // cell), int(max(a[1], b[1]) // cell) + 1):
                grid[(gx, gy)].append(s)
    pairs, seen = set(), set()
    for members in grid.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                key = (members[i], members[j])
                if key in seen:
                    continue
                seen.add(key)
                (m, a, b), (n, c, d) = segments[key[0]], segments[key[1]]
                if crosses(a, b, c, d):
                    pairs.add((min(m, n), max(m, n)))
    return pairs


def rings_of(geometry):
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return polys


def main():
    raw_path, keys_path, out_path, tol, decimals = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5])
    raw = json.load(open(raw_path, encoding="utf-8"))
    keys = {k["relation"]: k for k in json.load(open(keys_path, encoding="utf-8"))}

    features = sorted(raw["features"], key=lambda f: keys[f["properties"]["osm_id"]]["soato"])
    # Every ring, as a list of points without the closing duplicate.
    rings = []  # (feature index, polygon index, ring index, points)
    for fi, f in enumerate(features):
        for pi, poly in enumerate(rings_of(f["geometry"])):
            for ri, ring in enumerate(poly):
                pts = [tuple(c) for c in ring]
                if pts[0] == pts[-1]:
                    pts = pts[:-1]
                rings.append((fi, pi, ri, pts))

    owners = defaultdict(set)
    for n, (_, _, _, pts) in enumerate(rings):
        for p in pts:
            owners[p].add(n)

    cache = {}
    arc_tolerance = {}  # canonical arc -> tolerance, lowered for every arc of a ring that would collapse

    def canonical(arc):
        forward, backward = tuple(arc), tuple(reversed(arc))
        return (forward, True) if forward <= backward else (backward, False)

    def simplify_arc(arc):
        base, forward = canonical(arc)
        key = (base, arc_tolerance.get(base, tol))
        if key not in cache:
            cache[key] = douglas_peucker(list(base), key[1])
        return list(cache[key]) if forward else list(reversed(cache[key]))

    def arcs_of(pts):
        n = len(pts)
        breaks = [i for i in range(n) if owners[pts[i]] != owners[pts[i - 1]] or owners[pts[i]] != owners[pts[(i + 1) % n]]]
        if not breaks:
            # A ring with no junction: fix its lowest point so the start is deterministic.
            breaks = [min(range(n), key=lambda i: pts[i])]
        return [
            [pts[(start + k) % n] for k in range(((breaks[(b + 1) % len(breaks)] - start) % n or n) + 1)]
            for b, start in enumerate(breaks)
        ]

    def ring_out(pts):
        """The simplified, rounded ring, open (no closing point), without consecutive duplicates."""
        out = []
        for arc in arcs_of(pts):
            out.extend(simplify_arc(arc)[:-1])
        rounded = [[round(x, decimals), round(y, decimals)] for x, y in out]
        deduped = [c for k, c in enumerate(rounded) if k == 0 or c != rounded[k - 1]]
        while len(deduped) > 1 and deduped[-1] == deduped[0]:
            deduped.pop()
        return deduped

    floor = tol / 64
    while True:
        lowered = False
        for fi, pi, ri, pts in rings:
            if len(ring_out(pts)) >= 3:
                continue
            for arc in arcs_of(pts):
                base, _ = canonical(arc)
                current = arc_tolerance.get(base, tol)
                if current / 4 < floor:
                    sys.exit(f"ring {fi}/{pi}/{ri} of relation {features[fi]['properties']['osm_id']} collapses even at "
                             f"tolerance {current}: use a smaller tolerance or more decimals")
                arc_tolerance[base] = current / 4
            lowered = True
        if not lowered:
            break

    # Crossing repair: every distinct arc, rounded as it will be written; lower the arcs that cross until none does.
    bases = sorted({canonical(arc)[0] for _, _, _, pts in rings for arc in arcs_of(pts)})
    cell = max(10 * tol, 10 ** -decimals * 10)

    def rounded(base):
        return [(round(x, decimals), round(y, decimals)) for x, y in simplify_arc(list(base))]

    kept_crossings = set()
    while True:
        pairs = crossing_pairs([rounded(b) for b in bases], cell)
        lowered = False
        for m, n in sorted(pairs):
            for index in sorted({m, n}):
                base = bases[index]
                current = arc_tolerance.get(base, tol)
                if current > 0:
                    arc_tolerance[base] = current / 4 if current / 4 >= floor else 0.0
                    lowered = True
        if not lowered:
            kept_crossings = pairs
            break

    out_rings = {}
    for fi, pi, ri, pts in rings:
        ring = ring_out(pts)
        ring.append(ring[0])
        assert len(ring) >= 4, (fi, pi, ri)
        out_rings[(fi, pi, ri)] = ring

    out_features = []
    for fi, f in enumerate(features):
        key = keys[f["properties"]["osm_id"]]
        polys = []
        for pi, poly in enumerate(rings_of(f["geometry"])):
            polys.append([out_rings[(fi, pi, ri)] for ri in range(len(poly))])
        geometry = {"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1 else {"type": "MultiPolygon", "coordinates": polys}
        out_features.append({"type": "Feature", "properties": {"soato": key["soato"], "osm_id": key["relation"]}, "geometry": geometry})

    out = {"type": "FeatureCollection", "features": out_features}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    total = sum(len(r) for r in out_rings.values())
    print(f"rings {len(out_rings)}, points {total}, arcs cached {len(cache)}, arcs at a finer tolerance {len(arc_tolerance)}, "
          f"crossings kept from the source {len(kept_crossings)}")


if __name__ == "__main__":
    main()

"""Topology-preserving simplification of the 14 OSM region polygons (stdlib only, deterministic).

Usage: python3 -I simplify_regions.py <raw nominatim geojson> <key table json> <out geojson> <tolerance deg> <decimals>

Shared borders are split into arcs where the set of rings containing a point changes (junctions); each arc is
simplified once (Douglas-Peucker, endpoints kept) and reused by every ring that has it, so neighbours keep identical
edges. Coordinates are rounded after simplification. Rings that would fall below 4 points keep their junctions and
are simplified with a smaller tolerance instead of being dropped.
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

    def simplify_arc(arc, tolerance):
        key = (tuple(arc), tolerance)
        rev = (tuple(reversed(arc)), tolerance)
        if key in cache:
            return cache[key]
        if rev in cache:
            return list(reversed(cache[rev]))
        # Canonical direction, so both rings sharing the arc get the same points.
        forward = tuple(arc) <= tuple(reversed(arc))
        base = list(arc) if forward else list(reversed(arc))
        out = douglas_peucker(base, tolerance)
        cache[(tuple(base), tolerance)] = out
        return out if forward else list(reversed(out))

    def simplify_ring(pts, tolerance):
        n = len(pts)
        breaks = [i for i in range(n) if owners[pts[i]] != owners[pts[i - 1]] or owners[pts[i]] != owners[pts[(i + 1) % n]]]
        if not breaks:
            # A ring with no junction: fix its lowest point so the start is deterministic.
            start = min(range(n), key=lambda i: pts[i])
            breaks = [start]
        out = []
        for b, start in enumerate(breaks):
            end = breaks[(b + 1) % len(breaks)]
            arc = [pts[(start + k) % n] for k in range(((end - start) % n or n) + 1)]
            simplified = simplify_arc(arc, tolerance)
            out.extend(simplified[:-1])
        return out

    out_rings = {}
    for n, (fi, pi, ri, pts) in enumerate(rings):
        tolerance = tol
        simplified = simplify_ring(pts, tolerance)
        while len(simplified) < 3 and tolerance > tol / 64:
            tolerance /= 4
            simplified = simplify_ring(pts, tolerance)
        if len(simplified) < 3:
            simplified = pts
        rounded = [[round(x, decimals), round(y, decimals)] for x, y in simplified]
        deduped = [c for k, c in enumerate(rounded) if k == 0 or c != rounded[k - 1]]
        if deduped[0] != deduped[-1]:
            deduped.append(deduped[0])
        out_rings[(fi, pi, ri)] = deduped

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
    print(f"rings {len(out_rings)}, points {total}, arcs cached {len(cache)}")


if __name__ == "__main__":
    main()

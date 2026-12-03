"""What simplification did to a set of boundary polygons (stdlib only).

Usage: python3 -I check_simplified.py <raw geojson> <simplified geojson> [grid rows]
Features are matched by properties.osm_id. Reports, and exits 1 when a limit is passed:
  area     per feature, sinusoidal equal-area km² before and after: the largest relative change (limit 2%)
  crossing proper crossings between any two segments, by the pair of features they belong to: every pair that
           crosses in the simplified file must cross in the raw file too (a crossing the source has is kept, never added)
  moved    on a grid over the whole extent, points whose containing feature differs between the files (share of
           points inside any feature; limit 1%), and points inside two simplified features (limit: no more than raw)
"""

import bisect
import json
import math
import sys


def polygons(geometry):
    return geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]


def ring_area_km2(ring):
    r = 6371.0072  # authalic radius
    pts = [(math.radians(x) * math.cos(math.radians(y)) * r, math.radians(y) * r) for x, y in ring]
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def area_km2(geometry):
    return sum(ring_area_km2(p[0]) - sum(ring_area_km2(h) for h in p[1:]) for p in polygons(geometry))


def edges_of(geometry):
    return [(x1, y1, x2, y2) for poly in polygons(geometry) for ring in poly
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]) if y1 != y2]


def crossings_at(edges, y):
    return sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for x1, y1, x2, y2 in edges if (y1 <= y < y2) or (y2 <= y < y1))


def orient(p, q, r):
    v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (v > 0) - (v < 0)


def crosses(a, b, c, d):
    if len({a, b, c, d}) < 4:
        return False
    return orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0


def crossing_features(features):
    """(set of crossing feature pairs, number of crossing segment pairs, a few examples) through a uniform grid."""
    segments = []
    for k, g in features.items():
        for poly in polygons(g):
            for ring in poly:
                for a, b in zip(ring, ring[1:]):
                    if a != b:
                        segments.append((k, tuple(a), tuple(b)))
    cell = 0.02
    grid = {}
    for n, (_, a, b) in enumerate(segments):
        for gx in range(int(min(a[0], b[0]) // cell), int(max(a[0], b[0]) // cell) + 1):
            for gy in range(int(min(a[1], b[1]) // cell), int(max(a[1], b[1]) // cell) + 1):
                grid.setdefault((gx, gy), []).append(n)
    found = set()
    for members in grid.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                m, n = members[i], members[j]
                if (m, n) not in found and crosses(segments[m][1], segments[m][2], segments[n][1], segments[n][2]):
                    found.add((m, n))
    pairs = {tuple(sorted((segments[m][0], segments[n][0]))) for m, n in found}
    examples = [f"{segments[m]} x {segments[n]}" for m, n in sorted(found)]
    return pairs, len(found), examples


def load(path):
    return {f["properties"]["osm_id"]: f["geometry"] for f in json.load(open(path, encoding="utf-8"))["features"]}


def main():
    raw, simp = load(sys.argv[1]), load(sys.argv[2])
    rows = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    ok = set(raw) == set(simp)
    print(f"features raw {len(raw)}, simplified {len(simp)}, same ids {set(raw) == set(simp)}")

    changes = sorted(((area_km2(simp[k]) - area_km2(raw[k])) / area_km2(raw[k]) * 100, k) for k in raw)
    worst = max(changes, key=lambda c: abs(c[0]))
    median = sorted(abs(c) for c, _ in changes)[len(changes) // 2]
    print(f"area change: median {median:.3f}%, largest {worst[0]:+.3f}% (relation {worst[1]})")
    ok &= abs(worst[0]) <= 2

    simp_pairs, simp_n, simp_list = crossing_features(simp)
    raw_pairs, raw_n, _ = crossing_features(raw)
    added = simp_pairs - raw_pairs
    print(f"proper crossings: raw {raw_n} between {sorted(raw_pairs)}; simplified {simp_n} between {sorted(simp_pairs)}; "
          f"pairs not crossing in the raw file {sorted(added)}")
    for line in simp_list[:6]:
        print("  crossing", line)
    ok &= not added

    xs = [p[0] for g in raw.values() for poly in polygons(g) for ring in poly for p in ring]
    ys = [p[1] for g in raw.values() for poly in polygons(g) for ring in poly for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    step = (y1 - y0) / rows
    cols = max(1, round((x1 - x0) / step))
    e_raw = {k: edges_of(g) for k, g in raw.items()}
    e_simp = {k: edges_of(g) for k, g in simp.items()}
    inside = moved = double_raw = double_simp = 0
    for i in range(rows):
        y = y0 + (i + 0.5) * step
        c_raw = {k: crossings_at(e, y) for k, e in e_raw.items()}
        c_simp = {k: crossings_at(e, y) for k, e in e_simp.items()}
        for j in range(cols):
            x = x0 + (j + 0.5) * step
            h_raw = [k for k, c in c_raw.items() if c and bisect.bisect_left(c, x) % 2 == 1]
            h_simp = [k for k, c in c_simp.items() if c and bisect.bisect_left(c, x) % 2 == 1]
            if h_raw or h_simp:
                inside += 1
                moved += sorted(h_raw) != sorted(h_simp)
                double_raw += len(h_raw) > 1
                double_simp += len(h_simp) > 1
    share = moved / max(inside, 1) * 100
    print(f"grid {rows} rows: points inside {inside}, in another feature after simplification {moved} ({share:.2f}%), "
          f"in two features: raw {double_raw}, simplified {double_simp}")
    ok &= share <= 1 and double_simp <= double_raw
    print("OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

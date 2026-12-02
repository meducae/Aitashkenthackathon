"""Checks for the region boundaries, raw and simplified (stdlib only).

Usage: python3 -I check_regions.py <raw geojson> <simplified geojson> <keys.json> <wd-summary.json> <wd-capitals.json>
       <district geojson>
"""

import json
import math
import sys

raw_path, simp_path, keys_path, wd_path, cap_path, districts_path = sys.argv[1:7]
keys = json.load(open(keys_path, encoding="utf-8"))
by_rel = {k["relation"]: k for k in keys}
wd = json.load(open(wd_path, encoding="utf-8"))
caps = json.load(open(cap_path, encoding="utf-8"))


def polys(geometry):
    return geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]


def in_ring(pt, ring):
    x, y = pt
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_geometry(pt, geometry):
    for poly in polys(geometry):
        if in_ring(pt, poly[0]) and not any(in_ring(pt, hole) for hole in poly[1:]):
            return True
    return False


def ring_area_km2(ring):
    # Sinusoidal (equal-area) projection on the authalic sphere, then the shoelace formula.
    r = 6371.0072
    pts = [(math.radians(x) * math.cos(math.radians(y)) * r, math.radians(y) * r) for x, y in ring]
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
    return abs(s) / 2


def area_km2(geometry):
    return sum(ring_area_km2(p[0]) - sum(ring_area_km2(h) for h in p[1:]) for p in polys(geometry))


def load(path, key):
    d = json.load(open(path, encoding="utf-8"))
    return {key(f): f["geometry"] for f in d["features"]}


raw = load(raw_path, lambda f: by_rel[f["properties"]["osm_id"]]["soato"])
simp = load(simp_path, lambda f: f["properties"]["soato"])
assert set(raw) == set(simp) == {k["soato"] for k in keys}, "14 codes in both files"

ok = True
print("code  region                      raw km²   simp km²  Δ%     wikidata km²  Δ%    point  capital")
for k in keys:
    s = k["soato"]
    a_raw, a_simp = area_km2(raw[s]), area_km2(simp[s])
    w = wd[k["wikidata"]]
    wa = w["area_km2"]
    pt_ok = all(in_geometry(w["coord"], g[s]) for g in (raw, simp)) if w["coord"] else None
    cap = caps.get(w["capital"] or "", {}).get("coord")
    cap_ok = all(in_geometry(cap, g[s]) for g in (raw, simp)) if cap and w["capital"] != "Q269" else None
    d_simp = (a_simp - a_raw) / a_raw * 100
    d_wd = (a_raw - wa) / wa * 100 if wa else None
    print(f"{s}  {k['statName'][:26]:26}  {a_raw:9.0f}  {a_simp:9.0f}  {d_simp:+5.2f}  {wa or 0:12.0f}  {d_wd if d_wd is not None else 0:+5.1f}  {pt_ok!s:5}  {cap_ok}")
    if abs(d_simp) > 1 or pt_ok is False or cap_ok is False:
        ok = False

# Overlaps and gaps on a grid over the country: every point is in at most one region, and the simplified file covers
# the same points as the raw one except near borders.
xs = [c[0] for g in raw.values() for p in polys(g) for c in p[0]]
ys = [c[1] for g in raw.values() for p in polys(g) for c in p[0]]
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
nx, ny = 280, 140
bboxes = {}
for name, g in (("raw", raw), ("simp", simp)):
    bboxes[name] = {}
    for s, geom in g.items():
        cx = [c[0] for p in polys(geom) for c in p[0]]
        cy = [c[1] for p in polys(geom) for c in p[0]]
        bboxes[name][s] = (min(cx), max(cx), min(cy), max(cy))
over = {"raw": 0, "simp": 0}
differ = 0
inside = 0
for i in range(nx):
    for j in range(ny):
        pt = (x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny)
        hit = {}
        for name, g in (("raw", raw), ("simp", simp)):
            hits = [s for s, geom in g.items()
                    if bboxes[name][s][0] <= pt[0] <= bboxes[name][s][1] and bboxes[name][s][2] <= pt[1] <= bboxes[name][s][3]
                    and in_geometry(pt, geom)]
            if len(hits) > 1:
                over[name] += 1
            hit[name] = tuple(sorted(hits))
        inside += bool(hit["raw"])
        differ += hit["raw"] != hit["simp"]
print(f"grid {nx}x{ny}: {inside} points inside the country; overlaps raw {over['raw']}, simplified {over['simp']}; "
      f"points assigned differently after simplification {differ} ({differ / max(inside, 1) * 100:.2f}%)")
if over["simp"] or differ / max(inside, 1) > 0.01:
    ok = False


# Proper self-crossings of the simplified rings (shared vertices are fine).
def crosses(a, b, c, d):
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)
    if len({tuple(a), tuple(b), tuple(c), tuple(d)}) < 4:
        return False
    return orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0


segments = []
for s, geom in simp.items():
    for p in polys(geom):
        for ring in p:
            for a, b in zip(ring, ring[1:]):
                segments.append((s, a, b))
cell = 0.25
grid = {}
for n, (_, a, b) in enumerate(segments):
    for gx in range(int(min(a[0], b[0]) // cell), int(max(a[0], b[0]) // cell) + 1):
        for gy in range(int(min(a[1], b[1]) // cell), int(max(a[1], b[1]) // cell) + 1):
            grid.setdefault((gx, gy), []).append(n)
found = set()
for members in grid.values():
    for x in range(len(members)):
        for y in range(x + 1, len(members)):
            m, n = members[x], members[y]
            if (m, n) not in found and crosses(segments[m][1], segments[m][2], segments[n][1], segments[n][2]):
                found.add((m, n))
print(f"segments {len(segments)}; proper crossings {len(found)}")
if found:
    ok = False
    for m, n in list(found)[:5]:
        print("  crossing", segments[m], segments[n])

# The 12 Tashkent districts lie in Toshkent shahri: every tenth vertex of each district, against the city polygon in
# both files. A vertex the point-in-polygon test puts outside is measured to the city border.
def border_m(pt, geometry):
    def seg(p, a, b):
        k = math.cos(math.radians(p[1]))
        P, A, B = ((q[0] * k * 111320, q[1] * 110570) for q in (p, a, b))
        dx, dy = B[0] - A[0], B[1] - A[1]
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((P[0] - A[0]) * dx + (P[1] - A[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(P[0] - A[0] - t * dx, P[1] - A[1] - t * dy)
    return min(seg(pt, a, b) for p in polys(geometry) for r in p for a, b in zip(r, r[1:]))


districts = json.load(open(districts_path, encoding="utf-8"))["features"]
sample = [c for f in districts for p in polys(f["geometry"]) for c in p[0][::10]]
for name, g in (("raw", raw), ("simplified", simp)):
    far = [border_m(c, g["1726"]) for c in sample if not in_geometry(c, g["1726"])]
    print(f"district vertices outside the {name} city polygon: {len(far)} of {len(sample)}; "
          f"max {max(far, default=0):.0f} m, median {sorted(far)[len(far) // 2] if far else 0:.0f} m from its border")

print("RESULT", "pass" if ok else "FAIL")

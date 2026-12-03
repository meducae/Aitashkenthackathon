"""Identity check of the SOATO <-> OSM district pairing against OCHA COD-AB adm2 (2018b) codes (stdlib only).

Usage: python3 -I check_codab_identity.py <osm districts geojson> <district keys json> <cod-ab .shp> <cod-ab attributes json>

COD-AB polygons are not drawn anywhere (their contours are shifted by a few km, PROVENANCE.md), but their ADM2_PCODE is
the SOATO code without the leading 17 ('UZ' + soato[2:]). For every OSM district, points of a grid inside its polygon
vote for the COD-AB polygon that contains them; the majority code is compared with the paired SOATO code.
"""

import json
import struct
import sys
from collections import Counter


def read_shp(path):
    data = open(path, "rb").read()
    assert struct.unpack(">i", data[:4])[0] == 9994
    pos, shapes = 100, []
    while pos < len(data):
        _, length = struct.unpack(">ii", data[pos:pos + 8])
        content = data[pos + 8: pos + 8 + 2 * length]
        pos += 8 + 2 * length
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type == 0:
            shapes.append(None)
            continue
        assert shape_type == 5, shape_type
        box = struct.unpack("<4d", content[4:36])
        n_parts, n_points = struct.unpack("<ii", content[36:44])
        parts = list(struct.unpack(f"<{n_parts}i", content[44:44 + 4 * n_parts])) + [n_points]
        base = 44 + 4 * n_parts
        pts = [struct.unpack("<2d", content[base + 16 * i: base + 16 * i + 16]) for i in range(n_points)]
        rings = [pts[parts[k]:parts[k + 1]] for k in range(n_parts)]
        shapes.append((box, rings))
    return shapes


def edges_of_rings(rings):
    return [(x1, y1, x2, y2) for ring in rings for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]) if y1 != y2]


def inside(edges, x, y):
    n = 0
    for x1, y1, x2, y2 in edges:
        if (y1 <= y < y2) or (y2 <= y < y1):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                n += 1
    return n % 2 == 1


def geojson_rings(geometry):
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return [[tuple(p) for p in ring] for poly in polys for ring in poly]


def main():
    osm_path, keys_path, shp_path, attrs_path = sys.argv[1:5]
    keys = {k["relation"]: k for k in json.load(open(keys_path, encoding="utf-8"))}
    osm = {f["properties"]["osm_id"]: f["geometry"] for f in json.load(open(osm_path, encoding="utf-8"))["features"]}
    attrs = json.load(open(attrs_path, encoding="utf-8"))
    shapes = read_shp(shp_path)
    assert len(shapes) == len(attrs)
    cod = [(a["ADM2_PCODE"], a["ADM2_UZ"], box, edges_of_rings(rings)) for a, (box, rings) in zip(attrs, shapes)]
    pcodes = {c[0] for c in cod}

    agree, disagree, absent = [], [], []
    for rel, k in sorted(keys.items(), key=lambda kv: kv[1]["soato"]):
        rings = geojson_rings(osm[rel])
        edges = edges_of_rings(rings)
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        votes = Counter()
        grid = 24
        for i in range(grid):
            for j in range(grid):
                x = x0 + (j + 0.5) * (x1 - x0) / grid
                y = y0 + (i + 0.5) * (y1 - y0) / grid
                if not inside(edges, x, y):
                    continue
                hit = next((c for c in cod if c[2][0] <= x <= c[2][2] and c[2][1] <= y <= c[2][3] and inside(c[3], x, y)), None)
                votes[hit[0] if hit else None] += 1
        total = sum(votes.values())
        (top, count), *rest = votes.most_common() or [(None, 0)]
        expected = "UZ" + k["soato"][2:]
        share = count / total if total else 0
        line = f"{k['soato']} {k['statName']:<28} OSM «{k['osmName']}»: COD-AB majority {top} ({share:.0%} of {total})"
        if expected not in pcodes:
            absent.append(line + f" | {expected} not in COD-AB (2018)")
        elif top == expected:
            agree.append(line)
        else:
            second = ", ".join(f"{c} {n}" for c, n in rest[:2])
            disagree.append(line + f" | expected {expected}; next: {second}")
    # Reverse vote: points inside each COD-AB polygon vote for the OSM district that contains them.
    rel_of_soato = {k["soato"]: rel for rel, k in keys.items()}
    osm_edges = {rel: edges_of_rings(geojson_rings(g)) for rel, g in osm.items()}
    osm_box = {}
    for rel, g in osm.items():
        pts = [p for r in geojson_rings(g) for p in r]
        osm_box[rel] = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    reverse = {}
    for pcode, name, box, cedges in cod:
        soato = "17" + pcode[2:]
        if soato not in rel_of_soato:
            continue
        votes = Counter()
        grid = 24
        for i in range(grid):
            for j in range(grid):
                x = box[0] + (j + 0.5) * (box[2] - box[0]) / grid
                y = box[1] + (i + 0.5) * (box[3] - box[1]) / grid
                if not inside(cedges, x, y):
                    continue
                hit = next((r for r, b in osm_box.items() if b[0] <= x <= b[2] and b[1] <= y <= b[3] and inside(osm_edges[r], x, y)), None)
                votes[hit] += 1
        top, count = votes.most_common(1)[0] if votes else (None, 0)
        reverse[soato] = (top == rel_of_soato[soato], top, count / max(1, sum(votes.values())))
    both = []
    for line in disagree:
        soato = line.split()[0]
        ok, top, share = reverse.get(soato, (False, None, 0))
        if ok:
            agree.append(line + f" | reverse: COD-AB polygon {share:.0%} inside the paired OSM polygon")
        else:
            name = keys[top]["statName"] if top in keys else top
            both.append(line + f" | reverse: COD-AB polygon mostly in {name} ({share:.0%})")
    print(f"forward agree {len(agree) - (len(disagree) - len(both))}, rescued by reverse vote {len(disagree) - len(both)}, "
          f"both directions disagree {len(both)}, code absent from COD-AB {len(absent)}")
    for line in both:
        print("  BOTH: " + line)
    for line in agree:
        if "reverse:" in line:
            print("  reverse ok: " + line)
    disagree = []
    print(f"agree {len(agree)}, disagree {len(disagree)}, code absent from COD-AB {len(absent)}")
    shares = sorted(float(l.split('(')[-1].split('%')[0]) for l in agree)
    if shares:
        print(f"agreeing majority share: min {shares[0]:.0f}%, median {shares[len(shares) // 2]:.0f}%")
    for line in disagree + absent:
        print("  " + line)
    weak = [l for l in agree if float(l.split('(')[-1].split('%')[0]) < 60]
    for line in weak:
        print("  weak: " + line)


if __name__ == "__main__":
    main()

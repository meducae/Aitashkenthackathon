"""Checks of the OSM district polygons against their regions, Wikidata and the cities without a boundary (stdlib only).

Usage: python3 -I check_districts.py <districts geojson> <district keys json> <regions geojson> <region keys json>
                                     <wikidata dir> <city points json> [rows per region]

Per region, on a grid of `rows` lines over the region's bounding box (scanline point-in-polygon, even-odd rule):
  coverage  share of the region's grid points inside no district
  overlap   share inside two or more districts
  spill     grid points inside a district of this region but outside the region
Per district: its Wikidata coordinate (P625) inside its own polygon, inside another one, or in none.
Per city without a boundary: the district polygons that contain its OSM place point.
The input may be raw or simplified; the same script checks both.
"""

import bisect
import glob
import json
import sys
from collections import defaultdict


def polygons(geometry):
    return geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]


def edges_of(geometry):
    out = []
    for poly in polygons(geometry):
        for ring in poly:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                if y1 != y2:
                    out.append((x1, y1, x2, y2))
    return out


def crossings(edges, y):
    xs = [x1 + (y - y1) * (x2 - x1) / (y2 - y1) for x1, y1, x2, y2 in edges if (y1 <= y < y2) or (y2 <= y < y1)]
    xs.sort()
    return xs


def inside(xs, x):
    return bisect.bisect_left(xs, x) % 2 == 1


def contains(geometry, point):
    x, y = point
    return inside(crossings(edges_of(geometry), y), x)


def bbox(geometry):
    pts = [p for poly in polygons(geometry) for ring in poly for p in ring]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def main():
    districts_path, dkeys_path, regions_path, rkeys_path, wd_dir, cities_path = sys.argv[1:7]
    rows = int(sys.argv[7]) if len(sys.argv) > 7 else 200
    dkeys = {k["relation"]: k for k in json.load(open(dkeys_path, encoding="utf-8"))}
    rkeys = {k["relation"]: k for k in json.load(open(rkeys_path, encoding="utf-8"))}
    districts = {f["properties"]["osm_id"]: f["geometry"] for f in json.load(open(districts_path, encoding="utf-8"))["features"]}
    regions = {rkeys[f["properties"]["osm_id"]]["soato"]: f["geometry"] for f in json.load(open(regions_path, encoding="utf-8"))["features"]}
    assert set(districts) == set(dkeys), "the file's relations differ from the key table"
    d_edges = {rel: edges_of(g) for rel, g in districts.items()}

    by_region = defaultdict(list)
    for rel, k in dkeys.items():
        by_region[k["region"]].append(rel)

    print("region  districts  grid  uncovered  overlap  spill")
    totals = defaultdict(int)
    for region in sorted(by_region):
        rgeom = regions[region]
        r_edges = edges_of(rgeom)
        x0, y0, x1, y1 = bbox(rgeom)
        step = (y1 - y0) / rows
        cols = max(1, round((x1 - x0) / step))
        n = uncovered = overlap = spill = 0
        for i in range(rows):
            y = y0 + (i + 0.5) * step
            r_x = crossings(r_edges, y)
            d_x = [crossings(d_edges[rel], y) for rel in by_region[region]]
            for j in range(cols):
                x = x0 + (j + 0.5) * step
                hits = sum(1 for xs in d_x if inside(xs, x))
                if inside(r_x, x):
                    n += 1
                    uncovered += hits == 0
                    overlap += hits >= 2
                elif hits:
                    spill += 1
        totals["n"] += n
        totals["uncovered"] += uncovered
        totals["overlap"] += overlap
        totals["spill"] += spill
        print(f"{region}    {len(by_region[region]):>3}      {n:>6}  {uncovered / n:>8.2%}  {overlap / n:>7.2%}  {spill:>5}")
    print(f"all     {len(dkeys):>3}      {totals['n']:>6}  {totals['uncovered'] / totals['n']:>8.2%}  "
          f"{totals['overlap'] / totals['n']:>7.2%}  {totals['spill']:>5}")

    # Wikidata coordinates (P625) of the districts that link to Wikidata.
    coords = {}
    for path in sorted(glob.glob(f"{wd_dir}/wd-*.json")):
        for qid, entity in json.load(open(path, encoding="utf-8")).get("entities", {}).items():
            for claim in entity.get("claims", {}).get("P625", [])[:1]:
                v = claim["mainsnak"].get("datavalue", {}).get("value")
                if v:
                    coords[qid] = (v["longitude"], v["latitude"])
    own = other = none = without = 0
    misses = []
    for rel, k in sorted(dkeys.items(), key=lambda kv: kv[1]["soato"]):
        point = coords.get(k.get("wikidata"))
        if not point:
            without += 1
            continue
        if contains(districts[rel], point):
            own += 1
            continue
        holders = [dkeys[r]["statName"] for r, g in districts.items() if r != rel and contains(g, point)]
        if holders:
            other += 1
        else:
            none += 1
        misses.append(f"  {k['soato']} {k['statName']}: Wikidata {k['wikidata']} {point[1]:.4f},{point[0]:.4f} in {holders or 'no district'}")
    print(f"Wikidata P625: {own} in own polygon, {other} in another district, {none} in none, {without} without a coordinate")
    print("\n".join(misses))

    for city in json.load(open(cities_path, encoding="utf-8")):
        point = (city["lon"], city["lat"])
        holders = [f"{dkeys[r]['soato']} {dkeys[r]['statName']}" for r, g in districts.items() if contains(g, point)]
        print(f"city {city['soato']} {city['statName']} (OSM {city['osm']} {city['lat']},{city['lon']}): in {holders or 'no district polygon'}")


if __name__ == "__main__":
    main()

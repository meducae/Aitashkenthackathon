"""Split the simplified national district file into one file per region (stdlib only, deterministic).

Usage: python3 -I split_districts.py <simplified geojson> <district keys json> <out dir> [region to skip ...]
A district's region is the first four digits of its SOATO code, which must equal the key table's region. Each file
holds one region's districts sorted by code, with the simplifier's properties (soato, osm_id), written as compact
UTF-8 JSON with a final newline. Prints one line per file: region, features, points, bytes, sha256.
"""

import hashlib
import json
import sys
from collections import defaultdict


def points(geometry):
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return sum(len(ring) for poly in polys for ring in poly)


def main():
    src, keys_path, out_dir, *skip = sys.argv[1:]
    keys = {k["relation"]: k for k in json.load(open(keys_path, encoding="utf-8"))}
    data = json.load(open(src, encoding="utf-8"))
    ids = [f["properties"]["osm_id"] for f in data["features"]]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    if duplicated or set(ids) != set(keys):
        sys.exit(f"the features do not match the key table one to one: duplicated {duplicated}, "
                 f"without a key {sorted(set(ids) - set(keys))}, without a feature {sorted(set(keys) - set(ids))}")
    by_region = defaultdict(list)
    for feature in data["features"]:
        props = feature["properties"]
        key = keys[props["osm_id"]]
        if props["soato"] != key["soato"] or key["soato"][:4] != key["region"]:
            sys.exit(f"relation {props['osm_id']}: code {props['soato']} does not match the key table ({key['soato']}, region {key['region']})")
        by_region[key["region"]].append(feature)
    unknown = sorted(set(skip) - set(by_region))
    if unknown:
        sys.exit(f"regions to skip that have no district: {unknown}")
    for region in sorted(by_region):
        if region in skip:
            continue
        features = sorted(by_region[region], key=lambda f: f["properties"]["soato"])
        text = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")) + "\n"
        raw = text.encode("utf-8")
        with open(f"{out_dir}/{region}.osm.geojson", "wb") as fh:
            fh.write(raw)
        print(region, len(features), sum(points(f["geometry"]) for f in features), len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()

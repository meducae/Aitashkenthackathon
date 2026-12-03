"""Tests for split_districts.py and district_table.py, and for the committed district files (stdlib only).

Run: python3 -I -m unittest discover -s web/scripts/geo -p 'test_*.py'
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
FILES = HERE.parent.parent / "public" / "geo" / "tumanlar"
SPLIT = HERE / "split_districts.py"
TABLE = HERE / "district_table.py"
SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]


def feature(soato, relation):
    return {"type": "Feature", "properties": {"soato": soato, "osm_id": relation}, "geometry": {"type": "Polygon", "coordinates": [SQUARE]}}


def key(soato, relation, kind="district"):
    return {"soato": soato, "relation": relation, "region": soato[:4], "kind": kind}


def run(script, *args):
    return subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True)


class SplitTest(unittest.TestCase):
    def split(self, features, keys, *skip):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "in.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        (tmp / "keys.json").write_text(json.dumps(keys))
        (tmp / "out").mkdir()
        done = run(SPLIT, tmp / "in.geojson", tmp / "keys.json", tmp / "out", *skip)
        return done, tmp / "out"

    def test_each_region_gets_its_own_districts_in_code_order(self):
        features = [feature("1703209", 3), feature("1706401", 4), feature("1703202", 1)]
        keys = [key("1703202", 1), key("1703209", 3), key("1706401", 4, "city")]
        done, out = self.split(features, keys)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["1703.osm.geojson", "1706.osm.geojson"])
        andijon = json.loads((out / "1703.osm.geojson").read_text(encoding="utf-8"))
        self.assertEqual([f["properties"]["soato"] for f in andijon["features"]], ["1703202", "1703209"])
        raw = (out / "1703.osm.geojson").read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertIn(hashlib.sha256(raw).hexdigest(), done.stdout)

    def test_a_skipped_region_gets_no_file(self):
        done, out = self.split([feature("1703202", 1), feature("1726262", 2)], [key("1703202", 1), key("1726262", 2)], "1726")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([p.name for p in out.iterdir()], ["1703.osm.geojson"])

    def test_a_code_that_disagrees_with_the_key_table_stops_the_run(self):
        done, out = self.split([feature("1703202", 1)], [key("1703203", 1)])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("relation 1", done.stderr)
        self.assertEqual(list(out.iterdir()), [])

    def test_a_key_without_a_feature_stops_the_run(self):
        done, _ = self.split([feature("1703202", 1)], [key("1703202", 1), key("1703203", 2)])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("without a feature [2]", done.stderr)

    def test_a_duplicated_feature_standing_in_for_a_missing_one_stops_the_run(self):
        done, out = self.split([feature("1703202", 1), feature("1703202", 1)], [key("1703202", 1), key("1703203", 2)])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("duplicated [1]", done.stderr)
        self.assertEqual(list(out.iterdir()), [])

    def test_a_feature_without_a_key_stops_the_run_with_its_id(self):
        done, _ = self.split([feature("1703202", 1), feature("1703203", 9)], [key("1703202", 1)])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("without a key [9]", done.stderr)

    def test_a_mistyped_region_to_skip_stops_the_run(self):
        done, out = self.split([feature("1703202", 1)], [key("1703202", 1)], "1762")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("regions to skip that have no district: ['1762']", done.stderr)
        self.assertEqual(list(out.iterdir()), [])


class TableTest(unittest.TestCase):
    def table(self, stat, keys, *kept):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "stat.json").write_text(json.dumps(stat, ensure_ascii=False), encoding="utf-8")
        (tmp / "keys.json").write_text(json.dumps(keys))
        files = tmp / "files"
        files.mkdir()
        for region in sorted({s["soato"][:4] for s in stat} - set(kept)):
            (files / f"{region}.osm.geojson").write_bytes(f"region {region}\n".encode())
        done = run(TABLE, tmp / "stat.json", tmp / "keys.json", files, tmp / "out.ts", *kept)
        return done, ((tmp / "out.ts").read_text(encoding="utf-8") if done.returncode == 0 else None)

    STAT = [
        {"soato": "1703203", "statName": "Andijon tumani", "line": 4, "region": "1703"},
        {"soato": "1703401", "statName": "Andijon shahri", "line": 17, "region": "1703"},
        {"soato": "1708401", "statName": "Jizzax shahri", "line": 43, "region": "1708"},
        {"soato": "1726262", "statName": "Uchtepa tumani", "line": 125, "region": "1726"},
    ]
    KEYS = [key("1703203", 15534511), key("1703401", 15352128, "city"), key("1726262", 2434059)]

    def test_rows_labels_and_a_city_without_a_boundary(self):
        done, ts = self.table(self.STAT, self.KEYS, "1726")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("codes 4, drawn 3, listed only 1, regions 3", done.stdout)
        self.assertIn("{ soato: '1703203', statName: 'Andijon tumani', statLine: 4, label: 'Andijon', kind: 'district', osmRelation: 15534511 },", ts)
        self.assertIn("label: 'Andijon sh.', kind: 'city', osmRelation: 15352128 },", ts)
        self.assertIn("{ soato: '1708401', statName: 'Jizzax shahri', statLine: 43, label: 'Jizzax sh.', kind: 'city', osmRelation: null },", ts)

    def test_file_hashes_come_from_disk_and_a_kept_region_points_to_its_own_file(self):
        done, ts = self.table(self.STAT, self.KEYS, "1726")
        self.assertEqual(done.returncode, 0, done.stderr)
        sha = hashlib.sha256(b"region 1703\n").hexdigest()
        self.assertIn(f"'1703': {{ url: '/geo/tumanlar/1703.osm.geojson', sha256: '{sha}' }},", ts)
        self.assertIn("'1726': { url: BOUNDARIES_URL, sha256: BOUNDARIES_SHA256 },", ts)

    def test_a_kind_that_contradicts_the_name_stops_the_run(self):
        done, ts = self.table(self.STAT, [key("1703203", 15534511, "city")], "1726")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("1703203: kind city against district", done.stderr)
        self.assertIsNone(ts)

    def test_a_key_row_without_a_stat_code_stops_the_run(self):
        done, _ = self.table(self.STAT, self.KEYS + [key("1703999", 1)], "1726")
        self.assertNotEqual(done.returncode, 0)


def proper_crossing_pairs(features):
    """Pairs of relations (a relation with itself included) whose segments cut through each other."""

    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)

    segments = []
    for f in features:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for ring in poly:
                for a, b in zip(ring, ring[1:]):
                    if a != b:
                        segments.append((f["properties"]["osm_id"], tuple(a), tuple(b)))
    grid = defaultdict(list)
    for n, (_, a, b) in enumerate(segments):
        for gx in range(int(min(a[0], b[0]) // 0.02), int(max(a[0], b[0]) // 0.02) + 1):
            for gy in range(int(min(a[1], b[1]) // 0.02), int(max(a[1], b[1]) // 0.02) + 1):
                grid[(gx, gy)].append(n)
    pairs, seen = set(), set()
    for members in grid.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                if (members[i], members[j]) in seen:
                    continue
                seen.add((members[i], members[j]))
                (r1, a, b), (r2, c, d) = segments[members[i]], segments[members[j]]
                if len({a, b, c, d}) == 4 and orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0:
                    pairs.add(tuple(sorted((r1, r2))))
    return pairs


class CommittedFilesTest(unittest.TestCase):
    def test_no_segment_crosses_except_the_one_crossing_the_osm_source_has(self):
        features = [f for path in sorted(FILES.glob("*.osm.geojson")) for f in json.loads(path.read_text(encoding="utf-8"))["features"]]
        self.assertEqual(len(features), 189)
        # Samarqand tumani (15589850) and Oqdaryo tumani (15594144) cross in the OSM data itself (PROVENANCE.md).
        self.assertEqual(proper_crossing_pairs(features), {(15589850, 15594144)})


if __name__ == "__main__":
    unittest.main()

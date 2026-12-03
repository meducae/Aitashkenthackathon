"""Tests for simplify_regions.py (stdlib only). Run: python3 -I -m unittest discover -s web/scripts/geo -p 'test_*.py'"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

SCRIPT = Path(__file__).with_name("simplify_regions.py")


def feature(osm_id, *rings):
    return {"type": "Feature", "properties": {"osm_id": osm_id}, "geometry": {"type": "Polygon", "coordinates": list(rings)}}


def run(features, tolerance, decimals=4):
    with tempfile.TemporaryDirectory() as tmp:
        raw, keys, out = (Path(tmp) / name for name in ("raw.geojson", "keys.json", "out.geojson"))
        raw.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        keys.write_text(json.dumps([{"relation": f["properties"]["osm_id"], "soato": str(f["properties"]["osm_id"])} for f in features]))
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(raw), str(keys), str(out), str(tolerance), str(decimals)],
                              capture_output=True, text=True)
        return done, (json.loads(out.read_text()) if done.returncode == 0 else None)


def edges(fc):
    """Undirected edge -> the features (soato) whose rings use it."""
    owners = defaultdict(list)
    for f in fc["features"]:
        for ring in f["geometry"]["coordinates"]:
            for a, b in zip(ring, ring[1:]):
                owners[tuple(sorted((tuple(a), tuple(b))))].append(f["properties"]["soato"])
    return owners


def finer_arcs(stdout):
    return int(re.search(r"arcs at a finer tolerance (\d+)", stdout).group(1))


def kept_crossings(stdout):
    return int(re.search(r"crossings kept from the source (\d+)", stdout).group(1))


def proper_crossings(fc):
    """Pairs of output segments that cut through each other (shared end points do not count)."""
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)

    segments = [(tuple(a), tuple(b)) for f in fc["features"] for ring in f["geometry"]["coordinates"] for a, b in zip(ring, ring[1:])]
    found = []
    for i, (a, b) in enumerate(segments):
        for c, d in segments[i + 1:]:
            if len({a, b, c, d}) == 4 and orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0:
                found.append(((a, b), (c, d)))
    return found


# A 0.5 x 0.5 enclave with points along its sides, inside a 4 x 4 square that has it as a hole (as Toshkent shahri
# inside Toshkent viloyati). At tolerance 1 the enclave's single arc collapses to its start point.
ENCLAVE = [(1.75, 1.75), (2.0, 1.76), (2.25, 1.75), (2.24, 2.0), (2.25, 2.25), (2.0, 2.24), (1.75, 2.25), (1.76, 2.0), (1.75, 1.75)]
OUTER = [(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)]

# A 10 x 5 block with a notch (x 4..6, up to y 2.5) cut into its bottom edge, and a small square standing in the notch
# without touching the block. At tolerance 3 the block's arc drops the notch (2.5 < 3) and its straightened bottom edge
# would cut through the square.
NOTCHED = [(0, 0), (4, 0), (4, 2.5), (6, 2.5), (6, 0), (10, 0), (10, 5), (0, 5), (0, 0)]
IN_NOTCH = [(4.5, -0.5), (5.5, -0.5), (5.5, 1), (4.5, 1), (4.5, -0.5)]


class SimplifyTest(unittest.TestCase):
    def test_a_collapsing_enclave_and_its_hole_get_the_same_finer_arc(self):
        done, fc = run([feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))], tolerance=1)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertGreaterEqual(finer_arcs(done.stdout), 1)
        enclave_ring = fc["features"][0]["geometry"]["coordinates"][0]
        self.assertGreaterEqual(len(enclave_ring), 4)
        for (a, b), owners in edges(fc).items():
            if a in map(tuple, enclave_ring) and b in map(tuple, enclave_ring):
                # Every edge of the enclave is also an edge of the hole: no gap or overlap between the two.
                self.assertEqual(sorted(owners), ["1", "2"], (a, b))
            else:
                self.assertEqual(owners, ["2"], (a, b))

    def test_a_ring_that_rounding_collapses_at_every_tolerance_stops_the_run(self):
        tiny = [(0, 0), (0.00001, 0), (0.00001, 0.00001), (0, 0.00001), (0, 0)]
        done, fc = run([feature(7, tiny)], tolerance=0.004, decimals=4)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("relation 7 collapses", done.stderr)
        self.assertIsNone(fc)

    def test_no_arc_is_lowered_when_every_ring_holds(self):
        done, fc = run([feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))], tolerance=0.01)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(finer_arcs(done.stdout), 0)

    def test_an_arc_that_would_cut_through_a_neighbour_is_simplified_finer_until_nothing_crosses(self):
        done, fc = run([feature(1, NOTCHED), feature(2, IN_NOTCH)], tolerance=3, decimals=4)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(proper_crossings(fc), [])
        block = [tuple(p) for p in fc["features"][0]["geometry"]["coordinates"][0]]
        self.assertIn((4, 2.5), block)
        self.assertIn((6, 2.5), block)
        self.assertEqual(kept_crossings(done.stdout), 0)

    def test_a_crossing_present_in_the_source_is_kept_as_drawn_and_counted(self):
        # Two squares whose edges cut through each other in the source data: nothing can repair that, and the run
        # must still end, keeping every source point of the crossing arcs, even (1, 0.1), which lies 0.1 off its edge
        # and would go at tolerance 0.5.
        a = [(0, 0), (1, 0.1), (2, 0), (2, 2), (0, 2), (0, 0)]
        b = [(1, 1), (3, 1), (3, 3), (1, 3), (1, 1)]
        done, fc = run([feature(1, a), feature(2, b)], tolerance=0.5, decimals=4)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(kept_crossings(done.stdout), 1)
        self.assertEqual(sorted(map(tuple, fc["features"][0]["geometry"]["coordinates"][0])), sorted(a))

    def test_no_output_of_these_cases_has_a_crossing_it_did_not_inherit(self):
        for features, tolerance in (
            ([feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))], 1),
            ([feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))], 0.01),
            ([feature(1, NOTCHED), feature(2, IN_NOTCH)], 3),
        ):
            done, fc = run(features, tolerance)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(proper_crossings(fc), [])
            self.assertEqual(kept_crossings(done.stdout), 0)

    def test_the_output_does_not_depend_on_feature_order(self):
        for features, tolerance in (
            ([feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))], 1),
            ([feature(1, NOTCHED), feature(2, IN_NOTCH)], 3),
        ):
            self.assertEqual(run(features, tolerance)[1], run(list(reversed(features)), tolerance)[1])


if __name__ == "__main__":
    unittest.main()

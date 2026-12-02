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


# A 0.5 x 0.5 enclave with points along its sides, inside a 4 x 4 square that has it as a hole (as Toshkent shahri
# inside Toshkent viloyati). At tolerance 1 the enclave's single arc collapses to its start point.
ENCLAVE = [(1.75, 1.75), (2.0, 1.76), (2.25, 1.75), (2.24, 2.0), (2.25, 2.25), (2.0, 2.24), (1.75, 2.25), (1.76, 2.0), (1.75, 1.75)]
OUTER = [(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)]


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

    def test_the_output_does_not_depend_on_feature_order(self):
        features = [feature(1, ENCLAVE), feature(2, OUTER, list(reversed(ENCLAVE)))]
        self.assertEqual(run(features, tolerance=1)[1], run(list(reversed(features)), tolerance=1)[1])


if __name__ == "__main__":
    unittest.main()

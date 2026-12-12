"""قناع الأراضي الزراعية لعينات ASIS، بلا شبكة."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import asis as A  # noqa: E402
from agews import cropmask as M  # noqa: E402

SMALL = [[[[0, 0], [0.3, 0], [0.3, 0.3], [0, 0.3], [0, 0]]]]
SQUARE = [[[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], [[0.4, 0.4], [0.6, 0.4], [0.6, 0.6], [0.4, 0.6], [0.4, 0.4]]]]


class GeometryTest(unittest.TestCase):
    def test_contains_respects_holes(self):
        self.assertTrue(M.contains(SQUARE, 0.2, 0.2))
        self.assertFalse(M.contains(SQUARE, 0.5, 0.5))  # داخل الثقب
        self.assertFalse(M.contains(SQUARE, 1.5, 0.5))

    def test_grid_is_anchored_and_inside(self):
        pts = M.grid_points(SQUARE, 0.25)
        self.assertIn([0.25, 0.25], pts)
        self.assertNotIn([0.5, 0.5], pts)
        self.assertTrue(all(M.contains(SQUARE, x, y) for x, y in pts))


class BuildTest(unittest.TestCase):
    def test_mask_drops_254_and_missing_and_refines(self):
        calls = []

        def sampler(service, oid, pts):
            calls.append(len(pts))
            # نصف النقاط خارج القناع (254)، وربعها بلا قيمة، والباقي زراعي (قيمة موسم أو 251)
            return {i: (254 if i % 2 else (251 if i % 4 == 0 else 12)) for i in range(len(pts)) if i % 4 != 3}

        out = M.build(sampler, 19, boundaries={"x": SMALL}, log=lambda *_: None)
        self.assertEqual(out["x"]["step"], 0.025)  # الخطوتان الأوليان أقل من MIN_POINTS
        self.assertGreaterEqual(len(out["x"]["points"]), M.MIN_POINTS)
        self.assertEqual(len(calls), 3)

    def test_committed_points_cover_all_governorates(self):
        govs = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]
        pts = M.load()
        self.assertEqual(set(pts), {g["id"] for g in govs})
        bounds = M.load_boundaries()
        for gid, p in pts.items():
            self.assertGreaterEqual(len(p), M.MIN_POINTS, gid)
            self.assertTrue(all(M.contains(bounds[gid], x, y) for x, y in p), gid)


class AsisVersionTest(unittest.TestCase):
    def test_v2_archive_preferred_and_not_mixed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "CACHE", Path(d)):
            (Path(d) / "asis_vhi.json").write_text(json.dumps({"2020-01": {"anbar": {"mean": 0.1, "stress_pct": 90}}}))
            self.assertEqual(A.monthly_series()["method"], "centroid_grid_5x5")
            (Path(d) / "asis_vhi_v2.json").write_text(json.dumps({"2020-01": {"anbar": {"mean": 0.5, "stress_pct": 10}}}))
            s = A.monthly_series()
            self.assertEqual(s["method"], "cropland_mask_adm1")
            self.assertEqual(s["vhi"]["anbar"]["2020-01"], 0.5)

    def test_sample_many_chunks_and_reindexes(self):
        seen = []

        def fake(service, oid, pts):
            seen.append(len(pts))
            return {i: float(i) for i in range(len(pts))}

        with mock.patch.object(A, "sample", fake):
            out = A.sample_many("VHI_M", 1, [[0, 0]] * 2500, chunk=1000)
        self.assertEqual(seen, [1000, 1000, 500])
        self.assertEqual(out[2499], 499.0)


if __name__ == "__main__":
    unittest.main()

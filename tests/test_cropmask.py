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


class RevisionTest(unittest.TestCase):
    """تغيّرت حدود محافظة: بياناتها القديمة لا تُستخدم، ويُعاد جلبها وحدها."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.pts = self.d / "points.json"
        self.write("2026-12-12")

    def write(self, rev):
        g = {"a": {"step": 1, "points": [[1, 1]]}, "b": {"step": 1, "points": [[2, 2]], "revised": rev}}
        self.pts.write_text(json.dumps({"governorates": g}))

    def test_old_data_is_outdated_until_stamped(self):
        self.assertEqual(M.outdated("x", self.d, self.pts), {"b"})
        M.stamp("x", ["a", "b"], self.d, self.pts)
        self.assertEqual(M.outdated("x", self.d, self.pts), set())
        self.assertEqual(M.outdated("y", self.d, self.pts), {"b"})     # لكل منتج ختمه
        self.write("2027-01-01")
        self.assertEqual(M.outdated("x", self.d, self.pts), {"b"})     # مراجعة لاحقة

    def test_revise_stamps_only_changed_governorates(self):
        new = {"a": {"step": 1, "grid": 9, "points": [[1, 1]]}, "b": {"step": 1, "grid": 9, "points": [[3, 3]]}}
        with mock.patch.object(M, "build", lambda *a, **k: new):
            self.assertEqual(M.revise(None, 0, "2027-02-02", self.pts), ["b"])
        self.assertEqual(M.revisions(self.pts), {"b": "2027-02-02"})

    def test_asis_reimports_only_the_changed_governorate(self):
        (self.d / "asis_vhi_v2.json").write_text(json.dumps({"2020-01": {g: {"mean": 0.9, "stress_pct": 0, "n": 1} for g in "ab"}}))
        (self.d / "asis_asi_v2.json").write_text(json.dumps({"2020-01": {"_seasons": ["GS1"], "a": {"GS1": 1.0}, "b": {"GS1": 1.0}}}))
        asked = []

        def sample(service, oid, pts, chunk=1000):
            asked.append(pts)
            return {i: 0.2 if service == "VHI_M" else 50.0 for i in range(len(pts))}

        def catalog(service, where):
            return [{"OBJECTID": 1, "Name": "VHI-M.2020-01" if service == "VHI_M" else "ASI-D.2020-01-D3.GS1.LC-C"}]
        real = {k: getattr(M, k) for k in ("load", "outdated", "stamp")}
        with mock.patch.object(A, "CACHE", self.d), mock.patch.object(A, "sample_many", sample), mock.patch.object(A, "catalog", catalog), \
                mock.patch.object(M, "load", lambda: real["load"](self.pts)), \
                mock.patch.object(M, "outdated", lambda p, c: real["outdated"](p, c, self.pts)), \
                mock.patch.object(M, "stamp", lambda p, g, c: real["stamp"](p, g, c, self.pts)):
            self.assertNotIn("b", A.monthly_series()["vhi"])            # قبل الجلب: غياب لا قيمة خاطئة
            A.import_archive([{"id": "a"}, {"id": "b"}], log=lambda *_: None)
            s = A.monthly_series()
        self.assertEqual(asked, [[[2, 2]], [[2, 2]]])
        self.assertEqual((s["vhi"]["a"]["2020-01"], s["vhi"]["b"]["2020-01"]), (0.9, 0.2))
        self.assertEqual((s["asi"]["a"]["2020-01"], s["asi"]["b"]["2020-01"]), (1.0, 50.0))
        self.assertFalse(list(self.d.glob("part_*")))

    def test_baghdad_covers_its_agricultural_districts(self):
        b = M.load_boundaries()
        for name, xy in {"المحمودية": (44.36, 33.06), "المدائن": (44.58, 33.10), "أبو غريب": (44.18, 33.30)}.items():
            self.assertEqual([g for g in b if M.contains(b[g], *xy)], ["baghdad"], name)


class AsisVersionTest(unittest.TestCase):
    def test_v2_archive_preferred_and_not_mixed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "CACHE", Path(d)):
            (Path(d) / "asis_vhi.json").write_text(json.dumps({"2020-01": {"ninawa": {"mean": 0.1, "stress_pct": 90}}}))
            self.assertEqual(A.monthly_series()["method"], "centroid_grid_5x5")
            (Path(d) / "asis_vhi_v2.json").write_text(json.dumps({"2020-01": {"ninawa": {"mean": 0.5, "stress_pct": 10}}}))
            s = A.monthly_series()
            self.assertEqual(s["method"], "cropland_mask_adm1")
            self.assertEqual(s["vhi"]["ninawa"]["2020-01"], 0.5)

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

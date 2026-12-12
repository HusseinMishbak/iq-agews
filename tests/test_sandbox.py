"""بيئة الاختبار: كل حالة تعطي نتيجتها المتوقعة، ولا تلمس البيانات الحقيقية."""
import json
import tempfile
import unittest
from pathlib import Path

import sandbox

ROOT = Path(__file__).resolve().parent.parent


class SandboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.before = cls.snapshot()
        cls.out = Path(cls.tmp.name)
        cls.results = sandbox.build(out=cls.out, log=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def snapshot():
        return {p: p.stat().st_mtime_ns for d in ("data", "site") for p in (ROOT / d).rglob("*") if p.is_file()}

    def test_every_case_gives_its_expected_result(self):
        self.assertEqual([f"{s}: {t}" for s, ok, t in self.results if not ok], [])
        self.assertGreater(len(self.results), 30)

    def test_real_data_is_untouched(self):
        self.assertEqual(self.snapshot(), self.before)

    def test_pages_say_they_are_synthetic(self):
        for scene in sandbox.SIM:
            d = json.loads((self.out / scene / "data.json").read_text("utf-8"))
            self.assertEqual(d["data"]["sandbox"], scene)
        for f in ("app.js", "bulletin.js"):
            self.assertIn("D.sandbox", (ROOT / "agews/assets" / f).read_text("utf-8"))

    def test_all_hazards_are_exercised(self):
        fired = {h for rows in sandbox.CASES.values() for _, h, lvl, _ in rows if lvl in (1, 2, 3)}
        self.assertEqual(fired, {k for k, h in sandbox.CFG["hazards"].items() if h.get("operational", True)})


if __name__ == "__main__":
    unittest.main()

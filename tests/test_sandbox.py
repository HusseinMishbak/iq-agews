"""بيئة الاختبار: كل حالة تعطي نتيجتها المتوقعة، ولا تلمس البيانات الحقيقية."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import sandbox

ROOT = Path(__file__).resolve().parent.parent


class SandboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        # تُسجَّل مسارات الكتابة نفسها، لا أوقات الملفات: قد يعمل استيراد حقيقي في الوقت ذاته
        cls.written, cls.watching = [], True

        def hook(event, args):      # لا يمكن إزالته، فيُعطَّل بعد البناء
            if cls.watching and event == "open" and isinstance(args[0], (str, bytes)) and args[1] and set(args[1]) & set("wax+"):
                cls.written.append(Path(os.fsdecode(args[0])).resolve())
        sys.addaudithook(hook)
        try:
            cls.results = sandbox.build(out=cls.out, log=lambda *_: None)
        finally:
            cls.watching = False

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_case_gives_its_expected_result(self):
        self.assertEqual([f"{s}: {t}" for s, ok, t in self.results if not ok], [])
        self.assertGreater(len(self.results), 30)

    def test_real_data_is_untouched(self):
        self.assertGreater(len(self.written), 100)                     # المراقبة تعمل فعلاً
        self.assertEqual([str(p) for p in self.written if p.is_relative_to(ROOT)], [])

    def test_pages_say_they_are_synthetic(self):
        for scene in sandbox.SIM:
            d = json.loads((self.out / scene / "data.json").read_text("utf-8"))
            self.assertEqual(d["data"]["sandbox"], scene)
        for f in ("app.js", "bulletin.js"):
            self.assertIn("D.sandbox", (ROOT / "agews/assets" / f).read_text("utf-8"))

    def test_all_hazards_are_exercised(self):
        fired = {h for rows in sandbox.CASES.values() for _, h, lvl, _ in rows if lvl in (1, 2, 3, sandbox.CONTEXT)}
        self.assertEqual(fired, {k for k, h in sandbox.CFG["hazards"].items() if h.get("operational", True)})


if __name__ == "__main__":
    unittest.main()

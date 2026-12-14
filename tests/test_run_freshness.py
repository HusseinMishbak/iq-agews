"""تنبيه حداثة التشغيل في اللوحة: يظهر إن مضى على آخر تشغيل أكثر من 36 ساعة، ولا يظهر في بيئة الاختبار."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

A = Path(__file__).resolve().parent.parent / "agews" / "assets"
APP = (A / "app.js").read_text("utf-8")


class RunFreshnessTest(unittest.TestCase):
    def test_message_exists_in_both_languages_with_placeholders(self):
        for lang in ("ar", "en"):
            v = json.loads((A / "i18n" / f"{lang}.json").read_text("utf-8"))["page.stale_run"]
            self.assertIn("{ago}", v)
            self.assertIn("{when}", v)

    def test_banner_is_gated_on_36_hours_and_not_in_sandbox(self):
        self.assertIn("!D.sandbox && ageH != null && ageH > 36", APP)

    @unittest.skipUnless(shutil.which("node"), "node غير متاح")
    def test_age_in_hours(self):
        fn = re.search(r"const runAgeH = (.+?);\n", APP).group(1)
        js = f"const f = {fn}; const now = Date.parse('2026-12-14T06:00');" \
             "console.log(JSON.stringify([f('2026-12-14T06:00', now), f('2026-12-12T18:00', now), f('2027-01-15T06:00', now) < 0, f('bad', now)]));"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [0, 36, True, None])


if __name__ == "__main__":
    unittest.main()

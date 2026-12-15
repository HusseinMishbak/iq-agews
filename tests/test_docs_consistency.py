"""الوثائق مطابقة لما في المستودع: كل أمر في الجذر موثّق في README، وكل ملف JavaScript يفحصه CI، وكل مضيف بيانات تستعمله
أوامر التحقق مسجَّل في سجل المصادر (ومن ثم في سجل التراخيص)."""
import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
URL = re.compile(r"https://[^\s\"'){}]+")

# مضيفون تستعملهم أدوات مرجعية أو سياقية ولم يُسجَّلوا بعد: تُسجَّل بعد تأكيد ترخيصها (TK-A013).
NOT_YET_REGISTERED = {"wahis.woah.org", "ourworldindata.org"}
# ليست بيانات: مخطط معيار CAP الرسمي.
NOT_DATA = {"docs.oasis-open.org"}


def hosts(text):
    return {urlparse(u).hostname for u in URL.findall(text)}


class DocsConsistencyTest(unittest.TestCase):
    def test_every_root_script_is_in_the_readme(self):
        readme = (ROOT / "README.md").read_text("utf-8")
        missing = [p.name for p in sorted(ROOT.glob("*.py")) if p.name not in readme]
        self.assertEqual(missing, [])

    def test_ci_checks_every_dashboard_script(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text("utf-8")
        scripts = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "agews/assets").rglob("*.js"))
        self.assertTrue(scripts)
        self.assertEqual([s for s in scripts if f"node --check {s}" not in ci], [])

    def test_verification_data_hosts_are_in_the_source_registry(self):
        reg = json.loads((ROOT / "config/source_registry.json").read_text("utf-8"))["sources"]
        known = set()
        for s in reg:
            for k in ("api_endpoint", "documentation_url"):
                if s.get(k):
                    known.add(urlparse(s[k]).hostname)
            if s.get("probe"):
                known.add(urlparse(s["probe"]["url"]).hostname)
        used = set()
        for p in [*ROOT.glob("verify_*.py"), ROOT / "station_check.py", ROOT / "reference_wahis.py", ROOT / "wfp_prices.py"]:
            used |= hosts(p.read_text("utf-8"))
        self.assertEqual(sorted(used - known - NOT_YET_REGISTERED - NOT_DATA), [])
        self.assertEqual(sorted(NOT_YET_REGISTERED & known), [], "سُجِّل المضيف: احذفه من NOT_YET_REGISTERED")


if __name__ == "__main__":
    unittest.main()

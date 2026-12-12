"""فحوص أمن ثابتة: TLS، والأسرار، والمكتبات الخارجية، والبيانات الشخصية، وترميز CAP."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import protocols, report  # noqa: E402

PY = [*ROOT.glob("*.py"), *(ROOT / "agews").glob("*.py")]
EVIL = '<img src=x onerror="alert(1)"> & "\''


class StaticTest(unittest.TestCase):
    def test_tls_verification_is_never_disabled(self):
        bad = re.compile(r"CERT_NONE|_create_unverified_context|check_hostname\s*=\s*False|verify\s*=\s*False|[\"'](?:-k|--insecure)[\"']")
        for p in PY:
            self.assertIsNone(bad.search(p.read_text("utf-8")), p.name)

    def test_no_shell_or_dynamic_code(self):
        bad = re.compile(r"shell\s*=\s*True|os\.system\(|(?<![\w.])(?:eval|exec)\(|\bpickle\b")
        for p in PY:
            self.assertIsNone(bad.search(p.read_text("utf-8")), p.name)

    def test_dashboard_server_is_local_only(self):
        self.assertIn('ThreadingHTTPServer(("127.0.0.1"', (ROOT / "run.py").read_text("utf-8"))

    def test_external_assets_have_integrity_and_page_has_csp(self):
        html = (ROOT / "agews/assets/index.html").read_text("utf-8")
        ext = re.findall(r"<(?:script|link)[^>]+https://[^>]+>", html)
        self.assertTrue(ext)
        for tag in ext:
            self.assertIn('integrity="sha256-', tag)
        csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]
        self.assertIn("default-src 'none'", csp)
        self.assertNotIn("unsafe-inline", csp.split("script-src")[1].split(";")[0])

    def test_tracked_files_hold_no_secrets_or_personal_email(self):
        try:
            files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("ليست نسخة Git")
        uuid = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
        bad = re.compile(rf"eyJ[\w-]{{20,}}\.[\w-]+\.|key:\s*{uuid}|[\w.+-]+@(?:gmail|yahoo|hotmail|outlook)\.com")
        for f in filter(None, files):
            p = ROOT / f
            if p.suffix in (".py", ".md", ".json", ".js", ".html", ".csv", ".yml", ".txt", ".geojson") and p.exists():
                self.assertIsNone(bad.search(p.read_text("utf-8", "ignore")), f)


class CapEscapingTest(unittest.TestCase):
    def test_hostile_text_stays_text(self):
        cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
        cfg["protocols"] = json.loads((ROOT / "config/protocols.json").read_text("utf-8"))
        ev = [{"level": 2, "met": True, "conditions": [{"met": True, "label": EVIL, "value": 1, "rule": "> 0"}]}]
        data = {"today": "2026-12-12", "results": [{"id": "x", "name": EVIL, "lat": 33, "lon": 44,
                                                       "hazards": {"drought": {"level": 2, "evidence": ev}}}]}
        with tempfile.TemporaryDirectory() as d:
            tasks = protocols.track({**data, "generated": "2026-12-12T08:00"}, cfg, [], {})
            for t in tasks:
                t["status"] = protocols.DONE
            data["alerts"] = [{"gov_id": "x", "hazard_id": "drought", "level": 2, "valid_until": "2027-01-15T23:59"}]
            files = report.build_cap(data, cfg, Path(d), tasks, Path(d))
            self.assertEqual(len(files), 1)
            root = ET.parse(Path(d) / "cap" / files[0]).getroot()
        ns = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
        self.assertEqual(root.find(".//c:areaDesc", ns).text, EVIL)
        self.assertIn(EVIL, root.find(".//c:description", ns).text)
        self.assertEqual(root.findall(".//img"), [])


if __name__ == "__main__":
    unittest.main()

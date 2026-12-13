"""نشر الموقع على GitHub Pages: الفحوص قبل الدفع، ودفع عادي إلى gh-pages، وربطه بالتشغيل اليومي. على مستودع محلي مؤقت، بلا شبكة."""
import json
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import daily
import publish_pages as P


def sh(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


class PublishTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.remote = self.d / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        self.repo = self.d / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        for k, v in (("user.name", "Test"), ("user.email", "test@example.invalid")):
            sh(self.repo, "config", k, v)
        (self.repo / "main.txt").write_text("main")
        sh(self.repo, "add", "main.txt")
        sh(self.repo, "commit", "-qm", "main")
        sh(self.repo, "remote", "add", "origin", str(self.remote))
        self.site = self.d / "site"
        self.site.mkdir()
        for name in P.REQUIRED:
            (self.site / name).write_text(f"<p>{name}</p>")
        (self.site / "data.json").write_text(json.dumps({"data": {"generated": "2026-12-13T06:05"}}))

    def files(self):
        return set(sh(self.remote, "ls-tree", "-r", "--name-only", "gh-pages").split("\n"))

    def test_publishes_then_reports_unchanged_and_keeps_history(self):
        head = sh(self.repo, "rev-parse", "HEAD")
        state, first = P.publish(self.site, self.repo)
        self.assertEqual(state, "published")
        self.assertIn("index.html", self.files())
        self.assertIn(".nojekyll", self.files())
        self.assertIn("2026-12-13T06:05", sh(self.remote, "log", "-1", "--format=%s", "gh-pages"))
        self.assertEqual(P.publish(self.site, self.repo), ("unchanged", first))
        (self.site / "app.js").write_text("<p>v2</p>")
        state, second = P.publish(self.site, self.repo)
        self.assertEqual(state, "published")
        self.assertEqual(sh(self.remote, "rev-parse", "gh-pages^"), first)        # فوق السابق، بلا force
        # مجلد المشروع لم يُمس: الفرع والملفات والفهرس كما هي
        self.assertEqual(sh(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(sh(self.repo, "status", "--porcelain"), "")

    def test_a_removed_page_disappears_from_the_site(self):
        (self.site / "old.html").write_text("x")
        P.publish(self.site, self.repo)
        (self.site / "old.html").unlink()
        P.publish(self.site, self.repo)
        self.assertNotIn("old.html", self.files())

    def test_nothing_is_pushed_when_a_check_fails(self):
        for bad, needle in (("/Users/someone/x", "مسار محلي"), ("contact me@example.org", "عنوان بريد")):
            with self.subTest(bad=bad):
                (self.site / "app.js").write_text(bad)
                with self.assertRaises(P.PublishError) as e:
                    P.publish(self.site, self.repo)
                self.assertIn(needle, str(e.exception))
        (self.site / "app.js").write_text("ok")
        (self.site / "index.html").unlink()
        self.assertIn("ملف ناقص: index.html", P.check(self.site))
        self.assertEqual(sh(self.remote, "branch", "--list", "gh-pages"), "")

    def test_cdn_version_pins_are_not_mistaken_for_emails(self):
        (self.site / "index.html").write_text('<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>')
        self.assertEqual(P.check(self.site), [])

    def test_enabled_only_with_an_explicit_local_switch(self):
        f = self.d / "publish.json"
        self.assertFalse(P.enabled(f))
        f.write_text('{"pages": false}')
        self.assertFalse(P.enabled(f))
        f.write_text('{"pages": true}')
        self.assertTrue(P.enabled(f))
        f.write_text("not json")
        self.assertFalse(P.enabled(f))


class DailyPublishTest(unittest.TestCase):
    NOW = datetime(2026, 12, 14, 6, 0)

    def run_daily(self, build_ok=True, publish=True, publish_ok=True):
        with tempfile.TemporaryDirectory() as t:
            seen = []

            def runner(name, log):
                seen.append(name)
                return {"run.py": build_ok, "publish_pages.py": publish_ok}.get(name, True)
            r = daily.daily(self.NOW, Path(t), runner, Path(t) / "site", publish=publish)
            return r, seen

    def test_publishes_after_a_successful_build_only(self):
        r, seen = self.run_daily()
        self.assertEqual(seen[-2:], ["run.py", "publish_pages.py"])
        self.assertTrue(r["ok"])
        _, seen = self.run_daily(build_ok=False)
        self.assertNotIn("publish_pages.py", seen)
        _, seen = self.run_daily(publish=False)
        self.assertNotIn("publish_pages.py", seen)

    def test_publish_failure_is_reported_but_does_not_fail_the_run(self):
        r, _ = self.run_daily(publish_ok=False)
        self.assertTrue(r["ok"])
        self.assertFalse(r["steps"]["publish_pages.py"])
        self.assertIn("publish_pages.py فشل", daily.describe(r, self.NOW))

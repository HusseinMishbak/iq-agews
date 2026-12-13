#!/usr/bin/env python3
"""ينشر آخر بناء للوحة (site/) على GitHub Pages: فرع gh-pages في المستودع نفسه.

  python3 publish_pages.py             # ينشر إن تغيّر شيء
  python3 publish_pages.py --check     # الفحوص فقط، بلا دفع

- يعمل بأدوات git الداخلية (فهرس مؤقت وcommit-tree)، فلا يمس ملفات مجلد المشروع ولا فرعه. التشغيل اليومي يعمل منه.
- دفع عادي فوق آخر commit في gh-pages، لا force. إن رُفض لأن غيره دفع قبله، يجلب ويعيد مرة واحدة.
- لا ينشر إن فشل فحص: ملف ناقص، أو ملف أكبر من حد GitHub، أو مسار محلي من الجهاز، أو عنوان بريد.
- التشغيل اليومي يستدعيه بعد نجاح البناء فقط، وإذا وُجد data/publish.json وفيه {"pages": true}.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = ("index.html", "data.js", "app.js", "style.css", "i18n.js", "research.html", "bulletin.html")
MAX_BYTES = 95 * 1024 * 1024          # حد GitHub للملف 100 ميغابايت
TEXT = {".html", ".js", ".json", ".csv", ".md", ".xml", ".txt", ".cff", ".css"}
LOCAL_PATH = re.compile(r"/Users/[^/\s\"']+|/private/(?:tmp|var)/|/home/[^/\s\"']+/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
README = """# IQ-AgEWS: published site

This branch holds only the built output of `python3 run.py --offline --all` from `main`, served by GitHub Pages.
It is written by `publish_pages.py` (daily run). Do not edit it by hand.
"""


class PublishError(Exception):
    pass


def check(site):
    """قائمة المشكلات التي تمنع النشر (فارغة = سليم)."""
    site, issues = Path(site), []
    for name in REQUIRED:
        if not (site / name).is_file():
            issues.append(f"ملف ناقص: {name}")
    for f in sorted(p for p in site.rglob("*") if p.is_file()):
        rel = f.relative_to(site).as_posix()
        if f.stat().st_size > MAX_BYTES:
            issues.append(f"ملف أكبر من حد GitHub: {rel}")
        if f.suffix.lower() in TEXT:
            text = f.read_text("utf-8", errors="replace")
            if m := LOCAL_PATH.search(text):
                issues.append(f"مسار محلي في {rel}: {m.group(0)}")
            if m := EMAIL.search(text):
                issues.append(f"عنوان بريد في {rel}: {m.group(0)}")
    return issues


def git(repo, *args, env=None, check_rc=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    if check_rc and r.returncode:
        raise PublishError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r


def _remote_head(repo, remote, branch):
    git(repo, "fetch", "-q", remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}", check_rc=False)
    r = git(repo, "rev-parse", "-q", "--verify", f"refs/remotes/{remote}/{branch}^{{commit}}", check_rc=False)
    return r.stdout.strip() or None


def _tree(repo, site):
    """شجرة git لمحتوى الموقع مع .nojekyll وREADME، عبر فهرس مؤقت."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(site, stage)
        (stage / ".nojekyll").write_text("")
        (stage / "README.md").write_text(README, "utf-8")
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        gitdir = git(repo, "rev-parse", "--absolute-git-dir").stdout.strip()
        base = ["--git-dir", gitdir, "--work-tree", str(stage)]
        git(repo, *base, "add", "-A", "-f", ".", env=env)
        return git(repo, *base, "write-tree", env=env).stdout.strip()


def publish(site=ROOT / "site", repo=ROOT, remote="origin", branch="gh-pages", message=None):
    """ينشر ويعيد (الحالة، commit). الحالة: published أو unchanged. يرفع PublishError عند أي فشل."""
    site = Path(site)
    if issues := check(site):
        raise PublishError("لم يُنشر شيء: " + "؛ ".join(issues[:10]))
    generated = ""
    if (site / "data.json").is_file():
        generated = json.loads((site / "data.json").read_text("utf-8")).get("data", {}).get("generated", "")
    tree = _tree(repo, site)
    for attempt in (1, 2):
        parent = _remote_head(repo, remote, branch)
        if parent and git(repo, "rev-parse", f"{parent}^{{tree}}").stdout.strip() == tree:
            return "unchanged", parent
        msg = message or f"Publish IQ-AgEWS site built {generated}".strip()
        commit = git(repo, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg).stdout.strip()
        r = git(repo, "push", "-q", remote, f"{commit}:refs/heads/{branch}", check_rc=False)
        if r.returncode == 0:
            return "published", commit
        if attempt == 2 or "rejected" not in (r.stderr + r.stdout):
            raise PublishError(f"فشل الدفع: {(r.stderr or r.stdout).strip()}")
    raise PublishError("فشل الدفع")


def enabled(path=ROOT / "data" / "publish.json"):
    try:
        return bool(json.loads(Path(path).read_text("utf-8")).get("pages"))
    except (OSError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser(description="نشر اللوحة على GitHub Pages")
    ap.add_argument("--check", action="store_true", help="الفحوص فقط، بلا دفع")
    ap.add_argument("--site", default=str(ROOT / "site"))
    a = ap.parse_args()
    if a.check:
        issues = check(a.site)
        print("\n".join(issues) if issues else "الفحوص سليمة.")
        sys.exit(bool(issues))
    try:
        state, commit = publish(a.site)
    except PublishError as e:
        sys.exit(str(e))
    print(("نُشر" if state == "published" else "لا تغيير منذ آخر نشر") + f": gh-pages {commit[:7]}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""ينشر آخر بناء للوحة (site/) على GitHub Pages: فرع gh-pages في المستودع نفسه.

  python3 publish_pages.py             # ينشر إن تغيّر شيء
  python3 publish_pages.py --check     # الفحوص فقط، بلا دفع

- يعمل بأدوات git الداخلية (فهرس مؤقت وcommit-tree)، فلا يمس ملفات مجلد المشروع ولا فرعه. التشغيل اليومي يعمل منه.
- دفع عادي فوق آخر commit في gh-pages، لا force. إن رُفض لأن غيره دفع قبله، يجلب ويعيد مرة واحدة.
- لا ينشر إن فشل فحص: ملف ناقص، أو ملف أكبر من حد GitHub، أو مسار محلي من الجهاز، أو عنوان بريد.
- التشغيل اليومي يستدعيه بعد نجاح البناء فقط، وإذا وُجد data/publish.json وفيه {"pages": true}.
- أرشيف مؤرَّخ: حزمة الباحثين (zip) وبيان بصماتها تُحفظ في archive/YYYY-MM-DD/ مع أول نشر في ذلك اليوم، ولا تُغيَّر بعده.
  الأرشيف القديم يُنقل من gh-pages كما هو في كل نشر، فلا يُحذف شيء منه. الفهرس في archive/index.json وarchive/index.html.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = ("index.html", "data.js", "app.js", "style.css", "i18n.js", "research.html", "services.html", "bulletin.html")
MAX_BYTES = 95 * 1024 * 1024          # حد GitHub للملف 100 ميغابايت
TEXT = {".html", ".js", ".json", ".csv", ".md", ".xml", ".txt", ".cff", ".css"}
LOCAL_PATH = re.compile(r"/Users/[^/\s\"']+|/private/(?:tmp|var)/|/home/[^/\s\"']+/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
README = """# IQ-AgEWS: published site

This branch holds only the built output of `python3 run.py --offline --all` from `main`, served by GitHub Pages.
It is written by `publish_pages.py` (daily run). Do not edit it by hand.
"""


ARCHIVE = "archive"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")


class PublishError(Exception):
    pass


def _carry_archive(repo, parent, stage):
    """ينسخ مجلد الأرشيف من آخر commit في gh-pages إلى مجلد التجهيز كما هو، ملفاً ملفاً بلا تغيير."""
    if not parent:
        return
    listing = git(repo, "ls-tree", "-r", "-z", parent, "--", ARCHIVE).stdout
    for entry in filter(None, listing.split("\0")):
        meta, path = entry.split("\t", 1)
        mode, kind, obj = meta.split()
        parts = Path(path).parts
        if kind != "blob" or mode not in ("100644", "100755") or parts[0] != ARCHIVE or ".." in parts:
            raise PublishError(f"ملف غير متوقع في الأرشيف المنشور: {path}")
        out = Path(stage) / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(subprocess.run(["git", "-C", str(repo), "cat-file", "blob", obj], capture_output=True, check=True).stdout)


def _snapshot(site, stage):
    """يضيف حزمة اليوم إلى الأرشيف إن لم تكن فيه، ويعيد كتابة الفهرس. يعيد تاريخ اللقطة المضافة أو None."""
    site, arc = Path(site), Path(stage) / ARCHIVE
    added = None
    meta = json.loads((site / "data.json").read_text("utf-8")) if (site / "data.json").is_file() else {}
    R = meta.get("research") or {}
    z = site / (R.get("archive") or {}).get("file", "research/iq-agews-research.zip")
    if R and not R.get("synthetic") and z.is_file() and DATE.match(R.get("generated", "")[:10]):
        day = arc / R["generated"][:10]
        if not day.exists():          # أول نشر في اليوم يُحفظ، والتالي لا يغيّره
            day.mkdir(parents=True)
            shutil.copy(z, day / z.name)
            manifest = {k: R.get(k) for k in ("generated", "status", "data_licence", "data_licence_proposed", "code_licence", "repository", "citation")}
            manifest["archive"] = {**R["archive"], "file": z.name}
            manifest["files"] = [{**f, "file": f["file"].split("/", 1)[-1]} for f in R.get("files", [])]
            (day / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
            added = day.name
    days = sorted((d for d in arc.iterdir() if d.is_dir() and DATE.match(d.name) and (d / "manifest.json").is_file()), reverse=True) if arc.exists() else []
    if not days:
        return added
    index = []
    for d in days:
        m = json.loads((d / "manifest.json").read_text("utf-8"))
        index.append({"date": d.name, "generated": m.get("generated"), "zip": f"{d.name}/{m['archive']['file']}", "bytes": m["archive"]["bytes"],
                      "sha256": m["archive"]["sha256"], "manifest": f"{d.name}/manifest.json"})
    (arc / "index.json").write_text(json.dumps({"snapshots": index}, ensure_ascii=False, indent=1), "utf-8")
    rows = "".join(f'<tr><td class="ltr">{html.escape(x["date"])}</td><td class="ltr">{html.escape(x["generated"] or "")}</td>'
                   f'<td><a href="{html.escape(x["zip"])}" download>zip</a> · <a href="{html.escape(x["manifest"])}">manifest.json</a></td>'
                   f'<td class="ltr">{x["bytes"] // 1024} KB</td><td class="hash">{html.escape(x["sha256"])}</td></tr>' for x in index)
    (arc / "index.html").write_text(ARCHIVE_PAGE.replace("{rows}", rows).replace("{n}", str(len(index))), "utf-8")
    return added


ARCHIVE_PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>IQ-AgEWS – أرشيف بيانات الباحثين / Research data archive</title>
<link rel="stylesheet" href="../style.css">
<style>
  .page { max-width: 1040px; margin: 0 auto; padding: 28px 32px 60px; } h1 { font-size: 28px; font-weight: 300; }
  .hash { font-family: ui-monospace, monospace; font-size: 12px; direction: ltr; text-align: left; overflow-wrap: anywhere; }
  .ltr { direction: ltr; white-space: nowrap; } .scroll { overflow-x: auto; } [lang="en"] { direction: ltr; text-align: left; }
  @media (max-width: 640px) { .page { padding: 16px; } }
</style>
</head>
<body>
<div class="page">
<p><a href="../research.html">صفحة الباحثين</a> · <a href="../research.html?lang=en">Research page</a></p>
<h1>أرشيف بيانات الباحثين</h1>
<p>لقطة يومية من حزمة الباحثين، وعدد اللقطات {n}. كل لقطة تُحفظ مع أول نشر في يومها ولا تُغيَّر بعده، فرابطها وبصمتها ثابتان للاستشهاد. البيان (manifest.json) يذكر بصمة كل ملف داخل الحزمة. الفهرس الآلي: <a href="index.json">index.json</a>.</p>
<div lang="en"><h1>Research data archive</h1>
<p>A daily snapshot of the research package. Snapshots so far: {n}. Each snapshot is saved with the first publication of its day and never changed afterwards, so its link and fingerprint are stable for citation. The manifest (manifest.json) lists the fingerprint of every file inside the package. Machine-readable index: <a href="index.json">index.json</a>.</p></div>
<div class="scroll"><table>
<tr><th>اليوم / Date</th><th>التشغيل / Run</th><th>الملفات / Files</th><th>الحجم / Size</th><th>SHA-256 (zip)</th></tr>
{rows}
</table></div>
</div>
</body>
</html>
"""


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


def _tree(repo, site, parent=None):
    """شجرة git لمحتوى الموقع مع .nojekyll وREADME والأرشيف المؤرَّخ، عبر فهرس مؤقت."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(site, stage)
        if (stage / ARCHIVE).exists():
            shutil.rmtree(stage / ARCHIVE)          # الأرشيف مصدره gh-pages وحده، لا البناء المحلي
        _carry_archive(repo, parent, stage)
        _snapshot(site, stage)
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
    for attempt in (1, 2):
        parent = _remote_head(repo, remote, branch)
        tree = _tree(repo, site, parent)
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

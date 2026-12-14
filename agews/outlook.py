"""النشرة الزراعية الوطنية الشهرية غير الرسمية (المحور 11): أعداد يُعدّها إنسان في config/outlook/YYYY-MM.json.

كل عدد يلخّص ما تقوله المنتجات الدولية عن العراق ذلك الشهر، منسوباً إلى مصدره وتاريخه. لا يدخل شيء منه في حساب
المستويات. الصفحة outlook.html تجمعه مع حالة المنظومة في التشغيل نفسه.
"""
import json
import re
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "config" / "outlook"
STATUSES = ("checked", "no_iraq_mention", "stale", "not_checked")
SIGNALS = ("favourable", "concern", "no_mention")
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate(issue, name=""):
    """أخطاء العدد. عدد فيه خطأ لا يُنشر."""
    e = []
    w = lambda msg: e.append(f"{name}: {msg}")
    if not MONTH.match(str(issue.get("month", ""))):
        w("month يجب أن يكون YYYY-MM")
    elif name and Path(name).stem != issue["month"]:
        w("اسم الملف لا يطابق month")
    if issue.get("status") != "unofficial":
        w("status يجب أن يكون unofficial")
    if not DAY.match(str(issue.get("prepared", ""))):
        w("prepared يجب أن يكون YYYY-MM-DD")
    for lang in ("ar", "en"):
        for f in ("editor_note", "prepared_by"):
            if not issue.get(f"{f}_{lang}"):
                w(f"{f}_{lang} فارغ")
    ids = set()
    for s in issue.get("sources") or []:
        sid = s.get("id", "?")
        if sid in ids:
            w(f"{sid}: معرّف مكرر")
        ids.add(sid)
        if s.get("status") not in STATUSES:
            w(f"{sid}: status غير معروف")
        if not str(s.get("url", "")).startswith("https://"):
            w(f"{sid}: url يجب أن يبدأ بـ https://")
        for lang in ("ar", "en"):
            for f in ("name", "licence"):
                if not s.get(f"{f}_{lang}"):
                    w(f"{sid}: {f}_{lang} فارغ")
        if s.get("status") == "not_checked":
            continue
        if not DAY.match(str(s.get("issue_date") or "")):
            w(f"{sid}: issue_date يجب أن يكون YYYY-MM-DD")
        for lang in ("ar", "en"):
            if not s.get(f"summary_{lang}"):
                w(f"{sid}: summary_{lang} فارغ")
    if not ids:
        w("لا مصادر")
    zones = json.loads((DIR.parent / "governorates.json").read_text("utf-8"))["zones"]
    for c in issue.get("cross_check") or []:
        if c.get("zone") not in zones:
            w(f"cross_check: منطقة غير معروفة {c.get('zone')}")
        for g in c.get("signals") or []:
            if g.get("source") not in ids:
                w(f"cross_check/{c.get('zone')}: مصدر غير موجود في sources: {g.get('source')}")
            if g.get("signal") not in SIGNALS:
                w(f"cross_check/{c.get('zone')}: إشارة غير معروفة {g.get('signal')}")
            if not (g.get("note_ar") and g.get("note_en")):
                w(f"cross_check/{c.get('zone')}/{g.get('source')}: الملاحظة ناقصة")
    return e


def load(d=DIR):
    """الأعداد الصالحة، الأحدث أولاً، والأخطاء. لا يُستبعد عدد بصمت: كل خطأ يُعاد ليظهر."""
    issues, errors = [], []
    for p in sorted(Path(d).glob("*.json"), reverse=True):
        try:
            x = json.loads(p.read_text("utf-8"))
        except json.JSONDecodeError as ex:
            errors.append(f"{p.name}: JSON غير صالح ({ex})")
            continue
        bad = validate(x, p.name)
        errors += bad
        if not bad:
            issues.append({k: v for k, v in x.items() if not k.startswith("_")})
    return issues, errors

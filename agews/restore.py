"""تمرين الاستعادة (جاهزية المرحلة F).

يستعيد نسخة احتياطية يومية (من daily.py) إلى مجلد مؤقت، ولا يمس data/، ثم يفحص:
  - عمر النسخة: أحدث من max_age_days.
  - الاكتمال: كل ملف لا يُعاد توليده وموجود في data/ له نسخة.
  - السلامة: كل ملف JSON يُقرأ بعد الاستعادة.
  - سجل تجربة الظل: سلسلة sha256 سليمة في النسخة، والسجل الحي امتداد لها لا بديل عنها.
"""
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from . import pilot

DAY = "????-??-??"


def latest(dest):
    days = sorted(p for p in Path(dest).glob(DAY) if p.is_dir())
    return days[-1] if days else None


def drill(day, live, precious, today=None, max_age_days=2):
    """[(الفحص، ناجح، تفصيل)]. day: مجلد نسخة يومية. live: مجلد data/ الحي."""
    day, live, today = Path(day), Path(live), today or date.today()
    out = []
    try:
        age = (today - date.fromisoformat(day.name)).days
        out.append(("عمر النسخة", age <= max_age_days, f"{age} يوم (الحد {max_age_days})"))
    except ValueError:
        out.append(("عمر النسخة", False, f"اسم مجلد غير تاريخي: {day.name}"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(day, tmp / "restored")
        r = tmp / "restored"
        missing = [f for f in precious if (live / f).exists() and not (r / f).exists()]
        out.append(("الاكتمال", not missing, "كل الملفات الحية لها نسخة" if not missing else "ناقص: " + "، ".join(missing)))
        bad = []
        for f in sorted(r.glob("*.json")):
            try:
                json.loads(f.read_text("utf-8"))
            except (ValueError, UnicodeDecodeError) as e:
                bad.append(f"{f.name}: {e.__class__.__name__}")
        out.append(("قراءة JSON", not bad, f"{len(list(r.glob('*.json')))} ملف" if not bad else "، ".join(bad)))
        live_logs = {p.name: p for p in (live / "pilot").glob("*.jsonl")}
        for name, lp in sorted(live_logs.items()):
            bp = r / "pilot" / name
            if not bp.exists():
                out.append((f"سجل الظل {name}", False, "لا نسخة منه"))
                continue
            ok, n, err = pilot.verify(bp)
            if not ok:
                out.append((f"سجل الظل {name}", False, f"النسخة تالفة: {err}"))
                continue
            lok, ln, lerr = pilot.verify(lp)
            brecs, lrecs = pilot.read_log(bp), pilot.read_log(lp)
            prefix = lrecs[:len(brecs)] == brecs
            if not lok:
                out.append((f"سجل الظل {name}", False, f"السجل الحي تالف ({lerr}) والنسخة سليمة بـ{n} سجل: استعدها"))
            elif not prefix:
                out.append((f"سجل الظل {name}", False, "السجل الحي ليس امتداداً للنسخة: حُذف منه أو أُعيدت كتابته"))
            else:
                out.append((f"سجل الظل {name}", True, f"النسخة {n} سجل، والحي {ln}"))
    return out

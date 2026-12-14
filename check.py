#!/usr/bin/env python3
"""هل المنظومة جاهزة للاختبار على هذا الجهاز؟ أمر واحد، بلا إنترنت، ولا يغيّر بياناتك.

  python3 check.py

يفحص: إصدار Python، والاختبارات الآلية، وبيئة الاختبار الاصطناعية، ثم حالة البيانات الحقيقية واللوحة.
نقص البيانات الحقيقية تنبيه لا فشل: بيئة الاختبار تعمل بدونها.
"""
import json
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OK, WARN, BAD = "✓", "!", "✗"


def python_version():
    v = sys.version_info
    return (OK if v >= (3, 10) else BAD), "Python", f"{v[0]}.{v[1]}.{v[2]}" + ("" if v >= (3, 10) else " – يلزم 3.10 أو أحدث")


def unit_tests():
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, capture_output=True, text=True)
    lines = [x for x in p.stderr.splitlines() if x.startswith(("Ran ", "FAILED", "FAIL:", "ERROR:"))]
    return (OK if p.returncode == 0 else BAD), "الاختبارات الآلية", "؛ ".join(lines[-3:] if p.returncode else lines[-1:])


def sandbox_checks():
    import sandbox
    res = sandbox.build(log=lambda *_: None)
    bad = [text for _, ok, text in res if not ok]
    return (BAD if bad else OK), "بيئة الاختبار", f"{len(res) - len(bad)} من {len(res)} فحصاً ناجح" + "".join(f"\n      {BAD} {b}" for b in bad)


def real_data():
    from agews import cache as C, cropmask
    govs = [g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]]
    rows = []
    for kind, name in (("archive_era5land", "ERA5-Land"), ("fc16", "توقع 16 يوماً"), ("dust", "توقع الغبار"), ("river", "تصريف الأنهار"), ("seas", "التوقع الموسمي")):
        need = [g for g in govs if kind != "river" or g.get("river_point")]
        st = [C.freshness(f"{kind}_{g['id']}")["status"] for g in need]
        good = sum(s in ("fresh", "stale") for s in st)
        rows.append((OK if good == len(need) else WARN, f"بيانات: {name}", f"{good} من {len(need)} محافظة صالحة" + (f"، {st.count('expired')} منتهية الصلاحية" if "expired" in st else "")))
    for product, parts, name in (("asis", {"asis": "asis_vhi_v2.json"}, "FAO ASIS"),
                                 ("wapor", {f"wapor_{k}": f"wapor_{k}.json" for k in ("aeti", "npp", "rsm")}, "FAO WaPOR"),
                                 ("chirps", {"chirps3": "chirps3.json"}, "CHIRPS v3")):
        old = set().union(*(cropmask.outdated(k, C.CACHE) for k in parts))
        if not all((C.CACHE / f).exists() for f in parts.values()):
            rows.append((WARN, f"بيانات: {name}", f"غير مستوردة: python3 import_{product}.py"))
        else:
            rows.append((WARN if old else OK, f"بيانات: {name}", f"{len(old)} محافظات تنتظر إعادة الجلب" if old else "مستوردة لكل المحافظات"))
    from agews import imerg
    if (C.CACHE / "imerg.json").exists():
        old = cropmask.outdated("imerg", C.CACHE)
        rows.append((WARN if old else OK, "بيانات: IMERG", f"{len(old)} محافظات تنتظر إعادة الجلب" if old else "مستوردة"))
    else:
        try:
            note = "الرمز محفوظ ولم تُستورد: python3 import_imerg.py" if imerg.token() else "اختياري: ينتظر رمز Earthdata"
        except imerg.ImergError as e:
            note = str(e)
        rows.append((WARN, "بيانات: IMERG", note))
    rows += token_rows()
    return rows


TOKEN_WARN_DAYS = 30


def token_rows(today=None):
    """تنبيه قبل انتهاء رمز Earthdata (IMERG والتحقق من MODIS). الرمز لا يُطبع."""
    from agews import imerg
    try:
        tok = imerg.token()
    except imerg.ImergError as e:
        return [(WARN, "رمز Earthdata", str(e))]
    if not tok:
        return []
    exp = imerg.token_expiry(tok)
    if exp is None:
        return [(WARN, "رمز Earthdata", "تعذّرت قراءة تاريخ الانتهاء")]
    left = (exp - (today or date.today())).days
    if left < 0:
        return [(WARN, "رمز Earthdata", f"انتهى في {exp}. يجدّده صاحب الحساب")]
    return [(WARN if left <= TOKEN_WARN_DAYS else OK, "رمز Earthdata", f"ينتهي في {exp} (بعد {left} يوماً)" + ("؛ جدّده الآن" if left <= TOKEN_WARN_DAYS else ""))]


def dashboard():
    p = ROOT / "site" / "data.json"
    if not p.exists():
        return WARN, "اللوحة الحقيقية", "لم تُبنَ بعد: python3 run.py --all"
    d = json.loads(p.read_text("utf-8"))["data"]
    age = (datetime.now() - datetime.fromisoformat(d["generated"])).total_seconds() / 3600
    n = sum(not r.get("skipped") for r in d["results"])
    note = " – تتضمن بيانات عرض تجريبية" if d.get("demo") else ""
    return (WARN if age > 24 or note else OK), "اللوحة الحقيقية", f"{n} محافظة، بُنيت قبل {age:.0f} ساعة{note}"


def daily_run():
    import daily
    r = daily.last_run()
    late = not r or not r.get("last_ok") or (datetime.now() - datetime.fromisoformat(r["last_ok"])).total_seconds() > 36 * 3600
    return (WARN if late or not r["ok"] or (r.get("fallbacks") or [0])[0] else OK), "التشغيل اليومي", daily.describe(r)


def main():
    rows = [python_version()]
    if rows[0][0] == OK:
        for step in (unit_tests, sandbox_checks, real_data, dashboard, daily_run):
            r = step()
            rows += r if isinstance(r, list) else [r]
    for mark, name, text in rows:
        print(f"  {mark} {name}: {text}")
    bad, warn = [r for r in rows if r[0] == BAD], [r for r in rows if r[0] == WARN]
    print("\n" + ("غير جاهزة: أصلح البنود المعلَّمة بـ✗." if bad else "جاهزة للاختبار. ابدأ بـ: python3 sandbox.py --serve"
                  + ("\nالتنبيهات (!) تخص البيانات الحقيقية فقط. للتحديث: python3 run.py --all" if warn else "")))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()

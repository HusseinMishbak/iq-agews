#!/usr/bin/env python3
"""التشغيل اليومي: يحدّث البيانات ويبني اللوحة ويسجّل النتيجة. يصلح لجدولة النظام (launchd أو cron).

  python3 daily.py                     # تشغيل واحد الآن
  python3 daily.py --status            # نتيجة آخر تشغيل
  python3 daily.py --print-schedule    # يطبع إعداد الجدولة، ولا يثبّت شيئاً

- لا يعمل تشغيلان معاً (قفل).
- ASIS وWaPOR وCHIRPS (وIMERG إن حُفظ رمز Earthdata) تُحدَّث كل 7 أيام. فشلهما لا يوقف اللوحة.
- اللوحة تُكتب في آخر خطوة، فيبقى البناء السابق إن فشل ما قبلها.
- نجاح التشغيل لا يعني بيانات جديدة: يُذكر عدد المدخلات التي استُخدمت من المخزن بعد فشل جلبها.
- سجل التوقعات والإنذارات والمهام وسجل تجربة الظل (data/pilot/) يُنسخ يومياً إلى ~/IQ-AgEWS-backup (آخر 30 يوماً)،
  وإلى نسخة ثانية في AGEWS_BACKUP_MIRROR إن حُددت (مجلد متزامن أو قرص خارجي).
- النشرة البريدية تُرسل إن كان enabled: true في ~/.iq-agews-mail.json (send_bulletin.py). فشلها يُذكر ولا يُفشل التشغيل.
- الموقع المنشور (GitHub Pages) يُحدَّث بعد نجاح البناء فقط، إن كان {"pages": true} في data/publish.json (publish_pages.py).
  فشل النشر يُذكر ولا يُفشل التشغيل، ويبقى المنشور على آخر نسخة سليمة.
- السجلات في data/logs/ (آخر 30 يوماً)، والنتيجة في data/last_run.json.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import publish_pages
from agews import imerg, kpi, mailer

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
IMPORT_DAYS, KEEP_LOGS = 7, 30
STEPS = {"run.py": (["run.py", "--all"], 3 * 3600), "import_asis.py": (["import_asis.py"], 2 * 3600), "import_wapor.py": (["import_wapor.py"], 2 * 3600),
         "import_chirps.py": (["import_chirps.py"], 2 * 3600), "import_imerg.py": (["import_imerg.py"], 2 * 3600), "send_bulletin.py": (["send_bulletin.py", "--send"], 900),
         "publish_pages.py": (["publish_pages.py"], 900)}


def last_run(data=DATA):
    p = Path(data) / "last_run.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def imerg_ready():
    """رمز Earthdata محفوظ. ملف بصلاحية خاطئة يُعد جاهزاً، ليظهر الخطأ في السجل بدل أن يسكت."""
    try:
        return bool(imerg.token())
    except imerg.ImergError:
        return True


def step(name, log):
    args, timeout = STEPS[name]
    log.write(f"\n===== {name} {datetime.now():%Y-%m-%d %H:%M:%S}\n")
    log.flush()
    try:
        return subprocess.run([sys.executable, "-u", *args], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=timeout).returncode == 0
    except subprocess.TimeoutExpired:
        log.write(f"تجاوز المهلة ({timeout} ث)\n")
        return False


def fallbacks(site=ROOT / "site"):
    """(مدخلات من المخزن بعد فشل الجلب، مجموع المدخلات) في آخر بناء."""
    p = Path(site) / "data.json"
    if not p.exists():
        return None
    st = [f.get("mode") for r in json.loads(p.read_text("utf-8"))["data"]["results"] for f in (r.get("data_status") or {}).values()]
    return [st.count("cache_fallback"), len(st)]


BACKUP = Path.home() / "IQ-AgEWS-backup"
MIRROR_ENV = "AGEWS_BACKUP_MIRROR"      # نسخة ثانية خارج الجهاز (مجلد متزامن أو قرص خارجي)، يحددها صاحب الجهاز
PRECIOUS = ("forecast_log.json", "seasonal_forecasts.json", "alerts_log.json", "action_tasks.json", "cap_state.json")     # لا يمكن إعادة توليدها


def backup(data, now, dest=None):
    """نسخة يومية خارج مجلد المشروع، تُحفظ آخر 30. فشلها يُذكر ولا يُفشل التشغيل."""
    dest = Path(dest or BACKUP)
    try:
        day = dest / f"{now:%Y-%m-%d}"
        files = [Path(data) / f for f in PRECIOUS if (Path(data) / f).exists()]
        trial = sorted((Path(data) / "pilot").glob("*.jsonl"))       # سجل تجربة الظل: لا يُعاد توليده
        if not files and not trial:
            return None
        day.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, day / f.name)
        if trial:
            (day / "pilot").mkdir(exist_ok=True)
            for f in trial:
                shutil.copy2(f, day / "pilot" / f.name)
        for old in sorted(dest.glob("????-??-??"))[:-KEEP_LOGS]:
            for f in old.glob("*.json"):
                f.unlink()
            for f in old.glob("pilot/*.jsonl"):
                f.unlink()
            if (old / "pilot").is_dir():
                (old / "pilot").rmdir()
            old.rmdir()
        return str(day)
    except OSError as e:
        return f"فشل: {e}"


def daily(now=None, data=DATA, runner=step, site=ROOT / "site", mail=False, imerg=False, publish=False):
    """يعيد {started, finished, ok, steps, imports}، أو None إن كان تشغيل آخر قائماً."""
    import fcntl      # macOS وLinux فقط؛ --status يعمل على أي نظام
    now, data = now or datetime.now(), Path(data)
    (data / "logs").mkdir(parents=True, exist_ok=True)
    with (data / "daily.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)      # يُحرَّر تلقائياً إن توقفت العملية
        except BlockingIOError:
            return None
        prev = last_run(data)
        imports = dict(prev.get("imports", {}))
        res = {"started": now.isoformat(timespec="seconds"), "steps": {}}
        with (data / "logs" / f"{now:%Y-%m-%d}.log").open("a", encoding="utf-8") as log:
            for name in ("import_asis.py", "import_wapor.py", "import_chirps.py", *(["import_imerg.py"] if imerg else [])):      # قبل البناء، ليدخل الجديد في لوحة اليوم
                done = imports.get(name)
                if not done or (now - datetime.fromisoformat(done)).days >= IMPORT_DAYS:
                    res["steps"][name] = runner(name, log)
                    if res["steps"][name]:
                        imports[name] = res["started"]
            res["steps"]["run.py"] = runner("run.py", log)
            if publish and res["steps"]["run.py"]:      # بعد النجاح فقط: لا يُنشر بناء فاشل
                res["steps"]["publish_pages.py"] = runner("publish_pages.py", log)
            if mail:      # بعد فشل البناء أيضاً: النشرة تقول إن المنظومة لم تُحدَّث
                res["steps"]["send_bulletin.py"] = runner("send_bulletin.py", log)
        ok = res["steps"]["run.py"]
        res["fallbacks"] = fallbacks(site) if ok else None
        res.update(finished=datetime.now().isoformat(timespec="seconds"), ok=ok, imports=imports,
                   last_ok=res["started"] if ok else prev.get("last_ok"), failures=0 if ok else prev.get("failures", 0) + 1)
        res["backup"] = backup(data, now)
        if os.environ.get(MIRROR_ENV):
            res["backup_mirror"] = backup(data, now, os.environ[MIRROR_ENV])
        tmp = data / "last_run.tmp"
        tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(data / "last_run.json")
        kpi.record_run(res, data / "run_history.json")      # لمؤشر انتظام التشغيل في صفحة الأداء
        for old in sorted((data / "logs").glob("????-??-??.log"))[:-KEEP_LOGS]:
            old.unlink()
        return res


def describe(r, now=None):
    if not r:
        return "لم يعمل التشغيل اليومي بعد."
    names = "، ".join(f"{k} {'نجح' if v else 'فشل'}" for k, v in r["steps"].items())
    age = ((now or datetime.now()) - datetime.fromisoformat(r["last_ok"])).total_seconds() / 3600 if r.get("last_ok") else None
    n, total = r.get("fallbacks") or (0, 0)
    return (f"آخر تشغيل {r['started']}: {'نجح' if r['ok'] else 'فشل'} ({names}). "
            + (f"آخر نجاح قبل {age:.0f} ساعة." if age is not None else "لم ينجح أي تشغيل بعد.")
            + (f" إخفاقات متتالية: {r['failures']}." if r.get("failures") else "")
            + (f" النسخ الاحتياطي {r['backup']}." if str(r.get("backup") or "").startswith("فشل") else "")
            + (f" النسخة الثانية {r['backup_mirror']}." if str(r.get("backup_mirror") or "").startswith("فشل") else "")
            + (f" تحذير: {n} من {total} مدخلاً من المخزن لأن جلبها فشل." if n else ""))


def schedule(hour=6):
    """إعداد launchd (macOS) وcron (Linux). للطباعة فقط: التثبيت قرار صاحب الجهاز."""
    from xml.sax.saxutils import escape
    py, me = escape(sys.executable), escape(str(ROOT / "daily.py"))
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>iq.agews.daily</string>
  <key>ProgramArguments</key><array><string>{py}</string><string>{me}</string></array>
  <key>WorkingDirectory</key><string>{escape(str(ROOT))}</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>{hour}</integer><key>Minute</key><integer>0</integer></dict>
</dict></plist>
"""
    return plist, f'0 {hour} * * * cd "{ROOT}" && "{sys.executable}" daily.py'


def main():
    ap = argparse.ArgumentParser(description="التشغيل اليومي")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--print-schedule", action="store_true")
    a = ap.parse_args()
    if a.print_schedule:
        plist, cron = schedule()
        print(f"macOS – ~/Library/LaunchAgents/iq.agews.daily.plist:\n{plist}\nLinux – crontab -e:\n{cron}")
        return
    if a.status:
        print(describe(last_run()))
        return
    r = daily(mail=mailer.enabled(), imerg=imerg_ready(), publish=publish_pages.enabled())
    if r is None:
        sys.exit("تشغيل آخر قائم الآن.")
    print(describe(r))
    sys.exit(not r["ok"])


if __name__ == "__main__":
    main()

"""هطول CHIRPS v3 الشهري على الأراضي الزراعية لكل محافظة، من ملفات Climate Hazards Center مباشرة.

لماذا: مؤشرات ERA5-Land تُحسب عند نقطة مركز المحافظة. CHIRPS (0.05°، دمج أقمار صناعية ومحطات) يُؤخذ هنا متوسطاً
على النقاط الزراعية نفسها التي يستخدمها ASIS، فيصير دليلاً مستقلاً مكانياً يؤكد إشارة الجفاف أو يخالفها.

- النهائي (cogs): يكتمل في الأسبوع الثالث من الشهر التالي. ملف عالمي لكل شهر، يُقرأ منه جزء العراق فقط.
- الأولي (prelim): بعد أيام من نهاية الشهر، بمحطات أقل وضبط جودة أخف. يُستخدم حتى يصدر النهائي فيحل محله.

حل محل الإصدار 2 عبر ClimateSERV، الذي أعلن منتجه انتهاء إنتاجه بعد كانون الأول 2026. لا يُخلط الإصداران:
v3 أرطب عموماً لأنه يصحح نقص التقاط المقاييس بسبب الرياح.
لا يرفع مستوى إنذار؛ يدخل الثقة فقط.
"""
import json
import re
import ssl
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import cog, cropmask

BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/"
FINAL, PRELIM = BASE + "monthly/global/cogs/", BASE + "prelim/monthly/global/tifs/"
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
FILE = "chirps3.json"
START = "1991-01"
MIN_VALID = 0.8      # أقل نسبة نقاط صالحة لقبول الشهر
MAX_LAG_MONTHS = 3   # أقدم من ذلك: لا يؤكد إشارة الشهر الجاري ولا يخالفها


def _pause(e, attempt):
    """ثواني الانتظار قبل الإعادة. الخادم يحدّ الطلبات (429)، فتُحترم المهلة التي يطلبها."""
    if getattr(e, "code", None) in (429, 503):
        ra = (getattr(e, "headers", None) or {}).get("Retry-After", "")
        return min(int(ra), 600) if str(ra).isdigit() else 60 * (attempt + 1)
    return 5 * (attempt + 1)


def patient(fn, tries=5, sleep=time.sleep):
    for k in range(tries):
        try:
            return fn()
        except Exception as e:
            if k == tries - 1:
                raise
            sleep(_pause(e, k))


def _list(url):
    req = urllib.request.Request(url, headers={"User-Agent": "IQ-AgEWS-chirps/0.3"})
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
        return r.read().decode("utf-8", "replace")


def months(url, get=_list):
    """{YYYY-MM: رابط} من فهرس المجلد."""
    return {f"{y}-{m}": f"{url}{f}" for f, y, m in re.findall(r'href="(chirps-v3\.0\.(\d{4})\.(\d{2})\.(?:cog|tif))"', get(url)) if f"{y}-{m}" >= START}


def read_month(url, pts, owner, retries=5, sleep=time.sleep, opener=cog.COG):
    """{gov: {"mean": mm, "n": نقاط صالحة}}. القيم السالبة nodata. محافظة بنقاط قليلة لا متوسط لها."""
    vals = patient(lambda: opener(url).sample(pts, 0), retries, sleep)
    acc = {}
    for v, gid in zip(vals, owner):
        a = acc.setdefault(gid, [0, []])
        a[0] += 1
        if v is not None and 0 <= v < 5000:      # 5000 مم في شهر: قيمة تالفة لا مطر. NaN يسقط في المقارنة
            a[1].append(v)
    return {gid: {"mean": round(sum(v) / len(v), 2), "n": len(v)} for gid, (n, v) in acc.items() if len(v) >= MIN_VALID * n}


def load():
    p = CACHE / FILE
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def _save(d):
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / (FILE + ".tmp")
    tmp.write_text(json.dumps(dict(sorted(d.items()))), "utf-8")
    tmp.replace(CACHE / FILE)


def import_archive(workers=2, log=print, get=_list, reader=read_month, pool=ProcessPoolExecutor):
    """يسحب الأشهر الناقصة ويُستأنف. {YYYY-MM: {"prelim": bool, "gov": {...}}}."""
    points = cropmask.load()
    pts = [p for ps in points.values() for p in ps]
    owner = [gid for gid, ps in points.items() for _ in ps]
    data = load()
    if data and cropmask.outdated("chirps3", CACHE):      # تغيّرت النقاط: السجل كله بنقاط أخرى
        log("  CHIRPS: تغيّرت النقاط الزراعية، يُعاد السجل كاملاً")
        data = {}
    final = patient(lambda: months(FINAL, get))
    prelim = {m: u for m, u in patient(lambda: months(PRELIM, get)).items() if m > max(final, default="")}
    todo = [(m, u, False) for m, u in sorted(final.items()) if m not in data or data[m]["prelim"]]
    todo += [(m, u, True) for m, u in sorted(prelim.items())]
    log(f"  CHIRPS v3: {len(final)} شهراً نهائياً و{len(prelim)} أولياً، يُجلب {len(todo)}")
    failed = []
    with pool(workers) as ex:
        jobs = [(m, p, ex.submit(reader, u, pts, owner)) for m, u, p in todo]
        for n, (m, p, job) in enumerate(jobs, 1):
            try:
                data[m] = {"prelim": p, "gov": job.result()}
            except Exception as e:  # noqa: BLE001 – الشهر يُعاد في التشغيل التالي
                failed.append(m)
                log(f"    {m}: {type(e).__name__}: {e}")
            if n % 20 == 0 or n == len(jobs):
                _save(data)
                if n == 20 or n == len(jobs):      # النقاط الحالية موسومة من أول حفظ، فيُستأنف السجل لا يُعاد
                    cropmask.stamp("chirps3", points, CACHE)
                log(f"    CHIRPS {n}/{len(jobs)} ({m})")
    return {"months": len(data), "last": max(data, default=None), "prelim": [m for m in data if data[m]["prelim"]], "failed": failed}


def monthly_series():
    """{gov: {YYYY-MM: {"p", "complete", "prelim"}}}: مدخل standardized_index مباشرة."""
    old, out = cropmask.outdated("chirps3", CACHE), {}
    for m, rec in load().items():
        for gid, v in rec["gov"].items():
            if gid not in old:
                out.setdefault(gid, {})[m] = {"p": v["mean"], "complete": True, "prelim": rec["prelim"]}
    return out


def usable(month, reference):
    """شهر CHIRPS قريب من شهر إشارة الجفاف بما يكفي ليؤكدها أو يخالفها."""
    d = lambda s: int(s[:4]) * 12 + int(s[5:7])  # noqa: E731
    return abs(d(reference) - d(month)) <= MAX_LAG_MONTHS

"""هطول CHIRPS اليومي بمتوسط مساحي على الأراضي الزراعية لكل محافظة، عبر واجهة ClimateSERV (SERVIR/NASA).

لماذا: مؤشرات ERA5-Land تُحسب عند نقطة مركز المحافظة. CHIRPS (0.05°، دمج أقمار صناعية ومحطات)
يُؤخذ هنا متوسطاً على خلايا الأراضي الزراعية نفسها التي يستخدمها ASIS (config/asis_cropland_points.json)،
فيصير دليلاً مستقلاً مكانياً يؤكد إشارة الجفاف أو يخالفها.

حدود: النسخة المتاحة في ClimateSERV تتأخر نحو شهرين ونصف، فـ CHIRPS لا يحل محل ERA5-Land
في الرصد الجاري، بل يُستخدم للتقاطع وللتحقق من اتفاق المصدرين على السجل.
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from . import cropmask

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://climateserv.servirglobal.net/api/"
DATATYPE_CHIRPS = 0
OP_AVERAGE = 5
CHUNK_YEARS = 10  # طلب واحد لـ 36 سنة يفشل؛ عشر سنوات تكتمل في نحو دقيقة
START = "1991-01-01"


def cropland_geometry(gov_id, path=None):
    """MultiPolygon من مربعات الشبكة حول نقاط الأراضي الزراعية للمحافظة."""
    p = Path(path or ROOT / "config" / "asis_cropland_points.json")
    g = json.loads(p.read_text("utf-8"))["governorates"].get(gov_id)
    if not g or not g.get("points"):
        return None
    h = g["step"] / 2
    return {"type": "MultiPolygon", "coordinates": [
        [[[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h], [x - h, y - h]]] for x, y in g["points"]]}


def _http(url, data=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "iq-agews"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8")


def area_average(geometry, begin, end, poll=4, max_wait=900, http=_http, sleep=time.sleep):
    """{yyyy-mm-dd: mm} لمتوسط CHIRPS اليومي داخل الهندسة بين تاريخين (شاملين)."""
    q = {"datatype": DATATYPE_CHIRPS, "begintime": begin.strftime("%m/%d/%Y"), "endtime": end.strftime("%m/%d/%Y"),
         "intervaltype": 0, "operationtype": OP_AVERAGE, "dateType_Category": "default",
         "isZip_CurrentDataType": False, "geometry": json.dumps(geometry)}
    jid = json.loads(http(BASE + "submitDataRequest/", urllib.parse.urlencode(q).encode()))[0]
    waited = 0
    while True:
        p = float(http(BASE + f"getDataRequestProgress/?id={jid}").strip("[]"))
        if p >= 100:
            break
        if p < 0 or waited > max_wait:
            raise RuntimeError(f"ClimateSERV: الطلب {jid} لم يكتمل (التقدم {p})")
        sleep(poll)
        waited += poll
    data = json.loads(http(BASE + f"getDataFromRequest/?id={jid}")).get("data")
    if data is None:
        raise RuntimeError(f"ClimateSERV: لا بيانات في نتيجة الطلب {jid}")
    out = {}
    for x in data:
        v = x.get("value", {}).get("avg")
        # القيم السالبة أو المفقودة علامة nodata في ClimateSERV
        out[f"{x['year']:04d}-{x['month']:02d}-{x['day']:02d}"] = round(v, 2) if v is not None and v >= 0 else None
    return out


def fetch(gov, today=None, http=_http, sleep=time.sleep, log=print):
    """سلسلة {time, precipitation_sum} من 1991، بتحديث تزايدي يعيد آخر 60 يوماً (التمهيدي يُستبدل بالنهائي)."""
    from . import sources as S
    today = today or date.today()
    name = f"chirps_{gov['id']}"
    cached = None if gov["id"] in cropmask.outdated("chirps", S.CACHE) else S._load(name)   # نقاط قديمة: تُجلب من البداية
    geom = cropland_geometry(gov["id"])
    if geom is None:
        raise RuntimeError(f"لا نقاط أراضٍ زراعية للمحافظة {gov['id']}")
    start = date.fromisoformat(START)
    if cached and cached.get("time"):
        last = date.fromisoformat(cached["time"][-1])
        if (today - last).days < 90:   # التأخر المعتاد نحو 75 يوماً: لا جديد قبل ذلك
            return cached
        start = last - timedelta(days=60)
    series = {}
    a = start
    while a <= today:
        b = min(date(a.year + CHUNK_YEARS, 1, 1) - timedelta(days=1), today)
        log(f"  CHIRPS {gov['name']}: {a} → {b}")
        series.update(area_average(geom, a, b, http=http, sleep=sleep))
        a = b + timedelta(days=1)
    new = {"time": sorted(series)}
    new["precipitation_sum"] = [series[t] for t in new["time"]]
    merged = S._merge_daily(cached, new)
    S._save(name, merged, url=BASE + "submitDataRequest/")
    cropmask.stamp("chirps", [gov["id"]], S.CACHE)
    return merged

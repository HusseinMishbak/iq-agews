"""رطوبة تربة ERA5-Land على الأراضي الزراعية: 5 نقاط موزعة لكل محافظة، بدل نقطة المركز.

لماذا: رطوبة التربة مدخل مستوى "إنذار" في الجفاف، ونقطة المركز (مدينة غالباً) لا تتفق مع الأرض
الزراعية إلا في جزء من الأشهر الجافة (config/spatial_assessment.json).

النقاط: تُقسَّم النقاط الزراعية (config/asis_cropland_points.json) إلى 5 مجموعات متجاورة، وتُؤخذ النقطة
الوسطى لكل مجموعة. CDS يقبل نقطة واحدة في كل طلب، فالعدد موازنة بين التمثيل والكلفة (90 طلباً للعراق).
هذا متوسط عينة صغيرة، لا متوسط على كامل المساحة الزراعية.
"""
import calendar
import json
import math
from datetime import date, timedelta
from pathlib import Path

from . import cds, cropmask
from . import era5land as EL
from . import indicators as I

N_POINTS = 5
MIN_POINTS = 4            # أقل عدد نقاط متاحة في الشهر لحساب المتوسط
START = "1991-01-01"
LAG_DAYS = 8
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"


def _km(a, b):
    return math.hypot((a[0] - b[0]) * 111.3 * math.cos(math.radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 111.3)


def spread_points(points, n=N_POINTS, iters=25):
    """n نقاط ممثلة: k-means حتمي (بذور أبعد نقطة)، ثم أقرب نقطة فعلية إلى كل مركز، مع حجم مجموعتها."""
    pts = sorted(map(tuple, points))
    if len(pts) <= n:
        return [(list(p), 1) for p in pts]
    c0 = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    seeds = [min(pts, key=lambda p: _km(p, c0))]
    while len(seeds) < n:
        seeds.append(max(pts, key=lambda p: min(_km(p, s) for s in seeds)))
    cen, groups = list(seeds), []
    for _ in range(iters):
        groups = [[] for _ in cen]
        for p in pts:
            groups[min(range(len(cen)), key=lambda i: _km(p, cen[i]))].append(p)
        new = [(sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)) if g else c for g, c in zip(groups, cen)]
        if new == cen:
            break
        cen = new
    return [(list(min(g, key=lambda p: _km(p, c))), len(g)) for g, c in zip(groups, cen) if g]


def _path(gid, root=None):
    return Path(root or CACHE) / f"soilcrop_{gid}.json"


def load(gid, root=None):
    p = _path(gid, root)
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def fetch(gid, points, today=None, client=None, root=None, log=print):
    """متوسطات شهرية لرطوبة 0–7 سم لكل نقطة. يُستأنف، ولا يطلب إلا الأشهر المكتملة الجديدة."""
    from . import sources as S
    today = today or date.today()
    end = (today - timedelta(days=LAG_DAYS)).replace(day=1) - timedelta(days=1)   # آخر شهر مكتمل
    d = load(gid, root) or {"points": []}
    known = {tuple(p["point"]): p for p in d["points"]}
    out = []
    for xy, w in spread_points(points):
        rec = known.get(tuple(xy)) or {"point": xy, "monthly": {}}
        rec["weight"] = w
        last = max(rec["monthly"], default=None)
        start = START if last is None else (date(int(last[:4]), int(last[5:]), 28) + timedelta(days=4)).replace(day=1).isoformat()
        if start <= end.isoformat():
            client = client or cds.Client(*cds.credentials())
            a = (date.fromisoformat(start) - timedelta(days=1)).isoformat() if last else start  # ساعات أول يوم ببغداد تبدأ 21:00 UTC
            raw = client.retrieve(S.CDS_DATASET, {"variable": ["volumetric_soil_water_level_1"],
                                                  "location": {"longitude": xy[0], "latitude": xy[1]},
                                                  "date": [f"{a}/{end.isoformat()}"], "data_format": "csv"}, log=lambda *_: None, max_wait=3600)
            daily = EL.daily(EL.parse_csvs(cds.csv_texts(raw)), xy[1])
            by = {}
            for t, v in zip(daily["time"], daily["soil_moisture_0_to_7cm_mean"]):
                if v is not None and 0 <= v <= 1:
                    by.setdefault(t[:7], []).append(v)
            for m, v in by.items():
                if m >= start[:7] and len(v) >= calendar.monthrange(int(m[:4]), int(m[5:]))[1] - 1:
                    rec["monthly"][m] = round(sum(v) / len(v), 5)
            log(f"  رطوبة زراعية {gid} {xy}: حتى {max(rec['monthly'], default='—')}")
        out.append(rec)
        rest = [{**p, "weight": 0} for k, p in known.items() if k not in {tuple(r["point"]) for r in out}]
        p = _path(gid, root)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"points": out + rest}, ensure_ascii=False), "utf-8")
    return load(gid, root)


def percentiles(d, base):
    """(مئين المتوسط المرجَّح شهرياً، نسبة الوزن الزراعي الذي مئينه ≤ 20)."""
    pts = [p for p in (d or {}).get("points", []) if p["monthly"] and p.get("weight", 1)]
    if len(pts) < MIN_POINTS:
        return {}, {}
    months = sorted({m for p in pts for m in p["monthly"]})
    mean = {}
    for m in months:
        have = [(p["monthly"][m], p["weight"]) for p in pts if m in p["monthly"]]
        if len(have) == len(pts):      # تركيبة النقاط ثابتة، وإلا تغيّر المتوسط بتغيّر العينة
            mean[m] = {"sm": sum(v * w for v, w in have) / sum(w for _, w in have), "complete": True}
    each = [(I.monthly_percentile({m: {"sm": v, "complete": True} for m, v in p["monthly"].items()}, "sm", base), p["weight"]) for p in pts]
    total = sum(w for _, w in each)
    share = {m: round(100 * sum(w for pc, w in each if pc.get(m, 101) <= 20) / total) for m in mean}
    return I.monthly_percentile(mean, "sm", base), share


def load_all(root=None):
    return {gid: d for gid in (cropmask.load() or {}) if (d := load(gid, root))}

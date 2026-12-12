"""بيانات وصفية لملفات الـCache، وقواعد الصلاحية.

لكل ملف data/cache/<name>.json ملف جانبي <name>.meta.json يحفظ:
- fetched_at: وقت الجمع (UTC) – لا وقت البيانات.
- first_data_time / last_data_time: أول وآخر قيمة صالحة فعلاً في الملف.
- source_id: معرّف المصدر في config/source_registry.json.
- data_nature: reanalysis | simulation_forecast | forecast | static.
- qc: تقرير ضبط الجودة عند آخر جلب.

الملفات القديمة بلا ملف جانبي تُقرأ، ويُقدَّر وقت جمعها من وقت تعديل الملف مع وسم estimated.

قاعدة ثابتة: التوقع المنتهي الصلاحية لا يُستخدم. التوقع القديم ليس "بيانات أقل دقة"،
بل وصف لأيام مضت، واستخدامه يخلط الماضي بالمستقبل.
"""
import json
from datetime import date, datetime, timezone
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"

# key_var: المتغير الذي يحدد آخر بيانات صالحة
# max_fetch_age_h: عمر الجمع الأقصى قبل أن يصبح الملف منتهي الصلاحية (للتوقعات)
# max_data_lag_days: أقصى تأخر مقبول لآخر قيمة عن اليوم قبل وسمها "قديمة" (للسلاسل التاريخية)
KINDS = {
    "archive_era5": {"source_id": "om_era5_archive", "data_nature": "reanalysis", "key_var": "precipitation_sum",
                     "max_fetch_age_h": None, "max_data_lag_days": 15},
    "archive_era5land": {"source_id": "cds_era5_land", "data_nature": "reanalysis", "key_var": "precipitation_sum",
                         "max_fetch_age_h": None, "max_data_lag_days": 20},
    "river": {"source_id": "om_glofas", "data_nature": "simulation_forecast", "key_var": "river_discharge",
              "max_fetch_age_h": 72, "max_data_lag_days": None},
    "fc16": {"source_id": "om_forecast", "data_nature": "forecast", "key_var": "temperature_2m_max",
             "max_fetch_age_h": 48, "max_data_lag_days": None},
    "dust": {"source_id": "om_cams_dust", "data_nature": "forecast", "key_var": "dust",
             "max_fetch_age_h": 36, "max_data_lag_days": None},
    # أرشيف CAMS للغبار (أقصى يومي) منذ 2018: المناخ المرجعي للنموذج نفسه الذي يُصدر التوقع
    "dust_hist": {"source_id": "om_cams_dust", "data_nature": "reanalysis", "key_var": "dust",
                  "max_fetch_age_h": None, "max_data_lag_days": 30},
    # CHIRPS بمتوسط على الأراضي الزراعية (ClimateSERV)؛ تأخره المعتاد نحو 75 يوماً
    "chirps": {"source_id": "climateserv_chirps", "data_nature": "remote_sensing", "key_var": "precipitation_sum",
               "max_fetch_age_h": None, "max_data_lag_days": 120},
    "seas": {"source_id": "om_seas5", "data_nature": "forecast", "key_var": "precipitation_mean",
             "max_fetch_age_h": 24 * 40, "max_data_lag_days": None},
    "riverpt": {"source_id": "om_glofas", "data_nature": "static", "key_var": None,
                "max_fetch_age_h": None, "max_data_lag_days": None},
}
STATUS_AR = {
    "fresh": "حديثة",
    "stale": "قديمة (تُستخدم مع وسم)",
    "expired": "منتهية الصلاحية (لا تُستخدم)",
    "missing": "غير موجودة",
}


def _now():
    return datetime.now(timezone.utc)


def kind_of(name):
    """archive_era5_basra → archive_era5"""
    for k in sorted(KINDS, key=len, reverse=True):
        if name.startswith(k + "_"):
            return k
    return None


def data_range(obj, key_var):
    """أول وآخر طابع زمني لقيمة غير فارغة في المتغير المفتاحي."""
    if not obj or not key_var or key_var not in obj:
        return None, None
    valid = [t for t, v in zip(obj.get("time", []), obj[key_var]) if v is not None]
    return (valid[0], valid[-1]) if valid else (None, None)


def write_meta(name, obj, url=None, qc=None, now=None, root=None):
    root = Path(root or CACHE)
    kind = kind_of(name)
    spec = KINDS.get(kind, {})
    first, last = data_range(obj, spec.get("key_var"))
    meta = {"name": name, "kind": kind, "source_id": spec.get("source_id"), "data_nature": spec.get("data_nature"),
            "fetched_at": (now or _now()).isoformat(timespec="seconds"), "url": url,
            "first_data_time": first, "last_data_time": last, "n_times": len(obj.get("time", [])) if obj else 0,
            "qc": qc}
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    return meta


def read_meta(name, root=None):
    """الملف الجانبي، أو تقدير من الملف نفسه إن لم يوجد."""
    root = Path(root or CACHE)
    mp, dp = root / f"{name}.meta.json", root / f"{name}.json"
    if mp.exists():
        return json.loads(mp.read_text("utf-8"))
    if not dp.exists():
        return None
    kind = kind_of(name)
    spec = KINDS.get(kind, {})
    first, last = data_range(json.loads(dp.read_text("utf-8")), spec.get("key_var"))
    return {"name": name, "kind": kind, "source_id": spec.get("source_id"), "data_nature": spec.get("data_nature"),
            "fetched_at": datetime.fromtimestamp(dp.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
            "estimated": True, "first_data_time": first, "last_data_time": last, "qc": None}


def freshness(name, today=None, now=None, root=None):
    """حالة صلاحية ملف: fresh | stale | expired | missing، مع الأسباب."""
    today, now = today or date.today(), now or _now()
    meta = read_meta(name, root)
    kind = kind_of(name)
    spec = KINDS.get(kind, {})
    if not meta:
        return {"name": name, "kind": kind, "status": "missing", "reasons": ["لا يوجد ملف مخزن"]}
    fetched = datetime.fromisoformat(meta["fetched_at"])
    age_h = round((now - fetched).total_seconds() / 3600, 1)
    last = meta.get("last_data_time")
    out = {"name": name, "kind": kind, "source_id": meta.get("source_id"), "data_nature": meta.get("data_nature"),
           "fetched_at": meta["fetched_at"], "fetch_age_hours": age_h, "estimated": bool(meta.get("estimated")),
           "first_data_time": meta.get("first_data_time"), "last_data_time": last, "status": "fresh", "reasons": []}
    if last is None and spec.get("key_var"):
        out["status"] = "expired"
        out["reasons"].append("لا قيم صالحة في الملف")
        return out
    mx = spec.get("max_fetch_age_h")
    if mx is not None and age_h > mx:
        out["status"] = "expired"
        out["reasons"].append(f"عمر الجمع {age_h:.0f} ساعة > الحد {mx}")
    if spec.get("data_nature") == "forecast" and last and last[:10] < today.isoformat():
        out["status"] = "expired"
        out["reasons"].append(f"أفق التوقع انتهى في {last[:10]}")
    lag_max = spec.get("max_data_lag_days")
    if lag_max is not None and last:
        lag = (today - date.fromisoformat(last[:10])).days
        out["data_lag_days"] = lag
        if lag > lag_max and out["status"] == "fresh":
            out["status"] = "stale"
            out["reasons"].append(f"آخر بيانات قبل {lag} يوماً > الحد {lag_max}")
    return out


def future_only(block, today):
    """يحذف من سلسلة التوقع كل خطوة زمنية قبل اليوم. لا يُعامل الماضي على أنه توقع."""
    if not block:
        return block
    t0 = today.isoformat()
    keep = [i for i, t in enumerate(block["time"]) if t[:10] >= t0]
    return {k: ([v[i] for i in keep] if isinstance(v, list) else v) for k, v in block.items()}

#!/usr/bin/env python3
"""بيئة اختبار: بيانات اصطناعية كاملة لـ18 محافظة، بلا إنترنت ولا بيانات مخزنة، ولكل حالة نتيجة متوقعة.

  python3 sandbox.py                    # يبني المشهدين (شتاء وصيف) ويفحص النتائج
  python3 sandbox.py --serve            # ثم يعرضهما على http://localhost:8020
  python3 sandbox.py --reports f.csv    # يضيف بلاغاتك إلى مشهد الشتاء (بصيغة inputs/observations_template.csv)

تمر البيانات بخط المعالجة والعتبات والإنذارات الحقيقية. لا تلمس data/ ولا site/: الناتج في site-sandbox/.
كل رقم هنا مختلق للاختبار. لا يصف أي محافظة، ولا يقيس دقة التوقع.
"""
import argparse
import contextlib
import io
import json
import math
import random
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from agews import cache as C
from agews import firms as FI
from agews import indicators as I
from agews import manual, pipeline, protocols, report
from agews import sources as S
from agews.source_probe import load_agri_sources

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "site-sandbox"
CFG = protocols.attach(json.loads((ROOT / "config/hazards.json").read_text("utf-8")))
# الحرائق معطّلة في التشغيل الحقيقي حتى المفتاح والأرشيف؛ بيئة الاختبار تفعّلها لتختبر مسارها كاملاً
CFG["hazards"]["fire"]["operational"] = True
GCFG = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))
GOVS = {g["id"]: {**g, "pilot": True} for g in GCFG["governorates"]}
SIM = {"winter": date(2027, 1, 15), "summer": date(2027, 7, 15)}     # تواريخ ثابتة: النتيجة نفسها في أي يوم
SRC = "اصطناعي – للاختبار"
NONE, CONTEXT = "بلا بيانات", "سياق فقط"
PEOPLE = {("SIM-ENTER", "enter"), ("SIM-APPROVE", "approve")}

# الحالات: (محافظة، خطر، المستوى المتوقع، ما تختبره). ما لم يُذكر متوقع "عادي"، والمخاطر اليدوية "بلا بيانات".
CASES = {
    "winter": [
        ("ninawa", "drought", 3, "جفاف مكتمل: عجز هطول، وتربة جافة، ونبات مجهد"),
        ("sulaymaniyah", "drought", 1, "توقع موسمي جاف وحده: لا يتجاوز مراقبة، وثقته منخفضة"),
        ("kirkuk", "drought", 0, "عجز هطول بلا استمرار كافٍ: لا إنذار بعد"),
        ("duhok", "frost", 3, "برد نادر محلياً"),
        ("wasit", "dust", 2, "غبار أعلى من مئين المحافظة 98"),
        ("maysan", "flood", CONTEXT, "تصريف فوق فيضان 5 سنوات: سياق فقط، لا إنذار"),
        ("basra", "salinity", 3, "ملوحة ري 6.5 dS/m"),
        ("salahaddin", "pests", 2, "إصابة مؤكدة في قضاء، و\"لا إصابة\" في قضاء آخر: الإصابة لا تُمحى"),
        ("diyala", "pests", 1, "اشتباه بدرجة 3 غير مؤكد: يُخفض إلى مراقبة"),
        ("dhiqar", "animal_disease", 3, "مرض حيواني مؤكد"),
        ("babil", "salinity", NONE, "قيمة 3000 بوحدة خاطئة: تُرفض مع السبب، ولا تُحوَّل"),
        ("karbala", "pests", NONE, "بلاغ منتهي الصلاحية: لا يدخل القرار"),
        ("anbar", "frost", NONE, "توقع قديم: لا يُستخدم كأنه للأيام القادمة"),
        ("anbar", "heat", NONE, "توقع قديم"),
        ("anbar", "livestock_heat", NONE, "توقع قديم"),
        *[("baghdad", h, NONE, "توقف كل المصادر: لا يظهر بالأخضر") for h in ("drought", "heat", "frost", "livestock_heat", "dust", "flood")],
    ],
    "summer": [
        ("basra", "heat", 3, "أيام متتالية فوق المئين 99 و44°م"),
        ("basra", "livestock_heat", 1, "الحر الشديد يُجهد الماشية أيضاً"),
        ("ninawa", "heat", 1, "أيام متتالية فوق المئين 90 فقط"),
        ("babil", "livestock_heat", 3, "رطوبة مرتفعة مع حر معتاد: إجهاد للماشية لا للمحاصيل"),
        ("muthanna", "dust", 3, "غبار نادر محلياً"),
        ("dhiqar", "drought", 0, "صيف بلا مطر معتاد: الجفاف المناخي ليس إنذاراً"),
        ("salahaddin", "fire", 2, "كشوف حريق حقول بين عتبتي الإنذار والتنبيه لهذا الشهر"),
        ("basra", "fire", 0, "شعلة غاز دائمة: يستبعدها قناع المصادر الثابتة"),
    ],
}
REPORTS = [  # (أيام مضت، محافظة، مؤشر، قيمة، حالة، موضوع، قضاء)
    (2, "basra", "ec_dsm", 6.5, "", "", "أبو الخصيب"),
    (9, "salahaddin", "pest_level", 2, "confirmed", "السونة", "الشرقاط"),
    (2, "salahaddin", "pest_level", 0, "reported", "السونة", "بلد"),
    (3, "diyala", "pest_level", 3, "suspected", "صدأ القمح", "المقدادية"),
    (4, "dhiqar", "animal_disease_level", 3, "confirmed", "الحمى القلاعية – أبقار", "الشطرة"),
    (1, "babil", "ec_dsm", 3000, "", "", "الهاشمية"),
    (60, "karbala", "pest_level", 3, "confirmed", "الذبابة البيضاء", "الهندية"),
]


def days(a, b):
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def wave(t):
    """1 في منتصف الشتاء، و−1 في منتصف الصيف."""
    return math.cos(2 * math.pi * (date.fromisoformat(t).timetuple().tm_yday - 15) / 365)


def archive(today, seed, dry_months=0):
    """سجل يومي منذ 1991. آخر 8 أشهر معتادة تماماً، إلا آخر dry_months فبلا مطر وبتربة جافة."""
    rng, t = random.Random(seed), days(date(1991, 1, 1), today - timedelta(days=6))
    s = [wave(x) for x in t]
    d = {"time": t, "precipitation_sum": [max(0.0, rng.gauss(1.2 * max(x, 0), 2)) for x in s],
         "et0_fao_evapotranspiration": [max(0.1, 5 - 4 * x + rng.gauss(0, .5)) for x in s],
         "temperature_2m_max": [30 - 15 * x + rng.gauss(0, 2) for x in s], "temperature_2m_min": [15 - 13 * x + rng.gauss(0, 2.5) for x in s],
         "relative_humidity_2m_min": [min(90, max(5, 30 + 18 * x + rng.gauss(0, 4))) for x in s],
         "soil_moisture_0_to_7cm_mean": [min(.45, max(.05, .2 + .1 * x + rng.gauss(0, .03))) for x in s]}
    by = {}
    for i, x in enumerate(t):
        if x < "2021":
            by.setdefault(x[5:7], []).append(i)
    recent = (today - timedelta(days=245)).isoformat()[:7]
    cut = sorted({x[:7] for x in t})[-1 - dry_months] if dry_months else "9999"
    for i, x in enumerate(t):
        if x[:7] >= recent:
            dry = x[:7] >= cut
            for v in ("precipitation_sum", "et0_fao_evapotranspiration", "soil_moisture_0_to_7cm_mean"):
                d[v][i] = sum(d[v][j] for j in by[x[5:7]]) / len(by[x[5:7]])
            if dry:
                d["precipitation_sum"][i], d["soil_moisture_0_to_7cm_mean"][i] = 0.0, .05
    return d


def forecast(arch, start, tmax=0.0, tmin=0.0, rh=0.0, run=16):
    """توقع 16 يوماً حول وسيط الشهر. الإزاحة تُطبَّق على أول run يوم."""
    med = {v: {} for v in ("temperature_2m_max", "temperature_2m_min", "relative_humidity_2m_min")}
    for v, out in med.items():
        by = {}
        for x, y in zip(arch["time"], arch[v]):
            by.setdefault(x[5:7], []).append(y)
        out.update({m: I.quantile(y, .5) for m, y in by.items()})
    t = days(start, start + timedelta(days=15))
    col = lambda v, off: [round(med[v][x[5:7]] + (off if i < run else 0), 1) for i, x in enumerate(t)]  # noqa: E731
    return {"time": t, "temperature_2m_max": col("temperature_2m_max", tmax), "temperature_2m_min": col("temperature_2m_min", tmin),
            "relative_humidity_2m_min": col("relative_humidity_2m_min", rh), "precipitation_sum": [0.0] * 16}


def river(today, seed, flood=False):
    rng, t = random.Random(seed), days(date(1997, 1, 1), today + timedelta(days=30))
    peak = {}
    q = [500 + 300 * (1 + math.sin(2 * math.pi * (date.fromisoformat(x).timetuple().tm_yday - 20) / 365)) * peak.setdefault(x[:4], rng.lognormvariate(0, .35)) for x in t]
    calm = (today - timedelta(days=150)).isoformat()
    mean = {}
    for x, v in zip(t, q):
        mean.setdefault(x[5:], []).append(v)
    q = [sum(mean[x[5:]]) / len(mean[x[5:]]) if x >= calm else v for x, v in zip(t, q)]
    return {"time": t, "river_discharge": [round(max(v, 4 * max(q) / 2), 1) if flood and x >= today.isoformat() else round(v, 1) for x, v in zip(t, q)]}


def dust_history(today, seed):
    rng, t = random.Random(seed), days(date(2022, 8, 4), today - timedelta(days=2))
    return {"time": t, "dust": [round(rng.lognormvariate(4, .7), 1) for _ in t]}


def dust_forecast(hist, today, q=.5, factor=1.0):
    top = I.quantile(hist["dust"], q) * factor
    t = [f"{d}T{h:02d}:00" for d in days(today, today + timedelta(days=3)) for h in range(24)]
    return {"time": t, "dust": [round(top * (.6 + .4 * math.sin(math.pi * (i % 24) / 24)), 1) for i in range(len(t))]}


def seasonal(today, ratio):
    t = [(today.replace(day=1) + timedelta(days=31 * k)).replace(day=1).isoformat() for k in range(1, 6)]
    return {"time": t, "precipitation_mean": [30 * ratio] * 5, "precipitation_anomaly": [30 * ratio - 30] * 5}


def write_fires(scene, today):
    """كشوف FIRMS اصطناعية: في الصيف حريق حقول في صلاح الدين، وشعلة غاز دائمة في البصرة يستبعدها القناع."""
    crop = json.loads((ROOT / "config/asis_cropland_points.json").read_text("utf-8"))["governorates"]
    (fx, fy), (gx, gy) = crop["salahaddin"]["points"][0], crop["basra"]["points"][0]
    rows = []
    recent = {(today - timedelta(days=i)).isoformat(): [] for i in range(FI.RECENT_WINDOW)}
    if scene == "summer":
        day = today.isoformat()
        need = FI.climatology()["salahaddin"][str(today.month)]           # بين عتبتي الإنذار والتنبيه
        n = round((need[1] + need[2]) / 2)
        rows += [{"latitude": f"{fy + (i % 12) * 0.001:.4f}", "longitude": f"{fx:.4f}", "confidence": "h", "acq_date": day, "acq_time": "1030",
                  "satellite": "N", "frp": "8.0"} for i in range(n)]
    rows += [{"latitude": f"{gy:.4f}", "longitude": f"{gx:.4f}", "confidence": "n", "acq_date": (today - timedelta(days=k % 4)).isoformat(), "acq_time": "0130",
              "satellite": "N", "frp": "40.0"} for k in range(12)]
    FI.save_static([FI._cell(gx, gy)], SRC, cache=S.CACHE)
    (S.CACHE / "firms_nrt.json").write_text(json.dumps({"fetched_at": f"{today.isoformat()}T05:00", "recent": recent, "rows": rows}), "utf-8")


def write_inputs(scene, today):
    """يكتب ملفات المصادر بدالة الحفظ الحقيقية، فتمر بفحص الصلاحية نفسه. يعيد أرشيف ASIS الاصطناعي."""
    vhi, asi = {}, {}
    for n, gid in enumerate(GOVS):
        if scene == "winter" and gid == "baghdad":
            continue
        dry = {("winter", "ninawa"): 5, ("winter", "kirkuk"): 1}.get((scene, gid), 0)
        a = archive(today, n, dry)
        put = lambda kind, obj, g=gid: S._save(f"{kind}_{g}", obj)  # noqa: E731
        put("archive_era5land", a)
        shift = {("winter", "duhok"): {"tmin": -15, "run": 3}, ("summer", "basra"): {"tmax": 9, "rh": -12, "run": 5},
                 ("summer", "ninawa"): {"tmax": 2.95, "rh": -12, "run": 6}, ("summer", "babil"): {"rh": 45, "run": 4}}.get((scene, gid), {})
        put("fc16", forecast(a, today - timedelta(days=25 if (scene, gid) == ("winter", "anbar") else 0), **shift))
        h = dust_history(today, n)
        put("dust_hist", h)
        put("dust", dust_forecast(h, today, **{("winter", "wasit"): {"q": .98, "factor": 1.35}, ("summer", "muthanna"): {"q": .995, "factor": 1.4}}.get((scene, gid), {})))
        put("seas", seasonal(today, .6 if (scene, gid) == ("winter", "sulaymaniyah") else 1.0))
        if GOVS[gid].get("river_point"):
            put("river", river(today, n, flood=(scene, gid) == ("winter", "maysan")))
        months = sorted({x[:7] for x in a["time"]})[:-1]
        bad = set(months[-4:]) if (scene, gid) == ("winter", "ninawa") else set()
        vhi[gid] = {m: .22 if m in bad else .55 for m in months}
        asi[gid] = {m: 45.0 if m in bad else 4.0 for m in months}
    write_fires(scene, today)
    return {"vhi": vhi, "asi": asi, "method": "cropland_mask_adm1",
            "vhi_stress": {g: {m: 85.0 if v < .35 else 8.0 for m, v in d.items()} for g, d in vhi.items()},
            "vhi_n": {g: dict.fromkeys(d, 200) for g, d in vhi.items()}}


def reports_csv(path, today):
    rows = ["date,governorate_id,indicator,value,source,reporter,note,report_status,subject,district,area_ha,approved_by"]
    rows += [f"{today - timedelta(days=n)},{g},{i},{v},{SRC},SIM-ENTER,,{st},{subj},{dist},,SIM-APPROVE" for n, g, i, v, st, subj, dist in REPORTS]
    path.write_text("\n".join(rows) + "\n", "utf-8")


def run(scene, when, asis, reports, state, out, status=()):
    today = when.date()
    man, issues, _ = manual.load(reports, set(GOVS), set(CFG["indicators"]), CFG["manual_validity_days"], today=today,
                                 reporters=PEOPLE | manual.load_reporters(ROOT / "inputs/reporters.csv", today))
    res = [pipeline.run_governorate(g, CFG, man, offline=True, today=today, asis_series=asis) for g in GOVS.values()]
    data = {"generated": when.isoformat(timespec="minutes"), "today": today.isoformat(), "results": res, "quality_issues": issues,
            "demo": False, "sandbox": scene, "connectors": [], "national_catalog": {}, "performance": None,
            "source_registry": json.loads((ROOT / "config/data_sources.json").read_text("utf-8")), "agri_sources": load_agri_sources(ROOT)}
    report.build(data, CFG, GCFG, out, status_paths=status, store_dir=state, approvers={"SIM-COMMITTEE"})
    return data


def check_levels(scene, data):
    """[(نجح، وصف)]: كل حالة مقصودة، ثم ألا يظهر أي إنذار غير مقصود."""
    want = {(g, h): (lvl, why) for g, h, lvl, why in CASES[scene]}
    out, extra = [], []
    for r in data["results"]:
        for h, z in r["hazards"].items():
            got = CONTEXT if z.get("context_only") else NONE if z.get("level") is None else z["level"]
            if (r["id"], h) in want:
                lvl, why = want[r["id"], h]
                out.append((got == lvl, f"{r['name']} – {CFG['hazards'][h]['name']}: {why}" + ("" if got == lvl else f" [المتوقع {lvl}، والناتج {got}]")))
            elif got not in (0, NONE) + ((CONTEXT,) if h == "flood" else ()) or (got == NONE and CFG["hazards"][h]["type"] != "manual"):
                extra.append(f"{r['name']}/{h}={got}")
    out.append((not extra, "لا إنذار ولا نقص غير مقصود في بقية المخاطر" + (f": {extra}" if extra else "")))
    out.append((all(a["confidence"] != "عالية" for a in data["alerts"]), "لا ثقة \"عالية\" قبل اعتماد العتبات"))
    out.append((not data["cap_files"] and not [t for t in data["action_tasks"] if t["kind"] == "action" and t["level"] >= 2],
                "لا ملف CAP ولا إجراء \"إنذار\" قبل موافقة لجنة التفعيل"))
    return out


def check_lifecycle(asis, reports, first, when, state, out, tmp):
    """اليوم التالي: الجهة توافق على خطر واحد، وخطر آخر ينتهي."""
    tid = next(t["id"] for t in first["action_tasks"] if t["gov_id"] == "duhok" and t["kind"] == "confirm" and t["level"] == 3)
    status = tmp / "status.csv"
    status.write_text(f"task_id,status,date,reporter,note\n{tid},منفذ,{when + timedelta(hours=3)},SIM-COMMITTEE,\n", "utf-8")
    fc = C.CACHE / "dust_wasit.json"
    h = json.loads((C.CACHE / "dust_hist_wasit.json").read_text("utf-8"))
    S._save("dust_wasit", dust_forecast(h, when.date()))                       # الغبار انتهى
    d = run("winter", when + timedelta(days=1), asis, reports, state, out, [status])
    al = {(a["gov_id"], a["hazard_id"]): a for a in d["alerts"]}
    tasks = lambda g, hz: [t for t in d["action_tasks"] if t["gov_id"] == g and t["hazard_id"] == hz]  # noqa: E731
    assert fc.exists()
    return [("مؤكد" in al["duhok", "frost"]["review"], "تأكيد اللجنة يظهر في الإنذار"),
            (("wasit", "dust") not in al and all(t["closed"] for t in tasks("wasit", "dust")), "انتهاء الغبار يغلق إنذاره ومهامه"),
            (("maysan", "flood") not in al and not tasks("maysan", "flood"), "الفيضان سياق: لا إنذار ولا مهام"),
            (any(t["kind"] == "action" and t["level"] == 3 and t["closed"] is None for t in tasks("duhok", "frost"))
             and not [t for t in tasks("ninawa", "drought") if t["kind"] == "action" and t["level"] >= 2],
             "الموافقة تفتح إجراءات خطرها وحده"),
            (len(d["cap_files"]) == 1 and d["cap_files"][0].startswith("IQAG-duhok-frost-")
             and "<status>Test</status>" in (Path(out) / "cap" / d["cap_files"][0]).read_text("utf-8"), "CAP واحد بحالة Test للخطر الموافق عليه"),
            (al["ninawa", "drought"]["id"] == next(a["id"] for a in first["alerts"] if (a["gov_id"], a["hazard_id"]) == ("ninawa", "drought")),
             "معرّف الإنذار ثابت بين التشغيلات")]


def build(extra_reports=(), out=OUT, log=print):
    """يبني المشهدين ويعيد [(نجح، وصف)]. لا يلمس data/ ولا site/."""
    results = []
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for scene, today in SIM.items():
            base = t / scene
            base.mkdir()
            with mock.patch.object(S, "CACHE", base / "cache"), mock.patch.object(C, "CACHE", base / "cache"), \
                    mock.patch.object(FI, "CACHE", base / "cache"), contextlib.redirect_stdout(io.StringIO()):
                asis, when = write_inputs(scene, today), datetime(today.year, today.month, today.day, 6)
                rep = base / "reports.csv"
                if scene == "winter":
                    reports_csv(rep, today)
                paths = [rep] + (list(extra_reports) if scene == "winter" else [])
                data = run(scene, when, asis, paths, base / "state", Path(out) / scene)
                data["_out"] = str(Path(out) / scene)
                checks = check_levels(scene, data)
                if scene == "winter":
                    checks.append((any("ec_dsm = 3000" in i for i in data["quality_issues"]), "ملاحظة الجودة تذكر الوحدة الخاطئة"))
                    checks += check_lifecycle(asis, paths, data, when, base / "state", base / "next", base)
            results += [(scene, *c) for c in checks]
            log(f"\nمشهد {'الشتاء' if scene == 'winter' else 'الصيف'} ({today}):")
            for ok, text in checks:
                log(f"  {'✓' if ok else '✗'} {text}")
            for i in data["quality_issues"]:
                log(f"    ملاحظة جودة: {i}")
    return results


def main():
    ap = argparse.ArgumentParser(description="بيئة اختبار ببيانات اصطناعية")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=8020)
    ap.add_argument("--reports", nargs="+", type=Path, default=[], help="ملفات بلاغات إضافية لمشهد الشتاء")
    a = ap.parse_args()
    for p in a.reports:
        if not p.exists():
            sys.exit(f"الملف غير موجود: {p}")
    res = build(a.reports)
    bad = sum(not ok for _, ok, _ in res)
    print(f"\n{len(res) - bad} من {len(res)} فحصاً ناجح." + (" بلاغاتك قد تغيّر النتائج المتوقعة." if a.reports and bad else ""))
    print(f"مشهد الشتاء: {OUT / 'winter/index.html'}\nمشهد الصيف: {OUT / 'summer/index.html'}")
    if a.serve:
        import functools
        import http.server
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
        print(f"http://localhost:{a.port}/winter/  و  http://localhost:{a.port}/summer/  (Ctrl+C للإيقاف)")
        http.server.ThreadingHTTPServer(("127.0.0.1", a.port), h).serve_forever()
    sys.exit(1 if bad and not a.reports else 0)


if __name__ == "__main__":
    main()

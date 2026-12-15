#!/usr/bin/env python3
"""هل سبقت الإنذاراتُ فيضاناتِ سجلّ DFO المستقل؟ على غرار verify_emdat.py وبالقاعدة نفسها. قياس فقط.

  python3 verify_flood_dfo.py [مسار Global_Flood_Records.gpkg]   # يكتب config/flood_dfo_verification.json

المصدر: DFO – Flood Observatory, Global Flood Records 0.9.0 (1985–2023)، https://zenodo.org/records/19288171 (CC0).
الملف الخام يبقى في data/external/dfo/ (خارج المستودع)، ويُنشر الناتج المجمّع ومعرّفات DFO فقط.

التعريفات ثابتة قبل الحساب (2026-12-15):
- الحدث: كل سجل في DFO يذكر العراق في حقل البلد.
- المحافظة داخل الحدث: إذا وقع ربع مساحتها على الأقل (AREA_SHARE) داخل مضلع الحدث في DFO،
  بشبكة نقاط 0.05°. الحساسية: 0.10 و0.50، تُذكر ولا تُستعمل للحكم.
- النافذة: من 7 أيام قبل البداية حتى النهاية (LEAD كما في verify_emdat).
- ملتقط: المستوى اليومي في محاكاة التشغيل ≥ 2 في أي يوم من النافذة (القاعدة الأساسية). L1 وL3 للمقارنة فقط.
- الصدفة: النافذة نفسها في كل سنة أخرى فيها بيانات ولا حدث DFO للمحافظة (دالة score في verify_emdat).
- الفاصل: Wilson 95% لنسبة الالتقاط، واحتمال بلوغ العدد الملتقط بالصدفة (توزيع بواسون-ثنائي).
- التداخل مع EM-DAT: حدث DFO "موجود في EM-DAT" إذا تقاطعت فترته مع فيضان في inputs/impact_events.csv بهامش 7 أيام.
تشخيص أُضيف بعد الحساب الأول (لا يغيّر التعريف): التفصيل لكل حدث، والأحداث غير الموجودة في EM-DAT وحدها،
وحذف حدث واحد في كل مرة، لأن الالتقاط يتركّز في حدث واحد.
حدود: الأحداث المحافظاتية داخل الحدث الواحد غير مستقلة، وDFO يسجّل الفيضانات الكبيرة فقط.
"""
import contextlib
import csv
import io
import json
import math
import sqlite3
import struct
import sys
from datetime import date, timedelta
from pathlib import Path

import verify_emdat as VE
from agews import performance as PF

ROOT = Path(__file__).resolve().parent
GPKG = ROOT / "data" / "external" / "dfo" / "Global_Flood_Records.gpkg"
EMDAT = ROOT / "inputs" / "impact_events.csv"
OUT = ROOT / "config" / "flood_dfo_verification.json"
AREA_SHARE = 0.25
SENSITIVITY = (0.10, 0.50)
STEP = 0.05
LEVEL = 2
MATCH_DAYS = 7
SOURCE = "DFO – Flood Observatory, Global Flood Records 0.9.0 (1985–2023), doi:10.5281/zenodo.19288171, CC0"


# ---------- هندسة بلا مكتبات خارجية ----------
def _wkb_polys(b, o=0):
    """يقرأ WKB (Polygon/MultiPolygon) ويعيد [(الحلقات، الموضع التالي)]: قائمة مضلعات، كل مضلع قائمة حلقات."""
    e = "<" if b[o] == 1 else ">"
    t = struct.unpack_from(e + "I", b, o + 1)[0] % 1000
    o += 5
    if t == 3:
        n = struct.unpack_from(e + "I", b, o)[0]
        o += 4
        rings = []
        for _ in range(n):
            k = struct.unpack_from(e + "I", b, o)[0]
            o += 4
            pts = struct.unpack_from(e + f"{2 * k}d", b, o)
            o += 16 * k
            rings.append(list(zip(pts[0::2], pts[1::2])))
        return [rings], o
    if t == 6:
        n = struct.unpack_from(e + "I", b, o)[0]
        o += 4
        out = []
        for _ in range(n):
            p, o = _wkb_polys(b, o)
            out += p
        return out, o
    raise ValueError(f"نوع هندسة غير مدعوم {t}")


def gpkg_polys(blob):
    flags = blob[3]
    env = (flags >> 1) & 7
    size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]
    return _wkb_polys(blob, 8 + size)[0]


def _in_ring(x, y, ring):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def inside(x, y, polys):
    return any(_in_ring(x, y, p[0]) and not any(_in_ring(x, y, h) for h in p[1:]) for p in polys)


def grid(polys, step=STEP):
    xs = [x for p in polys for x, _ in p[0]]
    ys = [y for p in polys for _, y in p[0]]
    x0, y0 = math.floor(min(xs) / step) * step, math.floor(min(ys) / step) * step
    pts = []
    y = y0 + step / 2
    while y < max(ys):
        x = x0 + step / 2
        while x < max(xs):
            if inside(x, y, polys):
                pts.append((x, y))
            x += step
        y += step
    return pts


def geojson_polys(geom):
    c = geom["coordinates"]
    return [c] if geom["type"] == "Polygon" else c


def shares(gov_pts, polys):
    """{محافظة: نسبة نقاطها داخل مضلع الحدث}."""
    return {g: round(sum(inside(x, y, polys) for x, y in pts) / len(pts), 3) for g, pts in gov_pts.items() if pts}


# ---------- إحصاء ----------
def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 2), round(min(1.0, c + h), 2)]


def p_at_least(k, probs):
    """احتمال أن يبلغ عدد النجاحات k على الأقل، وكل محاولة باحتمالها (بواسون-ثنائي)."""
    dist = [1.0]
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for i, v in enumerate(dist):
            nxt[i] += v * (1 - p)
            nxt[i + 1] += v * p
        dist = nxt
    return round(sum(dist[k:]), 4)


# ---------- الأحداث ----------
def load_dfo(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    q = ("select ReportNumber, GlideNumber, Country, SubdivisionName, Area, BeginDate, EndDate, Severity, geom "
         "from combined_floods where Country like '%Iraq%' order by BeginDate")
    out = []
    for rid, glide, country, sub, area, a, b, sev, blob in con.execute(q):
        polys = gpkg_polys(blob)
        xs = [x for p in polys for x, _ in p[0]]
        ys = [y for p in polys for _, y in p[0]]
        out.append({"id": f"DFO {rid}", "glide": glide or None, "country": country, "regions": sub or None,
                    "start": a[:10], "end": b[:10], "area_km2": round(float(area)), "severity": sev,
                    "centroid": [round((min(xs) + max(xs)) / 2, 2), round((min(ys) + max(ys)) / 2, 2)], "polys": polys})
    return out


def emdat_floods(path):
    if not Path(path).exists():
        return []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return sorted({(r["start"], r["end"], r["source"]) for r in csv.DictReader(f) if r["hazard"] == "flood"})


def emdat_match(ev, floods, days=MATCH_DAYS):
    a, b = date.fromisoformat(ev["start"]), date.fromisoformat(ev["end"])
    for s, e, src in floods:
        if date.fromisoformat(s) <= b + timedelta(days=days) and date.fromisoformat(e) >= a - timedelta(days=days):
            return src.replace("EM-DAT ", "")
    return None


def gov_events(dfo, sh, share):
    return [{"start": e["start"], "end": e["end"], "governorate_id": g, "hazard": "flood", "source": e["id"]}
            for e in dfo for g, s in sh[e["id"]].items() if s >= share]


def summarize(rows, level=LEVEL):
    n = len([r for r in rows if r.get(f"chance_L{level}") is not None])
    k = sum(r["max_level"] >= level for r in rows if r.get(f"chance_L{level}") is not None)
    probs = [r[f"chance_L{level}"] for r in rows if r.get(f"chance_L{level}") is not None]
    exp = sum(probs)
    return {"level": level, "governorate_events": n, "caught": k, "share": round(k / n, 2) if n else None,
            "ci95": wilson(k, n), "chance_expected": round(exp, 1), "chance_share": round(exp / n, 2) if n else None,
            "p_chance_at_least": p_at_least(k, probs) if n else None,
            "events_with_any_catch": len({r["id"] for r in rows if r["max_level"] >= level}),
            "events_scored": len({r["id"] for r in rows})}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else GPKG
    if not path.exists():
        print("لا ملف", path, "— نزّل Global_Flood_Records.gpkg من doi:10.5281/zenodo.19288171")
        return 1
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    bnd = json.loads((ROOT / "config/boundaries/irq_adm1.geojson").read_text("utf-8"))
    gov_pts = {f["properties"]["gov_id"]: grid(geojson_polys(f["geometry"])) for f in bnd["features"]}
    dfo = load_dfo(path)
    sh = {e["id"]: shares(gov_pts, e["polys"]) for e in dfo}
    floods = emdat_floods(EMDAT)
    daily = {}
    with contextlib.redirect_stdout(io.StringIO()):
        PF.hazard_hindcasts(cfg, govs, levels=daily, only="flood")
    flood_govs = sorted(daily.get("flood", {}))
    runs = {}
    for share in (AREA_SHARE, *SENSITIVITY):
        ev = gov_events(dfo, sh, share)
        _, rows = VE.score(ev, daily)
        runs[str(share)] = {"governorate_events_defined": len(ev), "rows": rows,
                            **{f"L{L}": summarize(rows, L) for L in (1, 2, 3)}}
    main_run = runs[str(AREA_SHARE)]
    events = [{k: v for k, v in e.items() if k != "polys"} | {
        "governorates": {g: s for g, s in sorted(sh[e["id"]].items(), key=lambda t: -t[1]) if s >= SENSITIVITY[0]},
        "in_emdat": emdat_match(e, floods)} for e in dfo]
    not_in = [e["id"] for e in events if not e["in_emdat"]]
    rows = main_run["rows"]
    by_event = {}
    for i in sorted({r["id"] for r in rows}):
        rr = [r for r in rows if r["id"] == i]
        by_event[i] = {"governorate_events": len(rr), "caught": sum(r["max_level"] >= LEVEL for r in rr),
                       "chance_expected": round(sum(r[f"chance_L{LEVEL}"] for r in rr), 1)}
    independent = summarize([r for r in rows if r["id"] in not_in], LEVEL)
    leave_one_out = {i: summarize([r for r in rows if r["id"] != i], LEVEL) for i in by_event}
    out = {"_note": "فيضانات سجلّ DFO المستقل مقابل الإنذار في محاكاة التشغيل. قياس فقط، لا يغيّر عتبة. يولّده verify_flood_dfo.py.",
           "generated": date.today().isoformat(), "source": SOURCE,
           "definition": {"area_share": AREA_SHARE, "sensitivity": list(SENSITIVITY), "grid_deg": STEP, "lead_days": VE.LEAD,
                          "level": LEVEL, "emdat_match_days": MATCH_DAYS, "fixed_before_run": "2026-12-15"},
           "flood_series_governorates": flood_govs,
           "dfo_events": len(events), "dfo_events_not_in_emdat": not_in,
           "result": {k: v for k, v in main_run.items() if k != "rows"},
           "sensitivity": {s: {k: v for k, v in r.items() if k != "rows"} for s, r in runs.items() if s != str(AREA_SHARE)},
           "by_event": by_event, "not_in_emdat_only": independent,
           "leave_one_event_out": {i: {k: v[k] for k in ("caught", "governorate_events", "share", "ci95", "chance_share", "p_chance_at_least")}
                                   for i, v in leave_one_out.items()},
           "events": events, "governorate_rows": rows,
           "gfd": "TBD: جدول أحداث Global Flood Database (Tellman 2021) المتاح دون Earth Engine يذكر حدثين للعراق (DFO 2432 و2637) بمضلعات DFO نفسها، فهو ليس قائمة مستقلة؛ امتداد الغمر لكل محافظة يحتاج Earth Engine."}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    r = main_run[f"L{LEVEL}"]
    print(f"أحداث DFO في العراق: {len(events)}، ليست في قائمة EM-DAT: {len(not_in)} {not_in}")
    print(f"L{LEVEL}: ملتقط {r['caught']}/{r['governorate_events']} ({r['share']}, CI95 {r['ci95']}) مقابل صدفة {r['chance_share']}، p={r['p_chance_at_least']}")
    print(f"الأحداث غير الموجودة في EM-DAT فقط: {independent['caught']}/{independent['governorate_events']} مقابل صدفة {independent['chance_share']}، p={independent['p_chance_at_least']}")
    for i, v in leave_one_out.items():
        print(f"  دون {i}: {v['caught']}/{v['governorate_events']} مقابل صدفة {v['chance_share']}، p={v['p_chance_at_least']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

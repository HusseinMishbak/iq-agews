#!/usr/bin/env python3
"""يولّد docs/STATUS.md من الإعداد والبيانات المخزنة، فلا تُنسخ الأرقام يدوياً بين التقارير.

  python3 run.py --all --offline && python3 status_report.py
"""
import json
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
CAT = {"available_tested": "متاح ومختبر", "requires_auth": "يتطلب حساباً", "requires_agreement": "يتطلب اتفاقاً",
       "needs_verification": "يحتاج تحققاً", "unavailable": "غير متاح"}
AV = {"ok": "يعمل", "reachable": "يستجيب", "rate_limited": "حد طلبات مؤقت", "auth_required": "يطلب مصادقة", "forbidden": "مرفوض",
      "tls_error": "خلل TLS", "empty": "بلا بيانات", "not_tested": "لم يُختبر"}


def load(p):
    p = ROOT / p
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def span(name):
    d = load(f"data/cache/{name}.json")
    if not d:
        return "—"
    key = next(k for k in d if k != "time")
    key = "precipitation_sum" if "precipitation_sum" in d else "river_discharge" if "river_discharge" in d else key
    t = [x for x, v in zip(d["time"], d[key]) if v is not None and x <= date.today().isoformat()]
    return f"{t[0][:7]} – {t[-1]}" if t else "بلا قيم"


def pct(v):
    return "—" if v is None else f"{round(100 * v)}%"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]


def main():
    cfg, reg = load("config/hazards.json"), load("config/indicator_registry.json")["indicators"]
    govs, src = load("config/governorates.json")["governorates"], load("config/source_registry.json")["sources"]
    probe = {r["source_id"]: r for r in (load("data/source_probe.json") or {"results": []})["results"]}
    pts = load("config/asis_cropland_points.json")["governorates"]
    spatial = (load("config/spatial_assessment.json") or {}).get("governorates", {})
    site = load("site/data.json")
    res = {r["id"]: r for r in site["data"]["results"]} if site else {}
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sha = "—"
    o = ["# حالة المنظومة بالأرقام", "",
         f"ملف مولَّد بالأمر `python3 status_report.py` في {date.today()} على commit `{sha}`. لا يُعدَّل يدوياً.",
         "البيانات المخزنة (`data/cache/`) تختلف من جهاز إلى آخر؛ الجدول يصف الجهاز الذي وُلّد عليه.", ""]
    o += ["## 1. المحافظات ومصادر تغطيتها", ""]
    rows = []
    ch = load("data/cache/chirps3.json") or {}
    chirps_span = f"{min(ch)} – {max(ch)}" + (" (أولي)" if ch[max(ch)]["prelim"] else "") if ch else "—"
    for g in govs:
        r = res.get(g["id"], {})
        miss = [cfg["hazards"][k]["name"] for k in r.get("coverage", {}).get("missing", [])]
        s = spatial.get(g["id"], {})
        rows.append([g["name"], span(f"archive_era5land_{g['id']}"), span(f"river_{g['id']}") if g.get("river_point") else "بلا نقطة نهر",
                     f"{len(pts[g['id']]['points'])} ({pts[g['id']]['step']}°)", chirps_span,
                     s.get("spi3_r", "—"), "، ".join(miss) or ("لا شيء" if r else "—")])
    o += table(["المحافظة", "ERA5-Land", "GloFAS", "نقاط زراعية (خطوة)", "CHIRPS", "ارتباط SPI-3: المركز والأرض الزراعية", "مخاطر آلية بلا بيانات"], rows)
    o += ["## 2. المخاطر", "", "كل العتبات والبروتوكولات غير معتمدة رسمياً من أي جهة.", ""]
    rows = []
    for k, h in cfg["hazards"].items():
        conds = [c for b in h.get("levels", []) for c in b.get("any") or b.get("all") or []
                 if h.get("context_only") or c.get("validation") != "exploratory"]
        inds = list(dict.fromkeys(c["ind"] for c in conds))
        cal = h.get("calibration", {})
        rows.append([h["name"], "مؤرشف، خارج النطاق" if h.get("scope") == "out_of_scope_human_health" else "مبرمج ومعطّل" if h.get("operational") is False else "سياق فقط، لا يُصدر إنذاراً" if h.get("context_only") else {"observed": "رصد آلي", "manual": "بلاغات يدوية", "monthly": "شهري آلي", "forecast": "توقع آلي"}[h["type"]],
                     "، ".join(f"`{i}`" for i in inds) or "—", "، ".join(sorted({reg[i]["source"] for i in inds})) or "—",
                     f"{cal['date']} على تكرار التجاوز" if cal else "لم يُعاير", cal.get("inside_targets") or cal.get("reference_hits") or "—"])
    o += table(["الخطر", "النوع", "المؤشرات المؤثرة في المستوى", "المصادر", "المعايرة", "خلايا ضمن الأهداف أو مواسم ملتقطة عند المعايرة"], rows)
    vs = {}
    for e in reg.values():
        vs[e["validation_status"]] = vs.get(e["validation_status"], 0) + 1
    o += [f"المؤشرات المسجلة: {len(reg)}. حالات التحقق العلمي: " + "، ".join(f"`{k}` {v}" for k, v in sorted(vs.items(), key=lambda x: -x[1])) + ".", ""]
    o += ["## 3. الأداء", ""]
    pf = site["data"].get("performance", {}) if site else {}
    c = (pf.get("drought") or {}).get("contingency", {})
    if c:
        o += ["### كشف مواسم الجفاف المرجعية (داخل عينة المعايرة، ليس دقة تنبؤ)", ""]
        o += table(["الفترة", "إصابات", "فائتة", "غير مرجعية أُطلقت", "POD", "FAR (حد أعلى)", "CSI"],
                   [[n, c[k]["tp"], c[k]["fn"], c[k]["fp"], pct(c[k]["pod"]), pct(c[k]["far"]), c[k]["csi"]] for k, n in
                    (("all", "كل السجل"), ("to_2010", "حتى 2009-10"), ("from_2010", "من 2010-11"))])
    ic = pf.get("drought_independent")
    if ic:
        o += [f"### الجفاف مقابل دراسة محطات مستقلة ({ic['window'][0]}–{ic['window'][1]}، {ic['governorates_n']} محافظة)", "",
              f"المصدر: [{ic['citation']}]({ic['url']}). القائمة نفسها لم تُستخدم في المعايرة، لكن 4 من سنواتها السبع (2000 و2008 و2009 و2022) مشتركة مع مواسم المعايرة. من الثلاث الباقية التُقطت 2012 و2018 وفاتت 2010.", ""]
        o += table(["الوحدة", "إصابات", "فائتة", "كاذبة", "POD", "FAR", "CSI"],
                   [[n, m["tp"], m["fn"], m["fp"], pct(m["pod"]), pct(m["far"]), m["csi"]] for n, m in
                    (("محافظة × موسم", ic["by_gov"]), ("وطني: نصف المحافظات فأكثر", ic["national"]))])
    ex = [(r["name"], e) for r in (site["data"]["results"] if site else []) if (e := r.get("hazards", {}).get("drought", {}).get("exposure"))]
    if ex:
        o += ["### نسبة الأراضي الزراعية تحت إجهاد نباتي (سياق فقط)", "", "نسبة النقاط الزراعية التي يقل فيها VHI عن 0.35. ليست ضرراً ولا مساحة مزروعة.", ""]
        o += table(["المحافظة", "الشهر", "النسبة", "فاصل 95%", "المعتاد لهذا الشهر", "النقاط"],
                   [[n, e["month"], f"{e['pct']}%", f"{e['ci95'][0]}–{e['ci95'][1]}%", "—" if e["usual_pct"] is None else f"{e['usual_pct']}%", f"{e['points']}/{e['points_total']}"]
                    for n, e in sorted(ex, key=lambda t: -t[1]["pct"])])
    ch = [(r["name"], c["agreement"]) for r in (site["data"]["results"] if site else [])
          if (c := r.get("hazards", {}).get("drought", {}).get("chirps")) and c.get("agreement")]
    if ch:
        o += ["### اتفاق مصدري الهطول: ERA5-Land وCHIRPS (SPI-3)", "",
              "اتفاق الجفاف: نسبة الأشهر التي يتفق فيها المصدران على SPI-3 ≤ −1 من أشهر الجفاف في أيٍّ منهما. انخفاضه عدم يقين حقيقي في الهطول.", ""]
        o += table(["المحافظة", "أشهر المقارنة", "الارتباط", "اتفاق الجفاف"], [[n, a["n_months"], a["r"], pct(a["drought_agreement"])] for n, a in ch])
    dv = load("config/drought_validation.json")
    if dv:
        o += [f"### تحقق مستقل زمنياً للجفاف (اختيار حتى 2009-10، واختبار بعدها، {dv['governorates_n']} محافظة)", ""]
        rows = []
        for n, m in (("عتبات الفترة الأولى على فترة الاختيار", dv["selected_on_training"]["training"]), ("عتبات الفترة الأولى على الفترة المستقلة", dv["selected_on_training"]["independent_test"]),
                     ("العتبات الحالية حتى 2009-10", dv["current_configuration"]["to_split"]), ("العتبات الحالية من 2010-11", dv["current_configuration"]["from_split"])):
            rows.append([n, f"{m['tp']}/{m['tp'] + m['fn']}", pct(m["pod"]), pct(m["far"]), m["csi"], " / ".join(str(m["return_period"][k]) for k in "123")])
        o += table(["الحالة", "إصابات", "POD", "FAR", "CSI", "فترات العودة م/إ/ت"], rows)
    fs = load("config/forecast_verification.json")
    if fs:
        P = fs["pooled"]
        o += [f"### مهارة توقع الحرارة الفعلية ({fs['governorates_n']} محافظة، مقابل ERA5-Land)", ""]
        o += table(["الأفق (أيام)", "انحياز العظمى °م", "خطأ مطلق °م", "انحياز الصغرى °م", "خطأ مطلق °م"],
                   [[k, L["tmax"]["bias"], L["tmax"]["mae"], L["tmin"]["bias"], L["tmin"]["mae"]] for k, L in P["leads"].items()])
        o += table(["مستوى الحر (نافذة 7 أيام)", "إصابات", "فائتة", "كاذبة", "POD", "FAR", "CSI"],
                   [[cfg["levels"][k]["name"], m["hits"], m["misses"], m["false_alarms"], pct(m["pod"]), pct(m["far"]), m["csi"]] for k, m in P["heat_level"].items()])
        if P.get("heat_spatial"):
            o += table(["الإصابة المكانية للحر", "أيام إصدار", "محافظات متأثرة حددها التوقع", "تطابق الخريطة", "أيام فاتت كلياً"],
                       [[cfg["levels"][k]["name"], s["days"], pct(s["pod"]), pct(s["overlap"]), s["days_fully_missed"]] for k, s in P["heat_spatial"].items()])
            o += [f"أيام تأثرت فيها {P['heat_spatial']['1']['min_govs']} محافظات فأكثر. نوافذ الأيام المتتالية متداخلة، فهي ليست أحداثاً مستقلة. Brier وReliability لا تُحسبان: التوقع المستخدم حتمي بلا احتمالات.", ""]
        bt = fs.get("bias_trial")
        if bt:
            o += [f"#### تصحيح انحياز الحرارة: اختبار على ما بعد {bt['split']} فقط", "",
                  "التصحيح مُطبَّق على برد الشتاء وحده (`winter_cold_rp`)، وفي المحافظات التي تحسّن فيها الخطأ. لا يُطبَّق على الحر لأنه يخفض الكشف.", ""]
            o += table(["المؤشر", "المستوى فأعلى", "التوقع", "إصابات", "فائتة", "كاذبة", "POD", "FAR"],
                       [[n, cfg["levels"][k]["name"], lab, m["hits"], m["misses"], m["false_alarms"], pct(m["pod"]), pct(m["far"])]
                        for hz, n in (("heat", "الحر"), ("winter_cold", "برد الشتاء النادر")) for k in "12"
                        for r, lab in (("raw", "خام"), ("corrected", "مصحَّح في كل المحافظات"), ("operational", "كما يعمل فعلاً"))
                        if hz in bt[r] for m in [bt[r][hz][k]]])
    hv = load("config/horizon_verification.json")
    if hv:
        R, ci = hv["references"], lambda c, k: pct(c[k]) + (f" ({pct(c[k + '_ci'][0])}–{pct(c[k + '_ci'][1])})" if c[k + "_ci"] else "")
        names = {"gsod": "محطات يومية NOAA", "airports": "مطارات، قياس ساعي", "era5land": "ERA5-Land"}
        o += [f"### مهارة الحرارة حسب الأفق (توقعات ECMWF كما صدرت، {hv['issues']} إصداراً، {hv['first_issue']} إلى {hv['last_issue']})", "",
              "خطأ العظمى / خطأ من يتوقع متوسط الشهر دائماً (°م). ما دون الثاني فيه مهارة.", ""]
        o += table(["الأفق (أيام)"] + [f"{names[r]} ({R[r]['stations']})" for r in names],
                   [[k] + [f"{e['mae']} / {e['clim_mae']}" if (e := R[r]["leads"][k]["tmax"]) else "—" for r in names] for k in R["gsod"]["leads"]])
        o += table(["المرجع", "الأيام", "مستوى الحر فأعلى", "أحداث", "POD (95%)", "FAR (95%)"],
                   [[names[r], w, cfg["levels"][k]["name"], c["hits"] + c["misses"], ci(c, "pod"), ci(c, "far")]
                    for r in names for w in ("1-7", "8-14") for k in "12" for c in [R[r]["heat"][w][k]]])
        o += ["لا هدف أداء رسمياً بعد (`config/verification_protocol.json`). المحطات عامة لا من هيئة الأنواء، واليومان 15 و16 غير مقيسين.", ""]
    im = load("config/impact_verification.json")
    if im:
        o += ["### الجفاف وغلة القمح والشعير الوطنية (FAO)", "", "ارتباط رتب مع نسبة المحافظات التي بلغ موسمها \"إنذار\". مقارنة الإنتاج استكشافية، أُضيفت بعد رؤية نتيجة الغلة.", ""]
        o += table(["المحصول", "القياس", "سنوات", "الارتباط (95%)"],
                   [[n, m, x["n"], f"{x['rho']} ({x['ci'][0]} إلى {x['ci'][1]})"] for c, n in (("wheat", "القمح"), ("barley", "الشعير"))
                    for m, x in (("الغلة", im["national"][c]["all"]), ("الإنتاج", im["national"][c]["production_exploratory"]["all"]))])
    ce, reg = load("config/candidate_evaluation.json"), load("config/threshold_register.json")
    if ce:
        nm = {"current": "العاملة", "two_sources": "نوعان من الأدلة", "two_sources_irrigated": "نوعان ومسار الري",
              "current_soil_cropland": "العاملة برطوبة زراعية (5 نقاط)", "current_all_cropland_point": "العاملة بنقطة زراعية واحدة"}
        o += [f"### قواعد الجفاف المرشحة، اختبار منذ {ce['split']}", "", "**لم يُطبَّق منها شيء.** فرق CSI عن القاعدة العاملة بفاصل 95%، مقابل المواسم المرجعية ثم قائمة المحطات.", ""]
        df = lambda x: f"{x['diff']} ({x['ci'][0]} إلى {x['ci'][1]})" if x else "—"  # noqa: E731
        o += table(["القاعدة", "POD", "FAR", "فرق CSI (المرجعية)", "فرق CSI (المحطات)"],
                   [[nm[n], pct(r["from_split"]["pod"]), pct(r["from_split"]["far"]), df(r.get("vs_current_from_split")), df(r.get("vs_current_stations"))] for n, r in ce["drought"].items()])
    if reg:
        o += [f"سجل العتبات (`config/threshold_register.json`): {len(reg['entries'])} عتبة، المعتمد منها رسمياً {sum(bool(e['approval']) for e in reg['entries'])}.", ""]
    ra = load("config/river_assessment.json")
    if ra:
        o += ["### اتساق نقاط GloFAS على الأنهار", "", "النموذج مقابل نفسه، لا مقابل محطات. نسبة المتوسط: المصب ÷ المنبع. ثباتها على الفرات يعني أن النموذج لا يُظهر أثر السحب للري، فتصريفه ليس المياه المتاحة فعلاً. "
              "والنقاط المتجاورة شبه متطابقة، فليست أدلة مستقلة عن بعضها.", ""]
        nm = {g["id"]: g["name"] for g in govs}
        o += table(["النهر", "من", "إلى", "الارتباط", "التأخر (يوم)", "نسبة المتوسط"],
                   [[k["river"], nm[k["up"]], nm[k["down"]], k["r"], k["lag_days"], k["mean_ratio"]] for k in ra["links"]])
    h = pf.get("hindcast") or {}
    if h:
        o += ["### تكرار تجاوز العتبات على إعادة التحليل (لا يقيس مهارة التوقع)", ""]
        o += table(["الخطر", "محافظات", "متوسط فترة العودة م/إ/ت (سنة)", "مستوى لم يقع قط م/إ/ت"],
                   [[cfg["hazards"][k]["name"], len(v["rows"]), " / ".join(str(v["avg_return_period"][x]) for x in "123"), " / ".join(str(v["never"][x]) for x in "123")]
                    for k, v in h.items() if v["rows"]])
    o += ["## 4. مصادر البيانات", "", "\"الاتصال\" نتيجة آخر فحص آلي. وجود الموصل لا يعني استمرار التدفق.", ""]
    rows = []
    for s in src:
        p = probe.get(s["source_id"], {})
        rows.append([s["source_name"], CAT.get(s["catalog_status"], s["catalog_status"]), AV.get(p.get("availability"), p.get("availability") or "—"),
                     p.get("last_data_timestamp") or "—", s["expected_latency"], "نعم" if s.get("used_in_pipeline") else "لا",
                     "نعم، بعتبات مبدئية" if s["alert_eligible"] else "لا", s["license"]])
    o += table(["المصدر", "الحالة", "الاتصال", "آخر بيانات", "التأخر", "في المعالجة", "مؤهل للإنذار", "الترخيص"], rows)
    (ROOT / "docs/STATUS.md").write_text("\n".join(o).rstrip() + "\n", "utf-8")
    print("docs/STATUS.md")


if __name__ == "__main__":
    main()

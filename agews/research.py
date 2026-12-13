"""حزمة الباحثين: ملفات CSV وJSON تُكتب في site/research/ مع كل بناء، وبيان (manifest) تقرؤه صفحة research.html.

ما لا يُنشر (config/research.json):
- القيم الخام لمشتقات FAO (ترخيص إعادة النشر لم يُتحقق منه) ولبلاغات الجهات (ملك لها).
- مستويات المخاطر في withheld_levels. مستويا الجفاف والآفات يُنشران بقرار المالك، والقاموس يذكر ما يستندان إليه.
- أي بيانات اصطناعية (بيئة الاختبار والعرض التجريبي): لا تُكتب حزمة أصلاً.
القيم كما حسبها التشغيل نفسه، فلا حساب جديد هنا.
"""
import csv
import hashlib
import io
import json
import shutil
import zipfile
from pathlib import Path

from . import i18n
from . import csvsafe

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
ARCHIVE = "iq-agews-research.zip"
MONTHLY_COLS = ["p_mm", "wb_mm", "spi1", "spi3", "spi6", "spei3", "spei6", "sm_pct", "q30_pct", "p_chirps_mm", "spi3_chirps", "chirps_prelim",
                "drought_level", "drought_level_raw"]
DIC_COLS = ["name", "in_monthly", "in_downloads", "name_en", "name_ar", "unit", "data_nature", "source_ids", "licence", "spatial_resolution",
            "temporal_resolution", "latency", "limits_ar", "excluded_reason"]


def load_config(path=None):
    return json.loads(Path(path or CONFIG / "research.json").read_text("utf-8"))


def excluded(rc):
    return {i for g in rc["excluded_indicators"].values() for i in g["ids"]}


def _csv(recs, cols):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in recs:
        w.writerow(["" if r.get(c) is None else csvsafe.cell(r[c]) for c in cols])
    return "﻿" + buf.getvalue(), len(recs)


def _monthly(results):
    for r in results:
        s = r.get("monthly_series") or {}
        for m in s.get("complete", []):
            row = {c: (s.get(c) or {}).get(m) for c in MONTHLY_COLS}
            yield {"gov_id": r["id"], "month": m, **{c: round(v, 2) if isinstance(v, float) else v for c, v in row.items()}}


def dictionary(registry, sources, rc):
    lic = {s["source_id"]: s["license"] for s in sources["sources"]}
    why = {i: g for g in rc["excluded_indicators"].values() for i in g["ids"]}
    reg = registry.get("indicators", {})
    out = []
    for k in list(dict.fromkeys([*MONTHLY_COLS, *reg])):
        v, ids = reg.get(k) or rc["columns"][k], rc["sources"].get(k, [])
        out.append({"name": k, "in_monthly": "yes" if k in MONTHLY_COLS else "no", "in_downloads": "no" if k in why else "yes",
                    **{f: v.get(f) for f in ("name_en", "name_ar", "data_nature", "spatial_resolution", "temporal_resolution", "latency")},
                    "unit": i18n.tx(v.get("unit")), "unit_ar": v.get("unit"), "source_ids": " ".join(ids),
                    "licences": (ls := list(dict.fromkeys(lic[i] for i in ids))), "licence": " | ".join(map(i18n.tx, ls)),
                    "limits_ar": v.get("validity_limits_ar"), "excluded_reason": why[k]["reason_en"] if k in why else None})
    return out


def tables(data, registry, sources, cfg, rc):
    """{اسم الملف: (نص CSV، عدد الصفوف)} من نتائج التشغيل نفسها."""
    drop, hide, reg = excluded(rc), set(rc["withheld_levels"]), registry.get("indicators", {})
    ids = {h["name"]: k for k, h in cfg["hazards"].items()}            # سجلات قديمة بلا hazard_id
    res = [r for r in data.get("results", []) if not r.get("skipped")]
    cur = [{"gov_id": r["id"], "hazard": hz, "indicator": ind, "value": v,
            "data_month": z.get("data_month"), "stale": bool(z.get("stale_data"))}
           for r in res for hz, z in r["hazards"].items() for ind, v in (z.get("indicators") or {}).items() if ind in reg and ind not in drop]
    lev = [{"gov_id": r["id"], "hazard": hz, **{f: z.get(f) for f in ("level", "data_month")}, "stale": bool(z.get("stale_data")),
            "no_data": bool(z.get("no_data")), "context_only": bool(z.get("context_only"))}
           for r in res for hz, z in r["hazards"].items() if hz in cfg["hazards"] and hz not in hide]
    log = [{**e, "hazard_id": hz} for e in data.get("alerts_log") or [] if (hz := e.get("hazard_id") or ids.get(e.get("hazard"))) and hz not in hide]
    return {
        "monthly_indicators.csv": _csv(list(_monthly(res)), ["gov_id", "month", *MONTHLY_COLS]),
        "levels_current.csv": _csv(lev, ["gov_id", "hazard", "level", "data_month", "stale", "no_data", "context_only"]),
        "indicators_current.csv": _csv(cur, ["gov_id", "hazard", "indicator", "value", "data_month", "stale"]),
        "alerts_log.csv": _csv(log, ["time", "gov", "hazard_id", "from", "to"]),
        "governorates.csv": _csv([{**r, "gov_id": r["id"], "name_en": i18n.tx(r["name"])} for r in res],
                                 ["gov_id", "name", "name_en", "zone", "lat", "lon", "archive_source", "soil_moisture_source"]),
        "data_dictionary.csv": _csv(dictionary(registry, sources, rc), DIC_COLS),
    }


def _entry(path, kind, rows=None):
    b = path.read_bytes()
    return {"file": f"research/{path.name}", "kind": kind, "rows": rows, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def build(out, data, registry, sources, cfg, rc=None):
    """يكتب الحزمة في out/research ويعيد البيان."""
    rc = rc or load_config()
    d, files, archive = Path(out) / "research", [], None
    shutil.rmtree(d, ignore_errors=True)
    synthetic = bool(data.get("sandbox") or data.get("demo"))
    if not synthetic:
        d.mkdir(parents=True)
        for name, (text, n) in tables(data, registry, sources, cfg, rc).items():
            (d / name).write_text(text, "utf-8")
            files.append(_entry(d / name, "csv", n))
        for src, kind in [(ROOT / p, "doc") for p in rc["documents"]] + [(CONFIG / n, "json") for n in rc["config_files"]]:
            files.append(_entry(Path(shutil.copy(src, d / src.name)), kind))
        with zipfile.ZipFile(d / ARCHIVE, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(Path(out) / f["file"], Path(f["file"]).name)
        archive = _entry(d / ARCHIVE, "zip")
    return {**{k: rc[k] for k in ("status", "data_licence", "data_licence_proposed", "code_licence", "repository", "citation")},
            "generated": data.get("generated"), "synthetic": synthetic, "excluded": list(rc["excluded_indicators"].values()),
            "withheld": rc["withheld_levels"], "dictionary": dictionary(registry, sources, rc), "files": files, "archive": archive}

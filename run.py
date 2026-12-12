#!/usr/bin/env python3
"""IQ-AgEWS – المنظومة العراقية للإنذار المبكر بالمخاطر الزراعية (نموذج أولي).

الاستخدام:
  python3 run.py                 # سحب البيانات وتحديث المحافظات التجريبية وبناء اللوحة
  python3 run.py --all           # كل المحافظات (أبطأ في أول تشغيل)
  python3 run.py --only ninawa   # محافظة واحدة
  python3 run.py --offline       # بلا إنترنت: من البيانات المخزنة فقط
  python3 run.py --demo          # إضافة إدخالات يدوية تجريبية (موسومة "تجريبي")
  python3 run.py --serve         # بعد البناء: تشغيل اللوحة على http://localhost:8000
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agews import connectors, firms, health, manual, nogp, performance, pilot, pipeline, protocols, report  # noqa: E402
from agews.source_probe import load_agri_sources  # noqa: E402


def range_handler():
    """خادم الملفات المحلي مع طلبات Range: متصفح Safari لا يشغّل الفيديو دونها، والتقديم والتأخير يحتاجانها."""
    import http.server
    import io
    import re

    class Handler(http.server.SimpleHTTPRequestHandler):
        def send_head(self):
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            path = Path(self.translate_path(self.path))
            if not m or not path.is_file():
                return super().send_head()
            size = path.stat().st_size
            start, end = int(m[1]), min(int(m[2] or size - 1), size - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            with path.open("rb") as f:
                f.seek(start)
                body = f.read(end - start + 1)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(str(path)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return io.BytesIO(body)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="IQ-AgEWS prototype")
    ap.add_argument("--all", action="store_true", help="كل المحافظات")
    ap.add_argument("--only", help="معرّف محافظة واحدة")
    ap.add_argument("--offline", action="store_true", help="من البيانات المخزنة فقط")
    ap.add_argument("--demo", action="store_true", help="إضافة إدخالات يدوية تجريبية")
    ap.add_argument("--serve", action="store_true", help="تشغيل اللوحة محلياً")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-connectors", action="store_true", help="عدم تشغيل موصلات وزارة البيئة والمصادر الخارجية")
    a = ap.parse_args()

    cfg = protocols.attach(json.loads((ROOT / "config" / "hazards.json").read_text("utf-8")))
    gcfg = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))
    source_registry = json.loads((ROOT / "config" / "data_sources.json").read_text("utf-8"))
    agri_sources = load_agri_sources(ROOT)
    govs = gcfg["governorates"]
    if a.only:
        govs = [g for g in govs if g["id"] == a.only]
        if not govs:
            sys.exit(f"محافظة غير معروفة: {a.only}")
        govs[0] = {**govs[0], "pilot": True}

    # موصلات المصادر الخارجية (وزارة البيئة...) تكتب ملفات بصيغة الإدخال اليدوي نفسها
    cstatus = []
    national_catalog = {}
    if not (a.offline or a.no_connectors):
        cstatus = connectors.run_all(govs=gcfg["governorates"])
        national_catalog, nogp_status = nogp.sync()
        cstatus.append(nogp_status)
        for s in cstatus:
            if s.get("enabled"):
                print(f"موصل {s['id']}: {s['state']} {s.get('written', '')} {s.get('error', '')}".rstrip())
    # كشوف الحرائق من FIRMS: فقط إن كان الخطر مفعّلاً والمفتاح محفوظاً. فشلها لا يوقف التشغيل
    if not a.offline and cfg["hazards"].get("fire", {}).get("operational"):
        try:
            if firms.map_key():
                print(f"FIRMS: {firms.update_cache()} كشفاً")
            else:
                print("FIRMS: لا مفتاح محفوظ (~/.firms_map_key)")
        except firms.FirmsError as e:
            print(f"FIRMS: {e}")
    if a.offline or a.no_connectors:
        sp = ROOT / "data" / "connectors_status.json"
        cstatus = json.loads(sp.read_text("utf-8")) if sp.exists() else []
        national_catalog, nogp_status = nogp.load_cached()
        if not any(x.get("id") == "nogp_open_data_catalog" for x in cstatus):
            cstatus.append(nogp_status)

    paths = [ROOT / "inputs" / "observations.csv"] + sorted((ROOT / "inputs" / "connectors").glob("*.csv"))
    if a.demo:
        paths.append(ROOT / "inputs" / "examples" / "observations_demo.csv")
    people = manual.load_reporters(ROOT / "inputs" / "reporters.csv")
    if a.demo:
        people |= manual.load_reporters(ROOT / "inputs" / "examples" / "reporters_demo.csv")
    man, issues, nrows = manual.load(paths, {g["id"] for g in gcfg["governorates"]},
                                     set(cfg["indicators"]), cfg["manual_validity_days"],
                                     reporters=people)
    print(f"الإدخالات اليدوية: {nrows} سطر، {len(man)} قياس صالح، {len(issues)} ملاحظة جودة")
    for i in issues:
        print("  ! " + i)

    hpaths = [ROOT / "inputs" / "health_weekly.csv"] + ([ROOT / "inputs" / "examples" / "health_weekly_demo.csv"] if a.demo else [])
    hrows, hissues = health.load(hpaths, {g["id"] for g in gcfg["governorates"]}, set(cfg["hazards"]["health"]["diseases"]))
    issues += hissues
    print(f"الرصد الصحي: {sum(len(v) for v in hrows.values())} أسبوع-مرض، {len(hissues)} ملاحظة جودة")

    data = pipeline.run(cfg, govs, man, offline=a.offline, only_pilots=not (a.all or a.only), health_rows=hrows)
    data["quality_issues"] = issues
    data["connectors"] = cstatus
    data["national_catalog"] = national_catalog
    data["source_registry"] = source_registry
    data["agri_sources"] = agri_sources
    data["demo"] = a.demo
    data["today"] = date.today().isoformat()
    data["performance"] = performance.build(data, cfg, gcfg["governorates"])
    spaths = [ROOT / "inputs" / "action_status.csv"]
    report.build(data, cfg, gcfg, ROOT / "site", status_paths=spaths, approvers={who for who, role in people if role == "activate"})
    if data.get("action_issues"):
        for i in data["action_issues"]:
            print("  ! " + i)
    k = data.get("action_kpis") or {}
    if k.get("total"):
        print(f"متابعة الإجراءات: {k['open']} مفتوحة، {k['overdue']} متأخرة، {k['done']} منفذة")
    print(f"تم البناء: {ROOT / 'site' / 'index.html'}")
    try:                                   # تجربة الظل (المرحلة E): تسجيل فقط، لا إرسال
        trial = pilot.load()
        n = pilot.record(data, trial)
        print(f"تجربة الظل {trial['id']}: {n} سجل جديد في {pilot.log_path(trial).relative_to(ROOT)}")
    except (ValueError, OSError) as e:
        print(f"  ! تجربة الظل: {e}")

    errs = [e for r in data["results"] for e in r.get("errors", [])]
    if errs:
        print("تحذيرات المصادر (استُخدمت آخر نسخة مخزنة):")
        for e in errs:
            print("  ! " + e)

    if a.serve:
        import functools
        import http.server
        h = functools.partial(range_handler(), directory=str(ROOT / "site"))
        print(f"اللوحة على http://localhost:{a.port}  (Ctrl+C للإيقاف)")
        http.server.ThreadingHTTPServer(("127.0.0.1", a.port), h).serve_forever()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""أداة موصلات البيانات الخارجية (وزارة البيئة وغيرها).

  python3 connectors.py list                       # عرض الموصلات وحالتها
  python3 connectors.py probe https://eis-iraq.gov.iq   # اكتشاف الخدمات التي ينشرها موقع (OGC/ArcGIS/GeoNode/CKAN)
  python3 connectors.py fetch                      # تشغيل الموصلات المفعّلة
  python3 connectors.py fetch --id eis_iraq_wfs    # تجربة موصل واحد حتى لو كان معطّلاً
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agews import connectors as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("probe")
    p.add_argument("url")
    p.add_argument("--ca-bundle", help="ملف شهادة جذرية رسمية (اختياري)")
    f = sub.add_parser("fetch")
    f.add_argument("--id")
    a = ap.parse_args()

    cfg = json.loads((ROOT / "config" / "connectors.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]

    if a.cmd == "list":
        for c in cfg["connectors"]:
            print(f"[{'مفعّل' if c.get('enabled') else 'معطّل'}] {c['id']} – {c['provider']} ({c['type']}، {c['purpose']})")
            if c.get("_status"):
                print(f"    {c['_status']}")
    elif a.cmd == "probe":
        print(f"استكشاف {a.url} ...")
        for r in C.probe(a.url, a.ca_bundle):
            mark = "✓" if r["ok"] else "✗"
            print(f" {mark} {r['probe']}: {r['detail']}")
            for layer in r.get("layers", [])[:40]:
                print(f"     - {layer}")
    elif a.cmd == "fetch":
        for s in C.run_all(govs=govs, only=a.id):
            line = f"{s['id']}: {s['state']}"
            if s.get("records") is not None:
                line += f" – {s['records']} سجل، كُتب {s.get('written', 0)}"
            if s.get("rejected_count"):
                line += f"، رُفض {s['rejected_count']}"
            if s.get("error"):
                line += f" – {s['error']}"
            print(line)
            for r in s.get("rejected", [])[:5]:
                print(f"    ! {r}")


if __name__ == "__main__":
    main()

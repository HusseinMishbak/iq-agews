#!/usr/bin/env python3
"""اختبار اتصال مصادر البيانات وجودتها، وكتابة النتيجة إلى data/source_probe.json.

    python3 probe_sources.py                 # كل المصادر
    python3 probe_sources.py --only nasa_power fao_wapor_v3
    python3 probe_sources.py --summary       # عرض آخر نتيجة محفوظة دون اتصال

لا مصادقة ولا أسرار: المصدر الذي يطلب حساباً يُسجَّل auth_required.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agews import source_probe as SP  # noqa: E402

REGISTRY = ROOT / "config" / "source_registry.json"
OUT = ROOT / "data" / "source_probe.json"


def summarize(report, registry):
    names = {s["source_id"]: s["source_name"] for s in registry["sources"]}
    rows = []
    for r in report["results"]:
        last = r.get("last_data_timestamp") or "—"
        note = "؛ ".join(r.get("findings", [])[:2])
        rows.append(f"{r['source_id']:<22} {r.get('http_status') or '—':<5} {r['availability']:<17} "
                    f"{r['quality']:<13} {str(last)[:19]:<19} {names.get(r['source_id'], '')[:40]}"
                    + (f"\n{'':<22} ↳ {note[:160]}" if note else ""))
    return "\n".join(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", help="معرّفات مصادر محددة")
    ap.add_argument("--summary", action="store_true", help="عرض آخر نتيجة دون اتصال")
    args = ap.parse_args()
    registry = json.loads(REGISTRY.read_text("utf-8"))
    if args.summary:
        print(summarize(json.loads(OUT.read_text("utf-8")), registry))
        return
    report = SP.probe_all(registry, only=set(args.only) if args.only else None)
    prev = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"results": []}
    old = {r["source_id"]: r for r in prev.get("results", [])}
    for r in report["results"]:  # آخر نجاح يبقى محفوظاً إن فشل الفحص الحالي
        if not r.get("last_successful_fetch") and old.get(r["source_id"], {}).get("last_successful_fetch"):
            r["last_successful_fetch"] = old[r["source_id"]]["last_successful_fetch"]
    if args.only:  # دمج مع النتيجة السابقة
        keep = [r for r in prev.get("results", []) if r["source_id"] not in set(args.only)]
        report["results"] = keep + report["results"]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(summarize(report, registry))
    print(f"\n→ {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

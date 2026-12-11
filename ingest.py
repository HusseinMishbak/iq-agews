#!/usr/bin/env python3
"""Command-line entry point for the national station-data intake validator."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agews.ingest import (  # noqa: E402
    IngestError, stage_result, validate_file,
    stage_station_registry_result, validate_station_registry_file,
)


def main():
    parser = argparse.ArgumentParser(description="التحقق من بيانات محطات المؤسسات العراقية وتجهيزها دون تغذية الإنذار تلقائياً.")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="فحص ملف CSV وفق عقد البيانات الوطني")
    validate.add_argument("input", type=Path, help="ملف CSV المراد فحصه")
    validate.add_argument("--stations", type=Path, help="سجل المحطات الذي يجب أن يطابقه كل قياس")
    validate.add_argument("--stage", action="store_true", help="حفظ المقبول والمرفوض في data/staging")
    validate.add_argument("--out-dir", type=Path, default=ROOT / "data" / "staging")
    stations = sub.add_parser("stations", help="فحص سجل تعريف المحطات ومواقعها ومتغيراتها")
    stations.add_argument("input", type=Path, help="ملف سجل المحطات CSV")
    stations.add_argument("--stage", action="store_true", help="حفظ السجل المقبول والمرفوض في data/staging")
    stations.add_argument("--out-dir", type=Path, default=ROOT / "data" / "staging")
    args = parser.parse_args()

    try:
        if args.command == "validate":
            if args.stage and not args.stations:
                raise IngestError("قبل تجهيز القياسات يجب توفير سجل المحطات المعتمد عبر --stations")
            accepted, rejected = validate_file(args.input, station_registry_path=args.stations)
            summary = {
                "accepted": len(accepted),
                "rejected": len(rejected),
                "eligible_for_indicator_review": sum(x["eligible_for_indicator_review"] for x in accepted),
                "alert_engine_updated": False,
            }
            stage = stage_result
        else:
            accepted, rejected = validate_station_registry_file(args.input)
            summary = {
                "stations_accepted": len(accepted),
                "stations_rejected": len(rejected),
                "alert_engine_updated": False,
                "observations_created": False,
            }
            stage = stage_station_registry_result
        if args.stage:
            summary.update(stage(args.input, accepted, rejected, args.out_dir))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        for item in rejected[:10]:
            print("رفض السطر", item["line"], ":", "؛ ".join(item["reasons"]))
        print("تنبيه: البيانات محفوظة/مفحوصة فقط؛ لم تدخل محرك الإنذار.", file=sys.stderr)
        return 1 if rejected else 0
    except (IngestError, OSError, ValueError, json.JSONDecodeError) as exc:
        print("فشل التحقق:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

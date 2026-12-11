#!/usr/bin/env python3
"""Command-line entry point for the national station-data intake validator."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agews.ingest import IngestError, stage_result, validate_file  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="التحقق من بيانات محطات المؤسسات العراقية وتجهيزها دون تغذية الإنذار تلقائياً.")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="فحص ملف CSV وفق عقد البيانات الوطني")
    validate.add_argument("input", type=Path, help="ملف CSV المراد فحصه")
    validate.add_argument("--stage", action="store_true", help="حفظ المقبول والمرفوض في data/staging")
    validate.add_argument("--out-dir", type=Path, default=ROOT / "data" / "staging")
    args = parser.parse_args()

    try:
        accepted, rejected = validate_file(args.input)
        summary = {
            "accepted": len(accepted),
            "rejected": len(rejected),
            "eligible_for_indicator_review": sum(x["eligible_for_indicator_review"] for x in accepted),
            "alert_engine_updated": False,
        }
        if args.stage:
            summary.update(stage_result(args.input, accepted, rejected, args.out_dir))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        for item in rejected[:10]:
            print("رفض السطر", item["line"], ":", "؛ ".join(item["reasons"]))
        print("تنبيه: البيانات محفوظة/مفحوصة فقط؛ لم تدخل محرك الإنذار.")
        return 1 if rejected and not accepted else 0
    except (IngestError, OSError, ValueError, json.JSONDecodeError) as exc:
        print("فشل التحقق:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

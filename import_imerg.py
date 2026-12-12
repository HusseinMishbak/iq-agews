#!/usr/bin/env python3
"""استيراد هطول GPM IMERG على الأراضي الزراعية: الشهري النهائي منذ 2001، واليومي Late للأشهر الحديثة. يُستأنف.

  python3 import_imerg.py --probe   # قراءة شهر واحد للتحقق من الرمز والقيم، بلا حفظ
  python3 import_imerg.py           # الاستيراد الكامل (نحو 750 طلباً في أول مرة)

يحتاج رمز Earthdata يحفظه صاحب المشروع في ~/.earthdata_token (صلاحية 600). لا يُطبع الرمز.
"""
import argparse
import sys
from datetime import date

from agews import cropmask, imerg


def main():
    ap = argparse.ArgumentParser(description="هطول GPM IMERG للعراق")
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    try:
        if not imerg.token():
            raise imerg.ImergError("لا رمز Earthdata. يحفظه صاحب المشروع في ~/.earthdata_token (انظر docs/HANDOFF.md).")
        points = cropmask.load()
        if a.probe:
            name = imerg.catalog(imerg.MONTHLY, 2020)["2020-01"]
            grid = imerg.fetch(imerg.data_url(imerg.MONTHLY, 2020, name))
            for g, pts in points.items():
                print(f"  {g}: {imerg.monthly_total_mm(imerg.cropland_mean(grid, pts), date(2020, 1, 1))} ملم في 2020-01")
            return
        print(imerg.import_all(date.today(), points))
    except imerg.ImergError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""استيراد أرشيف حرائق VIIRS (NASA FIRMS، Standard Processing) للعراق، ثم بناء قناع المصادر الثابتة.

  python3 import_firms.py                 # آخر 13 شهراً، ثم القناع
  python3 import_firms.py --from 2012-01  # الأرشيف كله منذ 2012 (للمناخ المرجعي)، يُستأنف

يحتاج مفتاحاً يحفظه صاحب المشروع في ~/.firms_map_key (صلاحية 600). لا يُطبع المفتاح.
"""
import argparse
import sys
from datetime import date

from agews import firms


def main():
    ap = argparse.ArgumentParser(description="أرشيف FIRMS VIIRS للعراق")
    ap.add_argument("--from", dest="start", help="YYYY-MM")
    a = ap.parse_args()
    today = date.today()
    start = date(*map(int, a.start.split("-")), 1) if a.start else date(today.year - 1, today.month, 1)
    try:
        n = firms.import_archive(start, today)
        cells = firms.build_static_from_archive(today)
    except firms.FirmsError as e:
        sys.exit(str(e))
    print(f"استُورد {n} شهراً. خلايا المصادر الثابتة (شعلات، مصانع): {cells}.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""استيراد WaPOR v3 (AETI وNPP وRSM) على الأراضي الزراعية منذ 2018. يُستأنف تلقائياً.

  python3 import_wapor.py
  python3 import_wapor.py --only aeti npp
"""
import argparse

from agews import wapor


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", choices=list(wapor.PRODUCTS))
    a = ap.parse_args()
    print(wapor.import_archive({k: v for k, v in wapor.PRODUCTS.items() if not a.only or k in a.only}))

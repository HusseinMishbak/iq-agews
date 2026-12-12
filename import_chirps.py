#!/usr/bin/env python3
"""استيراد CHIRPS v3 الشهري على الأراضي الزراعية منذ 1991. يُستأنف تلقائياً.

  python3 import_chirps.py
"""
import sys

from agews import chirps

if __name__ == "__main__":
    r = chirps.import_archive()
    print(r)
    sys.exit(bool(r["failed"]))

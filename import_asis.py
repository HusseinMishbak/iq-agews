#!/usr/bin/env python3
"""استيراد أرشيف FAO ASIS (VHI الشهري وASI) للمحافظات منذ 1991.

  python3 import_asis.py              # سحب ما ينقص (يُستأنف تلقائياً)
  python3 import_asis.py --from 2015  # بداية مختلفة
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agews import asis  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--from", dest="start", type=int, default=1991)
a = ap.parse_args()
govs = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]
print(f"استيراد أرشيف FAO ASIS لـ {len(govs)} محافظة منذ {a.start} ...")
print(asis.import_archive(govs, a.start))

#!/usr/bin/env python3
"""يطابق config/threshold_register.json مع العتبات العاملة، ويرفع إصدار ما تغيّر.

  python3 threshold_register.py           # تحديث السجل
  python3 threshold_register.py --check   # فحص فقط؛ رمز خروج 1 عند الاختلاف
"""
import json
import sys
from datetime import date

from agews import thresholds as T


def main():
    cfg = json.loads((T.ROOT / "config/hazards.json").read_text("utf-8"))
    reg = T.load()
    diff = T.differences(reg, cfg)
    print("\n".join(diff) or "السجل مطابق.")
    if "--check" in sys.argv:
        return 1 if diff else 0
    if diff:
        T.PATH.write_text(json.dumps(T.update(reg, cfg, date.today().isoformat()), ensure_ascii=False, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

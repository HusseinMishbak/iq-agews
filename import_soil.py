#!/usr/bin/env python3
"""رطوبة تربة ERA5-Land عند 5 نقاط زراعية لكل محافظة (CDS). يُستأنف. أول جلب: 90 طلباً."""
import sys
import time

from agews import cropmask, soilcrop

if __name__ == "__main__":
    pts = cropmask.load()
    ids = sys.argv[1:] or list(pts)

    def one(gid):
        for _ in range(6):
            try:
                soilcrop.fetch(gid, pts[gid], log=lambda *a: print(*a, flush=True))
                return
            except Exception as e:  # noqa: BLE001 – يُستأنف من آخر نقطة محفوظة
                print(gid, type(e).__name__, str(e)[:160], flush=True)
                time.sleep(60)

    for gid in ids:  # CDS يرفض الطلبات المتوازية على هذه المجموعة (rejected)
        one(gid)

#!/usr/bin/env python3
"""يعيد توليد النقاط الزراعية للمحافظات التي تغيّرت حدودها (config/asis_cropland_points.json).

بعده: import_asis.py وimport_wapor.py وrun.py --all. بيانات النقاط القديمة تُستبعد تلقائياً حتى يُعاد جلبها.
"""
from datetime import date

from agews import asis, cropmask

if __name__ == "__main__":
    oid = next(i["OBJECTID"] for i in asis.catalog(cropmask.MASK_SERVICE, "1=1") if i["Name"] == cropmask.MASK_LAYER)
    print("تغيّرت:", "، ".join(cropmask.revise(asis.sample_many, oid, date.today().isoformat())) or "لا شيء")

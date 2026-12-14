#!/usr/bin/env python3
"""مهارة قاعدة الجفاف الحالية حسب المنطقة الزراعية (ديمي، ومختلط، ومروي): تحليل للنقاش، لا يغيّر أي عتبة.

يستخدم دوال validate_drought.py نفسها (المواسم المرجعية، والكشف عند مستوى "إنذار" فأعلى) على المحافظات الثماني عشرة،
ويقسم النتيجة حسب المنطقة في config/governorates.json، وقبل موسم 2010-11 وبعده. النتيجة في config/zone_drought_skill.json.

  python3 zone_drought_skill.py      # يحتاج data/cache كما في validate_drought.py
"""
import json
from datetime import date
from pathlib import Path

import validate_drought as V

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "zone_drought_skill.json"
# مواسم جفاف بعد 2010 لها دليل مستقل في مذكرات بحث الدراسة، وليست في القائمة المرجعية. تحليل حساسية فقط:
# القائمة المرجعية نفسها لا تُعدَّل هنا، فتعديلها قرار يحتاج مراجعة مختص.
EXTRA = {
    "2017-18": "جفاف 2018 ظاهر في سلاسل إنتاج الحبوب، والشعير أكثرها حساسية (USDA PSD وWDI/FAOSTAT)",
    "2022-23": "World Weather Attribution (تشرين الثاني 2023): جفاف زراعي امتد 36 شهراً من تموز 2020 إلى حزيران 2023",
    "2024-25": "FAO GIEWS (9 كانون الأول 2026): حصاد 2025 متأثر بالجفاف",
}


def main():
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    ref = cfg["hazards"]["drought"]["reference_droughts"]["seasons"]
    G = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))
    by = V.seasons(cfg, G["governorates"])
    zone = {g["id"]: g["zone"] for g in G["governorates"]}
    out = {"_note": "مهارة قاعدة الجفاف الحالية حسب المنطقة، داخل عينة المعايرة. تحليل للنقاش ولا يغيّر عتبة. يولّده zone_drought_skill.py.",
           "generated": date.today().isoformat(), "split": f"{V.SPLIT}-{V.SPLIT - 1999:02d}", "zones": {}}
    wide = sorted(set(ref) | set(EXTRA))
    out["sensitivity"] = {"added_seasons": EXTRA, "national": {"from_split": V.measure(by, wide, lambda y: y >= V.SPLIT)}}
    for z, name in G["zones"].items():
        sub = {g: s for g, s in by.items() if zone[g] == z}
        out["zones"][z] = {"name": name, "governorates": sorted(sub), "all": V.measure(sub, ref, lambda y: True),
                           "to_split": V.measure(sub, ref, lambda y: y < V.SPLIT), "from_split": V.measure(sub, ref, lambda y: y >= V.SPLIT),
                           "from_split_wider_reference": V.measure(sub, wide, lambda y: y >= V.SPLIT)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for z, v in out["zones"].items():
        print(z, {k: (v[k]["pod"], v[k]["far"], v[k]["csi"]) for k in ("all", "to_split", "from_split", "from_split_wider_reference")})
    n = out["sensitivity"]["national"]["from_split"]
    print("national from_split, wider reference:", n["pod"], n["far"], n["csi"], n["tp"], n["fp"], n["fn"])


if __name__ == "__main__":
    main()

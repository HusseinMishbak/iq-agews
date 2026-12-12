#!/usr/bin/env python3
"""يصحح حدود بغداد في config/boundaries/irq_adm1.geojson من أقضيتها السبعة (ADM2)، ويقتطعها من جاراتها.

لماذا: مضلع بغداد في geoBoundaries ADM1 يغطي المدينة فقط (~900 كم²)، وأقضيتها الزراعية موزعة على بابل وديالى وغيرهما.
الأقضية من الجهاز المركزي للإحصاء وOCHA عبر geoBoundaries ADM2 (CC BY 3.0 IGO).
لا يغيّر إسناد أي قضاء آخر: الأقضية المتنازع عليها قرار مؤسسي.

يُشغَّل مرة واحدة، ويحتاج shapely في بيئة منفصلة (ليست من متطلبات المنظومة). إعادة تشغيله لا تغيّر الناتج.
"""
import json
import math
import ssl
import urllib.request
from pathlib import Path

from shapely import make_valid, set_precision
from shapely.geometry import MultiPolygon, mapping, shape
from shapely.ops import unary_union

PATH = Path(__file__).resolve().parent / "config/boundaries/irq_adm1.geojson"
ADM2 = ("https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
        "gbOpen/IRQ/ADM2/geoBoundaries-IRQ-ADM2_simplified.geojson")
BAGHDAD = {"Al-Adhamiya", "Al-Kadhmiyah", "Al-Karkh", "Al-Risafa", "Al-Thawra", "Al-Mada'in", "Al-Mahmoudiya"}
MIN_KM2 = 5   # شظايا الطرح الناتجة من اختلاف التبسيط بين الملفين


def km2(g):
    return g.area * 111.32 ** 2 * math.cos(math.radians(g.centroid.y)) if not g.is_empty else 0


def clean(g, holes=True):
    parts = [p for p in getattr(make_valid(g), "geoms", [make_valid(g)]) if p.geom_type == "Polygon" and km2(p) >= MIN_KM2]
    if holes:
        parts = [type(p)(p.exterior, [h for h in p.interiors if km2(type(p)(h)) >= MIN_KM2]) for p in parts]
    return MultiPolygon(parts)


def main():
    req = urllib.request.Request(ADM2, headers={"User-Agent": "IQ-AgEWS"})
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r:
        adm2 = json.loads(r.read())["features"]
    found = [make_valid(shape(f["geometry"])) for f in adm2 if f["properties"]["shapeName"] in BAGHDAD]
    if len(found) != len(BAGHDAD):
        raise SystemExit(f"عدد أقضية بغداد {len(found)} لا {len(BAGHDAD)}")
    new = clean(unary_union(found))
    doc = json.loads(PATH.read_text("utf-8"))
    geo = {f["properties"]["gov_id"]: make_valid(shape(f["geometry"])) for f in doc["features"]}
    old = {k: km2(g) for k, g in geo.items()}
    gap = geo["baghdad"].difference(new)      # داخل بغداد القديمة وخارج أقضيتها: يبقى لها حتى لا تنشأ فجوة
    print(f"بقايا المضلع القديم خارج الأقضية: {km2(gap):.0f} كم²")
    new = clean(unary_union([new, geo["baghdad"]]))
    for f in doc["features"]:
        gid = f["properties"]["gov_id"]
        g = new if gid == "baghdad" else geo[gid].difference(new) if geo[gid].intersection(new).area > 0 else None
        if g is None or km2(g.symmetric_difference(geo[gid])) < 1:
            continue
        g = clean(set_precision(g, 1e-5))
        f["geometry"] = json.loads(json.dumps(mapping(g)))
        f["geometry"] = {"type": "MultiPolygon", "coordinates": f["geometry"]["coordinates"]}
        print(f"{gid}: {old[gid]:.0f} → {km2(g):.0f} كم² ({len(g.geoms)} مضلع)")
    doc["_source"] = ("geoBoundaries gbOpen IRQ ADM1 (simplified), 2022, CC0 1.0 – https://www.geoboundaries.org/api/current/gbOpen/IRQ/ADM1/ ؛ "
                      "بغداد من اتحاد أقضيتها: geoBoundaries gbOpen IRQ ADM2, 2021, CC BY 3.0 IGO (Iraq Central Statistics Office, OCHA Iraq)، build_boundaries.py")
    PATH.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()

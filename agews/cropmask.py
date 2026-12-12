"""نقاط الأراضي الزراعية داخل حدود كل محافظة، لأخذ عينات ASIS منها بدل شبكة حول المركز.

الحدود: geoBoundaries IRQ ADM1 (CC0)، ملف config/boundaries/irq_adm1.geojson.
القناع: طبقة الفينولوجيا في FAO ASIS للأراضي الزراعية (ASIS.PHE.GS1.SOS.LC-C).
- قيمة موجودة ≠ 254: بكسل ضمن قناع الأراضي الزراعية (LC-C) في ASIS.
  يشمل 251 (أرض زراعية لم يُرصد فيها موسم) لأنها أرض زراعية معرضة للجفاف أيضاً.
- 254 أو لا قيمة: خارج القناع (صحراء، مياه، عمران...).
الشبكة منتظمة بخطوة 0.1° (~10 كم)، وتُنعَّم إلى 0.05° ثم 0.025° للمحافظات الصغيرة
حتى يبلغ عدد نقاطها الزراعية MIN_POINTS على الأقل.
الناتج ثابت (القناع لا يتغير شهرياً)، فيُحفظ في config/asis_cropland_points.json ويُراجع في Git.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOUNDARIES = ROOT / "config" / "boundaries" / "irq_adm1.geojson"
POINTS = ROOT / "config" / "asis_cropland_points.json"
MASK_SERVICE, MASK_LAYER = "PHE", "ASIS.PHE.GS1.SOS.LC-C"
NOT_CROPLAND = 254
STEPS = (0.1, 0.05, 0.025)
MIN_POINTS = 30


def _in_ring(x, y, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def contains(multipolygon, x, y):
    """نقطة داخل MultiPolygon: داخل الحلقة الخارجية وخارج كل الثقوب."""
    for poly in multipolygon:
        if _in_ring(x, y, poly[0]) and not any(_in_ring(x, y, h) for h in poly[1:]):
            return True
    return False


def grid_points(multipolygon, step):
    xs = [c[0] for poly in multipolygon for c in poly[0]]
    ys = [c[1] for poly in multipolygon for c in poly[0]]
    # الشبكة مثبتة على مضاعفات الخطوة حتى تتطابق النقاط بين التشغيلات
    x0, y0 = round(min(xs) / step) * step, round(min(ys) / step) * step
    pts, ny = [], 0
    while y0 + ny * step <= max(ys):
        y, nx = round(y0 + ny * step, 4), 0
        while x0 + nx * step <= max(xs):
            x = round(x0 + nx * step, 4)
            if contains(multipolygon, x, y):
                pts.append([x, y])
            nx += 1
        ny += 1
    return pts


def load_boundaries(path=BOUNDARIES):
    d = json.loads(Path(path).read_text("utf-8"))
    return {f["properties"]["gov_id"]: f["geometry"]["coordinates"] for f in d["features"]}


def build(sampler, mask_oid, boundaries=None, log=print, chunk=1000):
    """sampler(service, oid, pts) → {index: value}. يعيد {gov_id: {"step", "grid", "points"}}."""
    boundaries = boundaries or load_boundaries()
    out = {}
    for gid, geom in boundaries.items():
        for step in STEPS:
            pts = grid_points(geom, step)
            vals = {}
            for k in range(0, len(pts), chunk):
                part = sampler(MASK_SERVICE, mask_oid, pts[k:k + chunk])
                vals.update({k + i: v for i, v in part.items()})
            crop = [pts[i] for i in sorted(vals) if int(vals[i]) != NOT_CROPLAND]
            if len(crop) >= MIN_POINTS or step == STEPS[-1]:
                out[gid] = {"step": step, "grid": len(pts), "points": crop}
                log(f"  {gid}: {len(crop)} نقطة زراعية من {len(pts)} (خطوة {step}°)")
                break
    return out


def save(points, path=POINTS):
    meta = {"_method": f"شبكة منتظمة داخل حدود geoBoundaries ADM1، مُرشّحة بقناع {MASK_LAYER} (قيمة ≠ {NOT_CROPLAND})",
            "_boundaries": "geoBoundaries gbOpen IRQ ADM1 2022 (CC0)"}
    Path(path).write_text(json.dumps({**meta, "governorates": points}, ensure_ascii=False, indent=1), "utf-8")


def load(path=POINTS):
    p = Path(path)
    if not p.exists():
        return None
    return {gid: v["points"] for gid, v in json.loads(p.read_text("utf-8"))["governorates"].items()}

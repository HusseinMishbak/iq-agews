"""نقاط الأراضي الزراعية داخل حدود كل محافظة، لأخذ عينات ASIS منها بدل شبكة حول المركز.

الحدود: geoBoundaries IRQ ADM1 (CC0)، وبغداد من أقضيتها ADM2 (build_boundaries.py)، ملف config/boundaries/irq_adm1.geojson.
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


def revise(sampler, mask_oid, today, path=POINTS, log=print):
    """يعيد بناء المحافظات التي تغيّرت نقاطها بعد تغيّر حدودها، ويختمها بتاريخ المراجعة ("revised")."""
    old = json.loads(Path(path).read_text("utf-8"))["governorates"]
    new = build(sampler, mask_oid, log=log)
    key = lambda g: (g["step"], sorted(map(tuple, g["points"])))  # noqa: E731
    changed = [gid for gid in new if gid not in old or key(new[gid]) != key(old[gid])]
    save({gid: {**new[gid], "revised": today} if gid in changed else old[gid] for gid in new}, path)
    return changed


# ---------- تطابق البيانات المخزنة مع مراجعة النقاط ----------
def revisions(path=POINTS):
    """{gov_id: تاريخ المراجعة} للمحافظات التي تغيّرت نقاطها فقط."""
    p = Path(path)
    return {gid: g["revised"] for gid, g in json.loads(p.read_text("utf-8"))["governorates"].items() if g.get("revised")} if p.exists() else {}


def _stamps(product, cache):
    p = Path(cache) / f"points_revision_{product}.json"   # ملف لكل منتج: المستوردات قد تعمل بالتوازي
    return p, json.loads(p.read_text("utf-8")) if p.exists() else {}


def outdated(product, cache, path=POINTS):
    """محافظات خُزّنت بيانات هذا المنتج لها بنقاط قديمة: لا تُستخدم حتى يُعاد جلبها."""
    have = _stamps(product, cache)[1]
    return {gid for gid, rev in revisions(path).items() if have.get(gid) != rev}


def stamp(product, gids, cache, path=POINTS):
    (p, d), rev = _stamps(product, cache), revisions(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({**d, **{gid: rev[gid] for gid in gids if gid in rev}}), "utf-8")


def save(points, path=POINTS):
    meta = {"_method": f"شبكة منتظمة داخل حدود geoBoundaries ADM1، مُرشّحة بقناع {MASK_LAYER} (قيمة ≠ {NOT_CROPLAND})",
            "_boundaries": "geoBoundaries gbOpen IRQ ADM1 2022 (CC0)؛ بغداد من ADM2 2021 (CC BY 3.0 IGO)"}
    Path(path).write_text(json.dumps({**meta, "governorates": points}, ensure_ascii=False, indent=1), "utf-8")


def load(path=POINTS):
    p = Path(path)
    if not p.exists():
        return None
    return {gid: v["points"] for gid, v in json.loads(p.read_text("utf-8"))["governorates"].items()}

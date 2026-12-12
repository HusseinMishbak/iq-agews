"""جاهزية إضافة محافظة (جاهزية المرحلة F).

القاعدة عامة: كل ملف إعداد يذكر المحافظات الحالية كلها هو ملف لكل محافظة، فيجب أن يذكر الجديدة أيضاً.
وكل نمط في data/cache/ موجود لكل المحافظات يجب أن يوجد للجديدة. لا يضيف شيئاً؛ يعدّ الناقص فقط.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def gov_ids(root=ROOT):
    return [g["id"] for g in json.loads((Path(root) / "config" / "governorates.json").read_text("utf-8"))["governorates"]]


def per_governorate_files(root=ROOT, gids=None):
    """ملفات الإعداد التي تذكر كل المحافظات الحالية."""
    root = Path(root)
    gids = gids or gov_ids(root)
    out = []
    for f in sorted(list((root / "config").glob("*.json")) + list((root / "config" / "boundaries").glob("*.geojson"))):
        s = f.read_text("utf-8")
        if all(f'"{g}"' in s for g in gids):
            out.append(f)
    return out


def cache_patterns(cache, gids):
    """أنماط ملفات المخزن الموجودة لكل المحافظات، مثل fc16_*.json."""
    seen = {}
    for f in Path(cache).iterdir():
        for g in gids:
            m = re.fullmatch(rf"(.+)_{re.escape(g)}(\..+)", f.name)
            if m:
                seen.setdefault(f"{m[1]}_*{m[2]}", set()).add(g)
    return sorted(p for p, s in seen.items() if s >= set(gids))


def missing_cache(cache, gids, gid):
    return [p.replace("*", gid) for p in cache_patterns(cache, gids) if not (Path(cache) / p.replace("*", gid)).exists()]


def governorate(gid, root=ROOT, name_ar=None, cache=True):
    """{covered، missing، cache_missing، notes} لمحافظة، قائمة أو جديدة."""
    root = Path(root)
    gids = [g for g in gov_ids(root) if g != gid]
    covered, missing = [], []
    for f in per_governorate_files(root, gids):
        rel = str(f.relative_to(root))
        (covered if f'"{gid}"' in f.read_text("utf-8") else missing).append(rel)
    notes = []
    if name_ar:
        for d in json.loads((root / "config" / "districts.json").read_text("utf-8")).get("districts", []):
            if d.get("ar") == name_ar and d.get("gov_id") != gid:
                notes.append(f"'{name_ar}' قضاء ضمن {d['gov_id']} ({d.get('pcode')}): يُفصل عند الإضافة وإلا عُدّت أرضه مرتين")
    c = root / "data" / "cache"
    cm = missing_cache(c, gids, gid) if cache and c.is_dir() else []
    return {"covered": covered, "missing": missing, "cache_missing": cm, "notes": notes}

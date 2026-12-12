"""قواعد وعتبات مرشحة: تُقارن بالعاملة على مواسم لم تدخل في اختيارها، ولا تُستخدم في أي إنذار.

الاعتماد قرار لجنة علمية وطنية. معيار القبول في خارطة الطريق: أداء لا يقل عن السابق خارج العينة.
"""
import copy
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOT = 2000


def load():
    return json.loads((ROOT / "config/candidates.json").read_text("utf-8"))


def apply(cfg, name, doc=None):
    """نسخة من الإعداد بقواعد الجفاف المرشحة. الأصل لا يتغير."""
    c = copy.deepcopy(cfg)
    r = (doc or load())["drought"][name]
    c["hazards"]["drought"]["levels"] = copy.deepcopy(r["levels"])
    if r.get("paths"):
        c["hazards"]["drought"]["paths"] = copy.deepcopy(r["paths"])
    return c


def _csi(by_gov, seasons, ref):
    tp = fp = fn = 0
    for s in seasons:
        for g in by_gov.values():
            if s in g:
                hit, dry = g[s] >= 2, s in ref
                tp, fp, fn = tp + (hit and dry), fp + (hit and not dry), fn + (dry and not hit)
    return tp / (tp + fp + fn) if tp + fp + fn else None


def csi_difference(old, new, ref):
    """CSI للمرشح ناقص العامل، بفاصل 95%. يُعاد أخذ المواسم كاملة: محافظات الموسم الواحد ليست مستقلة."""
    seasons = sorted({s for g in old.values() for s in g})
    rng, boot = random.Random(1), []
    for _ in range(BOOT):
        pick = rng.choices(seasons, k=len(seasons))
        a, b = _csi(old, pick, ref), _csi(new, pick, ref)
        if a is not None and b is not None and any(s in ref for s in pick):
            boot.append(b - a)
    boot.sort()
    q = lambda p: round(boot[min(int(p * len(boot)), len(boot) - 1)], 2)  # noqa: E731
    return {"diff": round(_csi(new, seasons, ref) - _csi(old, seasons, ref), 2), "ci": [q(0.025), q(0.975)], "seasons": len(seasons),
            "dry_seasons": sum(s in ref for s in seasons)}


def decision(d):
    if d["ci"][0] > 0:
        return "better"
    if d["ci"][1] < 0:
        return "worse"
    return "not_worse_unproven" if d["diff"] >= 0 else "lower_unproven"


def stage_days(daily, months, limit, var="temperature_2m_max"):
    """{سنة: أيام بلغت فيها العظمى الحد في أشهر المرحلة}."""
    out = {}
    for t, v in zip(daily["time"], daily[var]):
        if int(t[5:7]) in months and v is not None:
            out[int(t[:4])] = out.get(int(t[:4]), 0) + (v >= limit)
    return out

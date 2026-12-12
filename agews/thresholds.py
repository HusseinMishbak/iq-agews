"""سجل العتبات: كل عتبة عاملة بإصدار وتاريخ وأساس وحساسية واعتماد.

المصدر التشغيلي هو config/hazards.json. السجل يتبعه ولا يقوده: تغيير قيمة يرفع إصدارها ويحفظ السابقة
ويُسقط اعتمادها، لأن الاعتماد يخص القيمة التي رآها المعتمِد.
"""
import copy
import json
from pathlib import Path

from . import indicators as I

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "config" / "threshold_register.json"
NOTE = ("كل العتبات العاملة. تُحدَّث بـ threshold_register.py، ولا تُعدَّل قيمها هنا. since: تاريخ أول تسجيل للقيمة في هذا السجل. "
        "approval فارغ حتى تعتمدها جهة مختصة: {by, date, reference}. sensitivity وrecommendation من تدقيق 2026-12-12، ولا تُعدّ اعتماداً.")


def load(path=PATH):
    return json.loads(Path(path).read_text("utf-8")) if Path(path).exists() else None


def current(cfg):
    """{id: {hazard, level, ind, op, value}} من القواعد العاملة."""
    out = {}

    def add(hz, level, ind, op, value, **k):
        out[f"{hz}.{level}.{ind}"] = {"hazard": hz, "level": level, "ind": ind, "op": op, "value": value, **k}
    for hz, h in cfg["hazards"].items():
        blocks = list(h.get("levels", [])) + ([{**h["forecast_rule"], "level": "forecast"}] if h.get("forecast_rule") else [])
        for b in blocks:
            for c in b.get("any", []) + b.get("all", []):
                add(hz, b["level"], c["ind"], c["op"], c["value"], **({"fallback": True} if c.get("fallback_for") else {}),
                    **({"exploratory": True} if c.get("validation") == "exploratory" else {}))
        for k, v in h.get("persistence_months", {}).items():
            add(hz, int(k), "persistence_months", ">=", v)
    if "livestock_heat" in cfg["hazards"]:       # ثابتة في الكود لا في الإعداد
        for k, v in I.THI_FLOORS.items():
            add("livestock_heat", k, "thi_floor", ">=", v)
        for k, v in I.THI_PCTL.items():
            add("livestock_heat", k, "thi_percentile", ">=", v)
    return out


def _rule(e):
    return {k: e.get(k) for k in ("op", "value", "fallback", "exploratory")}


def differences(reg, cfg):
    old, new = {e["id"]: e for e in (reg or {}).get("entries", [])}, current(cfg)
    return sorted(set(old) ^ set(new) | {i for i in set(old) & set(new) if _rule(old[i]) != _rule(new[i])})


def update(reg, cfg, today):
    """سجل مطابق لـcfg. القيم غير المتغيرة تبقى كما هي حرفياً."""
    old, changed = {e["id"]: e for e in (reg or {}).get("entries", [])}, set(differences(reg, cfg))
    entries = []
    for i, c in current(cfg).items():
        if i not in changed:
            entries.append(copy.deepcopy(old[i]))
            continue
        p = old.get(i)
        past = [{k: v for k, v in p.items() if k not in ("history", "id", "hazard", "level", "ind")} | {"until": today}] + p["history"] if p else []
        entries.append({"id": i, **c, "version": p["version"] + 1 if p else 1, "since": today,
                        "sensitivity": None, "recommendation": None, "approval": None, "history": past})
    retired = list((reg or {}).get("retired", [])) + [{**old[i], "until": today} for i in changed if i in old and i not in current(cfg)]
    return {"_note": NOTE, "entries": entries, "retired": retired}

"""محرك المحفزات: يقرأ القواعد من config/hazards.json ويطبقها على المؤشرات.

المنطق متسلسل: المستوى k يتطلب تحقق المستوى k-1.
كل قرار يرافقه "دليل" مقروء يشرح سبب المستوى (الشفافية شرط للثقة).
"""
import operator

OPS = {"<=": operator.le, "<": operator.lt, ">=": operator.ge, ">": operator.gt, "==": operator.eq}


def check(cond, ind, labels):
    v = ind.get(cond["ind"])
    label = labels.get(cond["ind"], {}).get("label", cond["ind"])
    # شرط بديل: لا يُستخدم إذا توفر أي من المؤشرات الأصلية التي يحل محلها
    if cond.get("fallback_for") and any(ind.get(k) is not None for k in cond["fallback_for"]):
        return False, {"ind": cond["ind"], "label": label, "value": v, "rule": f"{cond['op']} {cond['value']}",
                       "met": False, "note": "غير مستخدم: البيانات الأصلية متوفرة"}
    if v is None:
        return None, {"ind": cond["ind"], "label": label, "value": None, "rule": f"{cond['op']} {cond['value']}", "met": None}
    met = OPS[cond["op"]](v, cond["value"])
    ev = {"ind": cond["ind"], "label": label, "value": v, "rule": f"{cond['op']} {cond['value']}", "met": met}
    if cond.get("note"):
        ev["note"] = cond["note"]
    # عتبة استكشافية غير متحقق منها علمياً: تُحسب وتُعرض نتيجتها، لكنها لا ترفع المستوى
    if cond.get("validation") == "exploratory":
        ev["met"], ev["exploratory"], ev["exploratory_met"] = False, True, met
        return False, ev
    return met, ev


def eval_block(block, ind, labels):
    conds = block.get("any") or block.get("all") or []
    mode = "any" if "any" in block else "all"
    results, evid = [], []
    for c in conds:
        met, ev = check(c, ind, labels)
        results.append(met)
        evid.append(ev)
    known = [r for r in results if r is not None]
    if block.get("min_groups"):     # أدلة من مجموعات مختلفة (هطول، تربة، ماء، نبات)، لا مؤشران من المجموعة نفسها
        ok = len({c["group"] for c, r in zip(conds, results) if r}) >= block["min_groups"]
    elif mode == "any":
        ok = any(known)
    else:
        ok = bool(known) and len(known) == len(results) and all(known)
    return ok, evid


def _climb(levels, ind, labels, extra=None):
    level, evidence = 0, []
    for block in sorted(levels, key=lambda b: b["level"]):
        ok, ev = eval_block(block, ind, labels)
        evidence.append({"level": block["level"], "met": ok, "conditions": ev, **(extra or {})})
        if ok and block["level"] == level + 1:
            level = block["level"]
        else:
            break
    return level, evidence


def evaluate(hazard, ind, labels, month=None, zone=None):
    """إرجاع {level, evidence, forecast_raised, missing}."""
    level, evidence = _climb(hazard["levels"], ind, labels)
    for p in hazard.get("paths", []):       # مسارات بديلة (مرشحة): المستوى هو الأعلى بينها
        if zone in p.get("zones", [zone]):
            lv, ev = _climb(p["levels"], ind, labels, {"path": p["name"]})
            level, evidence = max(level, lv), evidence + ev
    forecast_raised = False
    fr = hazard.get("forecast_rule")
    if fr and (month is None or month in fr.get("issue_months", range(1, 13))):
        ok, ev = eval_block(fr, ind, labels)
        evidence.append({"level": "forecast", "met": ok, "label": fr.get("label"), "conditions": ev})
        if ok and level < fr["max_level"]:
            level = fr["max_level"]
            forecast_raised = True
    missing = sorted({c["label"] for e in evidence for c in e["conditions"] if c["value"] is None})
    return {"level": level, "evidence": evidence, "forecast_raised": forecast_raised, "missing": missing}

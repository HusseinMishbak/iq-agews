"""وحدة الرصد الصحي (One Health) على نمط WHO EWARS.

المدخل: أعداد أسبوعية للحالات لكل محافظة ومرض (CSV):
  week_start, governorate_id, disease, cases, source, reporter
المنطق لكل مرض في آخر أسبوع مُبلَّغ:
  - أمراض "فورية" (مثل الكوليرا والحمى النزفية): حالة واحدة تكفي لمستوى محدد في الإعداد.
  - بقية الأمراض: مقارنة الأسبوع الحالي بخط أساس الأسابيع السابقة (المتوسط + k × الانحراف المعياري)،
    مع حد أدنى لعدد الحالات حتى لا تُطلق أعداد صغيرة إنذاراً.
"""
import csv
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, pstdev


def load(paths, gov_ids, diseases):
    rows, issues = {}, []
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as f:
            for n, r in enumerate(csv.DictReader(f), start=2):
                if not any((v or "").strip() for v in r.values()):
                    continue
                where = f"{path.name} سطر {n}"
                try:
                    wk = date.fromisoformat(r["week_start"].strip())
                    cases = int(float(r["cases"]))
                except (KeyError, ValueError):
                    issues.append(f"{where}: أسبوع أو عدد حالات غير صالح")
                    continue
                g, d = r.get("governorate_id", "").strip(), r.get("disease", "").strip()
                if g not in gov_ids or d not in diseases or cases < 0:
                    issues.append(f"{where}: محافظة أو مرض غير معروف أو عدد سالب ({g}/{d})")
                    continue
                rows.setdefault((g, d), {})[wk] = {"cases": cases, "source": r.get("source", ""), "reporter": r.get("reporter", "")}
    return rows, issues


def evaluate_gov(gov_id, rows, cfg, today=None):
    today = today or date.today()
    H = cfg["hazards"]["health"]
    diseases = H["diseases"]
    k = H["sd_multipliers"]  # {"1":1.5,"2":2,"3":3}
    out, level, evidence = [], 0, []
    any_data = False
    for dis, dcfg in diseases.items():
        series = rows.get((gov_id, dis))
        if not series:
            continue
        any_data = True
        weeks = sorted(series)
        last = weeks[-1]
        stale = (today - last).days > H.get("max_report_age_days", 14)
        cur = series[last]["cases"]
        base = [series[w]["cases"] for w in weeks if last - timedelta(weeks=H["baseline_weeks"]) <= w < last]
        lvl, rule = 0, ""
        if not stale:
            if dcfg.get("immediate") and cur >= 1:
                lvl, rule = dcfg["immediate_level"], "مرض فوري الإبلاغ: حالة واحدة تكفي"
            elif len(base) >= H["min_baseline_weeks"] and cur >= dcfg.get("min_cases", 5):
                mu, sd = mean(base), pstdev(base)
                # بيانات أعداد: الانحراف لا يقل عن جذر المتوسط (توزيع بواسون)،
                # وإلا أطلق خط أساس شبه ثابت إنذاراً عند زيادة حالة أو حالتين
                sd = max(sd, mu ** 0.5, 1.0)
                for L in (3, 2, 1):
                    if cur >= mu + k[str(L)] * sd:
                        lvl, rule = L, f">= المتوسط {mu:.1f} + {k[str(L)]}×{sd:.1f}"
                        break
        level = max(level, lvl)
        out.append({"disease": dis, "name": dcfg["name"], "week": last.isoformat(), "cases": cur, "level": lvl,
                    "stale": stale, "baseline_mean": round(mean(base), 1) if base else None,
                    "series": [{"w": w.isoformat(), "c": series[w]["cases"]} for w in weeks[-12:]],
                    "source": series[last]["source"]})
        if lvl:
            evidence.append({"level": lvl, "met": True, "conditions": [
                {"ind": dis, "label": f"{dcfg['name']} – حالات أسبوع {last.isoformat()}", "value": cur, "rule": rule, "met": True}]})
    if not any_data:
        return {"level": None, "no_data": True, "evidence": [], "diseases": [], "indicators": {}}
    return {"level": level, "evidence": evidence, "diseases": out, "indicators": {d["disease"]: d["cases"] for d in out}}

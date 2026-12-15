#!/usr/bin/env python3
"""مطابقة سجلي الأمراض الحيوانية: WAHIS مقابل السجل الثاني (WRLFMD وProMED ونشرة الأمن الغذائي). تحضيري لـ MAT-09.

  python3 verify_animal_register.py     # بلا شبكة؛ يقرأ config/animal_disease_reference.json و config/animal_disease_register2.json

لا يغيّر قاعدة ولا مستوى. جدول الدرجات المقترح غير معتمد، فالمطابقة تحضيرية.
الطريقة مثبتة في config/animal_disease_register2.json في commit قبل المطابقة.
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WAHIS = ROOT / "config" / "animal_disease_reference.json"
REG2 = ROOT / "config" / "animal_disease_register2.json"
OUT = ROOT / "config" / "animal_disease_register_agreement.json"
PERIOD = ("2006-01", "2026-12")
DISEASES = ("FMD", "HPAI", "PPR", "LSD")
INDEPENDENT = ("wrlfmd_lab", "promed_repost", "fsm")
SEVERE = ("First occurrence in the country", "Recurrence of an eradicated", "New strain in the country")
MEDIUM = ("Unexpected change", "New strain in a zone", "First occurrence in a zone")


def family(name):
    n = (name or "").lower()
    if "foot and mouth" in n:
        return "FMD"
    if "avian influenza" in n and "(poultry)" in n:
        return "HPAI"
    if "peste des petits" in n:
        return "PPR"
    if "lumpy skin" in n:
        return "LSD"
    return None


def wahis_score(reason, fam):
    r = reason or ""
    s = 3 if r.startswith(SEVERE) else 2 if r.startswith(MEDIUM) else 1
    return max(s, 2) if fam in DISEASES else s


def first_years(history):
    """{نمط: أول سنة} من سلاسل السنوات في تاريخ WRLFMD."""
    out = {}
    for k, v in history.items():
        if k == "note":
            continue
        ys = [int(x[:4]) for x in v.replace("–", "،").replace(",", "،").split("،") if x.strip()[:4].isdigit()]
        out[k] = sorted(ys)
    return out


def register_score(item, years):
    if not item.get("confirmed"):
        return None
    y = int(item["date"][:4])
    new = any(not any(p < y for p in years.get(s, [])) for s in item.get("serotypes", []))
    return 3 if new else 2


def month_shift(m, k):
    y, mo = int(m[:4]), int(m[5:7]) + k
    y, mo = y + (mo - 1) // 12, (mo - 1) % 12 + 1
    return f"{y:04d}-{mo:02d}"


def agreement(wahis_events, register, history, tol=0):
    years = first_years(history)
    W = [(family(e["disease"]), e["start"][:7], wahis_score(e.get("reason"), family(e["disease"])), e["event_id"])
         for e in wahis_events if family(e["disease"]) and PERIOD[0] <= e["start"][:7] <= PERIOD[1]]
    R = [(i["disease"], i["date"][:7], register_score(i, years), i) for i in register
         if i["source_type"] in INDEPENDENT and i["disease"] in DISEASES and PERIOD[0] <= i["date"][:7] <= PERIOD[1]]
    near = lambda m: {month_shift(m, k) for k in range(-tol, tol + 1)}
    w_found = [w for w in W if any(r[0] == w[0] and r[1] in near(w[1]) for r in R)]
    episodes = sorted({(r[0], r[1]) for r in R})
    r_found = [e for e in episodes if any(w[0] == e[0] and w[1] in near(e[1]) for w in W)]
    pairs = []
    for w in W:
        sc = [r[2] for r in R if r[0] == w[0] and r[1] in near(w[1]) and r[2] is not None]
        if sc:
            pairs.append({"event_id": w[3], "disease": w[0], "month": w[1], "wahis_score": w[2], "register_score": max(sc)})
    return {"tolerance_months": tol, "wahis_events": len(W), "wahis_found": len(w_found),
            "wahis_found_ids": [w[3] for w in w_found], "wahis_missed": [[w[0], w[1], w[3]] for w in W if w not in w_found],
            "register_episodes": len(episodes), "register_found": len(r_found),
            "register_missed": [list(e) for e in episodes if e not in r_found],
            "scored_pairs": len(pairs), "score_equal": sum(p["wahis_score"] == p["register_score"] for p in pairs), "pairs": pairs,
            "by_disease": {d: [sum(w[0] == d for w in W), sum(w[0] == d for w in w_found)] for d in DISEASES}}


def main():
    w = json.loads(WAHIS.read_text("utf-8"))["events"]
    r = json.loads(REG2.read_text("utf-8"))
    out = {"_note": "مطابقة تحضيرية لـ MAT-09: WAHIS مقابل السجل الثاني. جدول الدرجات مقترح غير معتمد. لا تغيير في أي قاعدة أو مستوى. المحافظة TBD: قائمة WAHIS العامة بلا محافظة. يولّده verify_animal_register.py.",
           "generated": date.today().isoformat(), "period": list(PERIOD), "governorate_match": "TBD",
           "same_month": agreement(w, r["register"], r["wrlfmd_serotype_history"], 0),
           "plus_minus_1_month": agreement(w, r["register"], r["wrlfmd_serotype_history"], 1)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for k in ("same_month", "plus_minus_1_month"):
        a = out[k]
        print(f"{k}: WAHIS {a['wahis_found']}/{a['wahis_events']}، السجل الثاني {a['register_found']}/{a['register_episodes']}، درجات متساوية {a['score_equal']}/{a['scored_pairs']}")
        print(f"  فائتة WAHIS: {a['wahis_missed']}")
        print(f"  فائتة السجل الثاني: {a['register_missed']}")
        print(f"  أزواج: {a['pairs']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

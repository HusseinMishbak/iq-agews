#!/usr/bin/env python3
"""قدرة تجربة الظل للجفاف على الحكم: كم حدثاً يلزم حتى يتجاوز الطرف الأدنى لفاصل الثقة هدفاً مقترحاً؟ (حساب فقط)

لا يضع أهدافاً ولا يملأ config/pilot_trial.json: المعايير تضعها وزارة الزراعة مع لجنة التفعيل وتُقفل قبل الموسم.
يحسب، لمهارة مفترضة مساوية لما قيس على الأرشيف، فاصل Wilson 95% لـPOD ولـFAR حسب عدد الأحداث والإنذارات،
فيُرى هل تستطيع تجربة بثلاث محافظات وسبعة أشهر (21 محافظة-شهراً) أن تحكم أصلاً.
  python3 shadow_trial_power.py
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "shadow_trial_power.json"
Z = 1.96
# مهارة الجفاف المقيسة على الأرشيف (docs/reports؛ سجل النضج MAT-01)
SKILL = {"station_list_hatem_2024": {"pod": 0.79, "far": 0.31}, "spi3_vs_gpcc": {"pod": 0.63, "far": 0.38}}


def wilson(p, n):
    if n == 0:
        return None, None
    c = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return round(c - h, 2), round(c + h, 2)


def needed(p, bound, upper=False, nmax=400):
    """أقل عدد يجعل الطرف المعني من الفاصل يتجاوز الحد، إن كانت المهارة الحقيقية p تماماً."""
    for n in range(2, nmax):
        lo, hi = wilson(p, n)
        if (hi <= bound) if upper else (lo >= bound):
            return n
    return None


def main():
    rows = {}
    for name, s in SKILL.items():
        rows[name] = {
            "assumed": s,
            "pod_interval_by_events": {n: wilson(s["pod"], n) for n in (3, 5, 10, 20, 40)},
            "far_interval_by_warnings": {n: wilson(s["far"], n) for n in (3, 5, 10, 20, 40)},
            "events_needed_for_pod_lower_bound": {str(b): needed(s["pod"], b) for b in (0.4, 0.5, 0.6)},
            "warnings_needed_for_far_upper_bound": {str(b): needed(s["far"], b, upper=True) for b in (0.5, 0.6, 0.7)},
        }
    out = {"_note": "حساب فقط، لا أهداف. فاصل Wilson 95% لمهارة مفترضة تساوي ما قيس على الأرشيف. المعايير تضعها وزارة الزراعة "
                    "مع لجنة التفعيل وتُقفل قبل الموسم. يولّده shadow_trial_power.py.",
           "trial_units": {"governorates": 3, "months": 7, "governorate_months": 21}, "confidence": 0.95, "method": "Wilson score",
           "by_assumed_skill": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

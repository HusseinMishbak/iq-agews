"""سجل التوقعات الصادرة: مهارة تُقاس بتوقعات صدرت فعلاً، وتتراكم من أول تشغيل.

لماذا: لا أرشيف مفتوحاً لتوقعات CAMS وGloFAS الماضية، فمهارة الغبار والفيضان لا تُقاس بأثر رجعي.
كل تشغيل حي يحفظ مستوى كل خطر كما صدر. وحين يكتمل أفقه، يُحسب المستوى نفسه بالقواعد نفسها من البيانات
المرصودة أو المحاكاة للأيام ذاتها (دوال performance.*_hindcast)، ويُقارن به.

المرجع ليس محطات: ERA5-Land للحرارة، وأرشيف CAMS للغبار، ومحاكاة GloFAS للفيضان. مرجع الغبار والفيضان من
عائلة النموذج المُتوقِّع نفسه، فالنتيجة هناك اتساق التوقع مع تحليل النموذج، وهي أعلى من المهارة الحقيقية.
"""
import json
from pathlib import Path

from .verification import contingency

ROOT = Path(__file__).resolve().parent.parent
KIND = {"heat": "fc16", "frost": "fc16", "livestock_heat": "fc16", "dust": "dust", "flood": "river"}
REFERENCE = {"heat": "ERA5-Land", "frost": "ERA5-Land", "livestock_heat": "ERA5-Land", "dust": "CAMS", "flood": "GloFAS"}
MIN_EVENTS = 10     # أقل عدد حالات متحققة قبل عرض نسب الكشف والإنذار الكاذب


def _path(store):
    return Path(store or ROOT / "data") / "forecast_log.json"


def load(store=None):
    p = _path(store)
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def record(data, store=None):
    """يضيف توقعات اليوم: {تاريخ الإصدار: {خطر: {محافظة: مستوى}}}. الجلب الحي فقط.

    نسخة مخزنة من يوم سابق ليست توقعاً صدر اليوم، وبيانات العرض والاختبار لا تدخل السجل.
    تشغيل ثانٍ في اليوم نفسه يستبدل الأول لكل محافظة جُلبت."""
    log = load(store)
    if data.get("demo") or data.get("sandbox"):
        return log
    day = data["generated"][:10]
    new = {}
    for r in data["results"]:
        for hz, kind in KIND.items():
            h, st = (r.get("hazards") or {}).get(hz) or {}, (r.get("data_status") or {}).get(kind) or {}
            if h.get("level") is not None and not h.get("out_of_season") and st.get("mode") == "live" and st.get("status") == "fresh":
                new.setdefault(hz, {})[r["id"]] = h["level"]
    if new:
        today = log.setdefault(day, {})
        for hz, levels in new.items():
            today.setdefault(hz, {}).update(levels)
        p = _path(store)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(log, sort_keys=True), "utf-8")
        tmp.replace(p)      # استبدال ذري: انقطاع أثناء الكتابة لا يتلف السجل
    return log


def verify(log, observed):
    """observed: {خطر: {محافظة: {يوم البدء: المستوى المتحقق}}}. يُقارن ما اكتمل أفقه فقط."""
    out = {}
    for hz in KIND:
        pairs, issued = [], 0
        days = [d for d in log if log[d].get(hz)]
        for d in days:
            for gid, f in log[d][hz].items():
                issued += 1
                o = observed.get(hz, {}).get(gid, {}).get(d)
                if o is not None:
                    pairs.append((f, o))
        levels = {}
        for k in (1, 2, 3):
            c = contingency([(f >= k, o >= k) for f, o in pairs])
            if c["hits"] + c["misses"] < MIN_EVENTS:    # نسبة من حالات قليلة تضلل أكثر مما تفيد
                c.update(dict.fromkeys(("pod", "far", "precision", "csi", "frequency_bias")))
            levels[str(k)] = c
        out[hz] = {"days": len(days), "first": min(days, default=None), "issued": issued, "verified": len(pairs),
                   "pending": issued - len(pairs), "reference": REFERENCE[hz], "levels": levels}
    return {"min_events": MIN_EVENTS, "hazards": out}

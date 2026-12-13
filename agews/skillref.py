"""مراجع تحقق الصقيع والغبار.

الغبار: لا رصد رسمياً للغبار في المنظومة. المرجع هنا الطقس الحاضر في تقارير SYNOP بمطارات GHCNh من NOAA
(كل 3 ساعات): رموز WMO 06–09 غبار عالق أو مُثار، و30–35 عاصفة غبار أو رمل. يوم غبار في المحطة = تقرير
واحد على الأقل برمز غبار ورؤية ≤ VIS_KM. الشديد: رمز 30–35 أو رؤية ≤ 1 كم. الضباب الدخاني (05) لا يُحتسب.
رؤية GSOD اليومية لا تصلح مرجعاً: كثير من المحطات تُسقفها عند نحو 10 كم، ومتوسط اليوم يخفي عاصفة ساعتين.

الصقيع: تجربة تصحيح انحياز الصغرى إلى المحطة، يُقدَّر قبل تاريخ فاصل ويُختبر بعده.
للتحقق فقط؛ لا يدخل القرار.
"""
import csv
import io
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from . import net

ROOT = Path(__file__).resolve().parent.parent
GHCNH = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/{y}/psv/GHCNh_{s}_{y}.psv"
UTC = timedelta(hours=3)
DUST_CODES = {"06", "07", "08", "09"} | {str(c) for c in range(30, 36)}
SEVERE_CODES = {str(c) for c in range(30, 36)}
MIN_HOURS = 16              # ساعات مختلفة في اليوم المحلي حتى يُعد اليوم مرصوداً
VIS_KM = 5.0
SEVERE_KM = 1.0


def _codes(r):
    for k in ("pres_wx_MW1", "pres_wx_MW2", "pres_wx_MW3"):
        v = (r.get(k) or "").strip()
        if v:
            yield v.split(":")[-1].zfill(2)


def parse_weather(text):
    """{يوم محلي: [ساعات مرصودة، يوم غبار، يوم غبار شديد]}."""
    hours, dust, severe = {}, set(), set()
    for r in csv.DictReader(io.StringIO(text), delimiter="|"):
        t = datetime.fromisoformat(r["DATE"]) + UTC
        d = t.date().isoformat()
        hours.setdefault(d, set()).add(t.hour)
        codes = set(_codes(r)) & DUST_CODES
        if not codes:
            continue
        try:
            vis = float(r["visibility"])
        except (KeyError, ValueError):
            vis = None
        if vis is not None and vis <= VIS_KM:
            dust.add(d)
        if codes & SEVERE_CODES or (vis is not None and vis <= SEVERE_KM):
            severe.add(d)
    return {d: [len(h), d in dust, d in severe] for d, h in hours.items()}


def load_weather(gov_id, years, cache, offline=False, get=None, config=None):
    """{يوم: (يوم غبار، شديد)} للأيام المرصودة كفاية، من المخزن، ويُجلب الناقص. سنة غير منشورة (404) تُتجاوز."""
    sid = (config or json.loads((ROOT / "config/stations_noaa.json").read_text("utf-8")))["stations"].get(gov_id, {}).get("ghcnh")
    out = {}
    if not sid:
        return out
    cache = Path(cache)
    for y in years:
        p = cache / f"station_ghcnhwx_{sid}_{y}.json"
        if p.exists() and (offline or y < date.today().year):
            part = json.loads(p.read_text("utf-8"))
        elif offline:
            continue
        else:
            url = GHCNH.format(y=y, s=sid)
            try:
                text = get(url) if get else net.with_retry(lambda: net.request(url)).text()
            except net.HttpError as e:
                if e.code != 404:
                    raise
                text = None
            part = parse_weather(text) if text else {}
            cache.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(part), "utf-8")
        out.update({d: (bool(v[1]), bool(v[2])) for d, v in part.items() if v[0] >= MIN_HOURS})
    return out


def dust_level_rule(hazard):
    """[(المستوى، المئين، المضاعف)] من إعداد الخطر نفسه، لا أرقام مكررة في الكود."""
    out = []
    for b in hazard["levels"]:
        for c in b["any"]:
            if c["ind"].startswith("dust_ratio_"):
                out.append((b["level"], c["ind"].removeprefix("dust_ratio_"), c["value"]))
    return sorted(out)


def cams_levels(hist, clim, rule):
    """{يوم: مستوى} لأقصى الغبار اليومي في CAMS، بالقاعدة التشغيلية نفسها على يوم واحد."""
    out = {}
    for d, v in zip(hist["time"], hist["dust"]):
        if v is None:
            continue
        lv = 0
        for level, p, mult in rule:
            if clim.get(p) and v / clim[p] >= mult:
                lv = max(lv, level)
        out[d] = lv
    return out


def auc(pos, neg):
    """احتمال أن تفوق قيمة يوم الحدث قيمة يوم بلا حدث (0.5 = لا تمييز)."""
    import bisect
    if not pos or not neg:
        return None
    neg = sorted(neg)
    s = sum(bisect.bisect_left(neg, p) + 0.5 * (bisect.bisect_right(neg, p) - bisect.bisect_left(neg, p)) for p in pos)
    return round(s / (len(pos) * len(neg)), 3)


def matched_frequency(pos, neg):
    """POD حين تُصدر الإنذارات بعدد أيام الحدث نفسه: مهارة الترتيب بلا أثر لمستوى العتبة."""
    if not pos:
        return None
    t = sorted(pos + neg, reverse=True)[len(pos) - 1]
    return {"threshold_ratio": round(t, 2), "pod": round(sum(p >= t for p in pos) / len(pos), 2)}


def tmin_bias(fc_pairs, split, min_n=60):
    """{(محافظة، شهر): انحياز الصغرى} من أزواج قبل split، بنافذة ثلاثة أشهر. أقل من min_n: صفر."""
    by = {}
    for d, g, t, f, o in fc_pairs:
        if t <= split:
            by.setdefault((g, int(t[5:7])), []).append(f - o)
    out = {}
    for g in {g for g, _ in by}:
        for m in range(1, 13):
            e = [x for j in ((m - 2) % 12 + 1, m, m % 12 + 1) for x in by.get((g, j), [])]
            out[g, m] = sum(e) / len(e) if len(e) >= min_n else 0.0
    return out

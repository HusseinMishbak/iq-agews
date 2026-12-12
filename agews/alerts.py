"""سجل الإنذارات: يحوّل كل مستوى فوق "عادي" إلى إنذار موثق.

لكل إنذار: معرّف ثابت طوال دورته، وتاريخ بدء المستوى، وفترة الصلاحية، وطبيعة البيانات
(رصد، إعادة تحليل، توقع، بلاغ ميداني)، ودرجة الثقة مع أسبابها، والقطاعات الزراعية المتأثرة،
وحالة التوصية (آلية أولية أم معتمدة)، وحالة المراجعة من مهمة تأكيد لجنة التفعيل.

الثقة لا تُخترع: تُشتق من عوامل صريحة تظهر مع الإنذار:
- حالة التحقق العلمي للمؤشرات التي أطلقت المستوى (سجل المؤشرات).
- حداثة البيانات (بيانات متأخرة تخفض الثقة).
- تقاطع الأدلة: أكثر من مؤشر مستقل متحقق عند المستوى نفسه يرفعها.
- مصدر الإطلاق: المحفز الاستشرافي الموسمي وحده ثقته منخفضة.
"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .protocols import approved_level

ROOT = Path(__file__).resolve().parent.parent
IMERG_DRY, IMERG_NORMAL = 70, 100      # % من المعدل، مبدئية
CONF = ("منخفضة", "متوسطة", "عالية")
CAP_CERTAINTY = {"عالية": "Likely", "متوسطة": "Possible", "منخفضة": "Unknown"}  # Unlikely في CAP تعني "لا يُتوقع حدوثه"، لا "ثقة منخفضة"
DOMAINS = {"crops": "المحاصيل", "livestock": "الثروة الحيوانية", "rangeland": "المراعي",
           "irrigation_water": "مياه الري", "soil_land": "التربة والأراضي الزراعية"}
NATURE = {"forecast": "توقع مستقبلي", "observed": "رصد بالأقمار الصناعية", "monthly": "رصد وإعادة تحليل واستشعار عن بعد", "manual": "بلاغ ميداني مؤسسي",
          "seasonal": "توقع موسمي"}
# أفق صلاحية الإنذار بعد صدوره، بالأيام، حسب نوع الخطر
HORIZON_DAYS = {"heat": 16, "frost": 16, "livestock_heat": 16, "dust": 5, "flood": 30, "fire": 3}
SINCE_KEEP_DAYS = 7
VALIDATED = {"operational_candidate"}
# مؤشرات العائلة الواحدة مشتقة من المتغير والمصدر نفسيهما، فاجتماعها ليس تقاطع أدلة مستقلة.
# SPEI وSPI يتشاركان الهطول؛ وVHI وASI من أرشيف ASIS نفسه (وASI مشتق من VHI).
FAMILY = {"spi": "الهطول", "spei": "الهطول", "seas3": "الهطول", "sm": "رطوبة التربة", "q30": "تصريف الأنهار",
          "reservoir": "الخزانات", "vhi": "الغطاء النباتي", "asi": "الغطاء النباتي", "heat": "الحرارة", "tmax": "الحرارة",
          "tmin": "الحرارة", "frost": "الحرارة", "winter": "الحرارة", "thi": "الحرارة والرطوبة", "dust": "الغبار", "flood": "التصريف"}


# مؤشرات قيست مهارة توقعها فعلاً وكانت منخفضة (agews/verification.py)
LOW_SKILL = {"winter_cold_rp"}


def family(ind):
    return FAMILY.get(re.match(r"[a-z]+\d*", ind)[0], FAMILY.get(re.match(r"[a-z]+", ind)[0], ind))


def _met_conditions(h):
    """شروط المستوى الحالي المتحققة (أو شروط المحفز الاستشرافي إن كان هو سبب الرفع)."""
    lvl = h.get("level") or 0
    out = []
    for e in h.get("evidence", []):
        if e.get("met") and ((e["level"] == "forecast" and h.get("forecast_raised")) or e["level"] == lvl):
            out += [c for c in e["conditions"] if c.get("met")]
    return out


def satellite_rain(h):
    """(أثر الهطول بالأقمار على الثقة: −1 أو 0 أو 1، الأسباب).

    CHIRPS v3 وIMERG دليل واحد لا دليلان: مناخ CHIRPS v3 (CHPclim2) يُدخل IMERG v6 Final، فاتفاقهما لا يُحسب مرتين.
    إن تعارضا فلا أثر. عتبتا IMERG مبدئيتان. لا يغيران المستوى أبداً."""
    if not h.get("level"):
        return 0, []
    votes, reasons = [], []
    ch, im = h.get("chirps") or {}, h.get("imerg") or {}
    if ch.get("spi3") is not None and ch.get("usable", True):      # شهر قديم لا يؤكد الحاضر ولا يخالفه
        tag = "، أولي" if ch.get("prelim") else ""
        votes.append(1 if ch["spi3"] <= -1 else -1 if ch["spi3"] >= 0 else 0)
        if votes[-1]:
            reasons.append(f"CHIRPS على الأراضي الزراعية {'يؤكد' if votes[-1] > 0 else 'لا يؤكد'} العجز (SPI-3 = {ch['spi3']} في {ch['month']}{tag})")
    if im.get("pct_normal") is not None:
        # معامل تصحيح Late من سنة واحدة: لا أثر إلا إن بقي الحكم نفسه بالتصحيح وبدونه
        both = (im["pct_normal"], im.get("pct_uncorrected", im["pct_normal"]))
        votes.append(1 if max(both) <= IMERG_DRY else -1 if min(both) >= IMERG_NORMAL else 0)
        if votes[-1]:
            reasons.append(f"IMERG على الأراضي الزراعية {'يؤكد' if votes[-1] > 0 else 'لا يؤكد'} العجز (هطول 3 أشهر = {im['pct_normal']}% من المعدل حتى {im['month']})")
    if 1 in votes and -1 in votes:
        reasons.append("مصدرا الهطول بالأقمار متعارضان، فلا أثر لهما على الثقة")
    return max(-1, min(1, sum(votes))), reasons


def thresholds_approved(record):
    """اعتماد رسمي موثق للعتبات: جهة وتاريخ ومرجع معاً (hazards.<id>.thresholds_approval)."""
    return all(str((record or {}).get(k) or "").strip() for k in ("authority", "date", "reference"))


def confidence(h, registry, approval=None):
    """(الدرجة، الأسباب). تبدأ متوسطة. "عالية" تحتاج منهجية معيارية واعتماداً رسمياً موثقاً للعتبات معاً."""
    reasons = []
    score = 1
    conds = _met_conditions(h)
    inds = sorted({c["ind"] for c in conds})
    statuses = {i: (registry.get(i) or {}).get("validation_status", "unknown") for i in inds}
    if inds and all(s in VALIDATED for s in statuses.values()):
        reasons.append("المؤشرات المستخدمة بمنهجية معيارية")
    else:
        reasons.append("عتبات مبدئية تحتاج تحققاً علمياً")
    fams = sorted({family(i) for i in inds})
    if len(fams) >= 2:
        score += 1
        reasons.append(f"تقاطع أدلة من مصادر مختلفة: {'، '.join(fams)}")
    vote, why = satellite_rain(h)
    score += vote
    reasons += why
    if inds and set(inds) <= LOW_SKILL:
        score -= 1
        reasons.append("مهارة هذا التوقع منخفضة في الاختبار بتوقعات سابقة (docs/STATUS.md)")
    if "report_status" in h and h["report_status"] != "confirmed":
        score -= 1
        reasons.append({"suspected": "اشتباه غير مؤكد", "reported": "بلاغ ميداني لم يُؤكَّد مختبرياً أو فنياً"}.get(
            h["report_status"], "حالة البلاغ (اشتباه أو مؤكد) غير محددة"))
    if h.get("pending_approval"):
        score -= 1
        reasons.append("بلاغ لم يعتمده شخص ثانٍ مخوّل بعد")
    if h.get("stale_data"):
        score -= 1
        reasons.append("بيانات متأخرة عن موعدها")
    if h.get("forecast_raised"):
        score = 0
        reasons.append("رفعه التوقع الموسمي وحده، ومهارته غير مختبرة على العراق")
    if not inds and not h.get("forecast_raised"):
        score = 0
        reasons.append("لا شرط متحقق صريح في الأدلة")
    # لا "عالية" قبل اعتماد العتبات رسمياً
    if score >= 2 and not (thresholds_approved(approval) and inds and all(s in VALIDATED for s in statuses.values())):
        score = 1
        reasons.append("الحد الأعلى متوسطة قبل اعتماد العتبات")
    return CONF[max(0, min(score, 2))], reasons


def valid_until(hz, hcfg, now, manual_validity, h=None):
    """نهاية صلاحية الإنذار. لا تتجاوز آخر يوم يغطيه التوقع، ولا صلاحية البلاغ الميداني نفسه."""
    t, h = hcfg.get("type"), h or {}
    if t == "monthly":   # يُراجَع مع بيانات الشهر التالي
        first_next = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
        return (first_next + timedelta(days=14)).date().isoformat() + "T23:59"
    if t == "manual":
        if h.get("report_until"):
            return h["report_until"] + "T23:59"
        days = max((manual_validity or {}).values() or [30])
        return (now + timedelta(days=days)).date().isoformat() + "T23:59"
    end = (now + timedelta(days=HORIZON_DAYS.get(hz, 7))).date().isoformat() + "T23:59"
    return min(end, str(h["forecast_until"])[:10] + "T23:59") if h.get("forecast_until") else end


def review_status(tasks, gid, hz, lvl):
    if lvl < 2:
        return "مراقبة داخلية: لا تحتاج تأكيداً"
    conf = [t for t in tasks if t.get("kind") == "confirm" and t["gov_id"] == gid and t["hazard_id"] == hz
            and t["level"] == lvl and t.get("closed") is None]
    if not conf:
        return "بانتظار فتح مهمة التأكيد"
    t = conf[-1]
    if t["status"] == "منفذ":
        return "مؤكد من لجنة التفعيل"
    if t["status"] == "متعذر":
        return "رفضته لجنة التفعيل"
    return "بانتظار تأكيد لجنة التفعيل" + (" (متأخر)" if t.get("overdue") else "")


def build(data, cfg, registry, tasks, store_dir=None):
    """يرجع قائمة الإنذارات النشطة، ويحفظ تاريخ بدء كل مستوى بين التشغيلات."""
    store = Path(store_dir or ROOT / "data")
    store.mkdir(parents=True, exist_ok=True)
    p = store / f"alerts_since{'_demo' if data.get('demo') else ''}.json"
    since = json.loads(p.read_text("utf-8")) if p.exists() else {}
    now = datetime.fromisoformat(data["generated"])
    ops = {k for k, h in cfg["hazards"].items() if h.get("operational", True) is not False}
    proto_status = (cfg.get("protocols") or {}).get("status", "")
    alerts, cur = [], {}
    # انقطاع بيانات مؤقت ليس زوال خطر: يُحفظ تاريخ البدء والمعرّف حتى تعود البيانات، بحد SINCE_KEEP_DAYS
    for r in data["results"]:
        for hz, h in (r.get("hazards") or {}).items():
            prev = since.get(f"{r['id']}|{hz}")
            if prev and h.get("level") is None and not h.get("context_only") and (cfg["hazards"].get(hz) or {}).get("type") != "manual":  # البلاغ اليدوي ينتهي بصلاحيته
                seen = prev.get("seen", data["generated"])
                if now - datetime.fromisoformat(seen) <= timedelta(days=SINCE_KEEP_DAYS):
                    cur[f"{r['id']}|{hz}"] = {**prev, "seen": seen}
    for r in data["results"]:
        for hz, h in (r.get("hazards") or {}).items():
            lvl = h.get("level") or 0
            if hz not in ops or lvl < 1:
                continue
            key = f"{r['id']}|{hz}"
            prev = since.get(key)
            start = prev["since"] if prev and prev["level"] == lvl else data["generated"]
            cur[key] = {"level": lvl, "since": start, "seen": data["generated"]}
            hcfg = cfg["hazards"][hz]
            conf, why = confidence(h, registry, hcfg.get("thresholds_approval"))
            nature = "seasonal" if h.get("forecast_raised") else hcfg.get("type")
            alerts.append({
                "id": f"IQAG-{r['id']}-{hz}-L{lvl}-{start[:10].replace('-', '')}",
                "gov_id": r["id"], "gov": r["name"], "hazard_id": hz, "hazard": hcfg["name"], "level": lvl,
                "since": start, "valid_until": valid_until(hz, hcfg, now, cfg.get("manual_validity_days"), h),
                "data_nature": NATURE.get(nature, nature or ""), "confidence": conf, "confidence_reasons": why,
                "domains": [DOMAINS.get(d, d) for d in hcfg.get("agricultural_domain", [])],
                "recommendation_status": ("توصية آلية أولية – غير معتمدة" if "غير معتمد" in proto_status or not proto_status
                                          else f"توصية من بروتوكول: {proto_status}"),
                "review": review_status(tasks, r["id"], hz, lvl),
                "approved_level": approved_level(tasks, r["id"], hz, lvl),      # ما فوقه إشارة آلية بانتظار اللجنة
                "rejected": review_status(tasks, r["id"], hz, lvl).startswith("رفضته"),
                "reason": h.get("reason", ""),
            })
    p.write_text(json.dumps(cur, ensure_ascii=False), "utf-8")
    alerts.sort(key=lambda a: (-a["level"], a["gov"]))
    return alerts

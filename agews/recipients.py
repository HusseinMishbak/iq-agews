"""سجل مستلمي الإنذار حسب الدور والمحافظة والخطر والقناة (المحور 3 من خطة التطوير). لا يرسل شيئاً.

- الملف inputs/recipients.csv محلي ومستثنى من Git، لأن فيه عناوين وأرقاماً. القالب inputs/recipients_template.csv.
- القنوات المسموح بها بقرار المالك (2026-12-14): email وtelegram وwhatsapp وsms. الإرسال الفعلي غير مبرمج هنا:
  يحتاج حساب كل قناة، وموافقة المالك على القائمة قبل أي رسالة لمستفيد حقيقي.
- المعاينة تكتب لكل مستلم نص رسالته بمعرّفه الوظيفي فقط، بلا عنوان ولا رقم.
- النوع الاجتماعي: أعداد مجمّعة اختيارية لمن تصلهم القناة (reach_women وreach_men)، بلا أي بيانات شخصية.
"""
import csv
import json
import re
from datetime import date
from pathlib import Path

from . import i18n, protocols

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "inputs" / "recipients.csv"
TEMPLATE = ROOT / "inputs" / "recipients_template.csv"
COLS = ["recipient_id", "role", "organization", "channel", "address", "lang", "governorates", "hazards",
        "min_level", "consent_date", "active", "reach_women", "reach_men"]
ROLES = ("decision", "technical", "extension", "association")
CHANNELS = ("email", "telegram", "whatsapp", "sms")
ADDRESS = {
    "email": re.compile(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\".]+"),
    "telegram": re.compile(r"@[A-Za-z][A-Za-z0-9_]{4,31}|-?\d{5,15}"),     # اسم قناة أو رقم محادثة
    "whatsapp": re.compile(r"\+\d{8,15}"),                                 # بصيغة E.164
    "sms": re.compile(r"\+\d{8,15}"),
}
SITE = "https://husseinmishbak.github.io/iq-agews/"
SMS_MAX = 201          # ثلاثة مقاطع عربية (UCS-2، 67 حرفاً للمقطع المتصل)


def _rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            if (r.get("recipient_id") or "").lstrip().startswith("#"):
                continue
            yield n, {k: (v or "").strip() for k, v in r.items() if k}


def _list(v):
    return [x.strip() for x in re.split(r"[;|،,]", v) if x.strip()]


def load(path=FILE, gids=None, hazards=None):
    """(المستلمون المقبولون، الأخطاء). السطر الخاطئ يُرفض بسببه ولا يُخمَّن."""
    cfg = ROOT / "config"
    gids = gids or {g["id"] for g in json.loads((cfg / "governorates.json").read_text("utf-8"))["governorates"]}
    hazards = hazards or set(json.loads((cfg / "hazards.json").read_text("utf-8"))["hazards"])
    out, errs, seen = [], [], set()
    if not Path(path).exists():
        return out, errs
    for n, r in _rows(path):
        bad = lambda m: errs.append(f"السطر {n}: {m}")
        rid = r.get("recipient_id", "")
        if not rid:
            bad("recipient_id فارغ"); continue
        if rid in seen:
            bad(f"{rid} مكرر"); continue
        if r.get("role") not in ROLES:
            bad(f"{rid}: role يجب أن يكون {'/'.join(ROLES)}"); continue
        ch = r.get("channel")
        if ch not in CHANNELS:
            bad(f"{rid}: channel يجب أن يكون {'/'.join(CHANNELS)}"); continue
        if not ADDRESS[ch].fullmatch(r.get("address", "")):
            bad(f"{rid}: العنوان لا يناسب القناة {ch}"); continue          # لا يُكتب العنوان في الخطأ
        if r.get("lang", "ar") not in ("ar", "en"):
            bad(f"{rid}: lang يجب أن يكون ar أو en"); continue
        gs, hs = _list(r.get("governorates", "")), _list(r.get("hazards", ""))
        if unknown := sorted(set(gs) - gids):
            bad(f"{rid}: محافظات غير معروفة {unknown}"); continue
        if unknown := sorted(set(hs) - hazards):
            bad(f"{rid}: مخاطر غير معروفة {unknown}"); continue
        if r.get("min_level", "2") not in ("1", "2", "3"):
            bad(f"{rid}: min_level يجب أن يكون 1 أو 2 أو 3"); continue
        try:
            consent = date.fromisoformat(r.get("consent_date", ""))
        except ValueError:
            bad(f"{rid}: consent_date مطلوب بصيغة YYYY-MM-DD (موافقة المستلم على الاستلام)"); continue
        reach = {}
        for k in ("reach_women", "reach_men"):
            v = r.get(k, "")
            if v and not v.isdigit():
                bad(f"{rid}: {k} عدد صحيح غير سالب أو فارغ"); break
            reach[k] = int(v) if v else None
        else:
            seen.add(rid)
            out.append({"id": rid, "role": r["role"], "organization": r.get("organization", ""), "channel": ch,
                        "address": r["address"], "lang": r.get("lang") or "ar", "governorates": gs, "hazards": hs,
                        "min_level": int(r.get("min_level") or 2), "consent_date": consent.isoformat(),
                        "active": r.get("active", "yes").lower() not in ("no", "false", "0", "لا"), **reach})
    return out, errs


def summary(recs):
    """أعداد مجمّعة بلا عناوين: حسب الدور والقناة، ومجموع من تصلهم القنوات من النساء والرجال حيث أُدخل."""
    act = [r for r in recs if r["active"]]
    tally = lambda key: {k: sum(1 for r in act if r[key] == k) for k in (ROLES if key == "role" else CHANNELS)}
    reach = lambda k: sum(r[k] for r in act if r[k] is not None)
    return {"active": len(act), "inactive": len(recs) - len(act), "by_role": tally("role"), "by_channel": tally("channel"),
            "reach_women": reach("reach_women"), "reach_men": reach("reach_men"),
            "reach_reported": sum(1 for r in act if r["reach_women"] is not None or r["reach_men"] is not None)}


def _items(data, cfg, rec):
    """ما يخص المستلم: (محافظة، خطر، مستوى، مؤكد) لكل خطر بلغ حده الأدنى في محافظاته."""
    tasks = data.get("action_tasks") or []
    out = []
    for r in data["results"]:
        if r.get("skipped") or (rec["governorates"] and r["id"] not in rec["governorates"]):
            continue
        for hz, z in (r.get("hazards") or {}).items():
            if (rec["hazards"] and hz not in rec["hazards"]) or z.get("context_only") or (z.get("level") or 0) < rec["min_level"]:
                continue
            lv = z["level"]
            ok = lv < 2 or protocols.approved_level(tasks, r["id"], hz, lv) >= lv
            out.append({"gov": r["name"], "hazard": cfg["hazards"][hz]["name"], "level": lv, "confirmed": ok})
    return sorted(out, key=lambda x: -x["level"])


def text(items, cfg, lang, channel):
    """نص الرسالة القصير. يقول دائماً إنه غير رسمي، ويذكر المستوى غير المؤكد من لجنة التفعيل."""
    T = (lambda s: s) if lang == "ar" else (lambda s: i18n.tx(s, "en"))
    lvl = lambda l: T(cfg["levels"][str(l)]["name"])
    if lang == "ar":
        head, unconf, more, none = "IQ-AgEWS (غير رسمي)", " (لم تؤكده لجنة التفعيل)", "و{n} غيرها", "لا مستوى يخصك اليوم."
    else:
        head, unconf, more, none = "IQ-AgEWS (unofficial)", " (not confirmed by the activation committee)", "and {n} more", "Nothing at your level today."
    url = SITE + ("" if lang == "ar" else "?lang=en")
    if not items:
        return f"{head}: {none} {url}"
    parts = [f"{T(x['gov'])} – {T(x['hazard'])}: {lvl(x['level'])}{'' if x['confirmed'] else unconf}" for x in items]
    if channel == "sms":
        msg = f"{head}: {parts[0]}" + (f" {more.format(n=len(parts) - 1)}" if len(parts) > 1 else "") + f" {url}"
        return msg[:SMS_MAX]
    return f"{head}\n" + "\n".join(parts) + f"\n{url}"


def preview(data, cfg, recs):
    """معاينة بلا عناوين: لكل مستلم نشط معرّفه وقناته ونص رسالته. بيانات الاختبار أو العرض لا تُعاين للإرسال."""
    if data.get("sandbox") or data.get("demo"):
        return {"refused": "بيانات اختبار أو عرض: لا تُجهَّز رسائل منها", "messages": []}
    msgs = []
    for rec in recs:
        if not rec["active"]:
            continue
        it = _items(data, cfg, rec)
        msgs.append({"recipient_id": rec["id"], "role": rec["role"], "channel": rec["channel"], "lang": rec["lang"],
                     "items": len(it), "text": text(it, cfg, rec["lang"], rec["channel"])})
    return {"generated": data.get("generated"), "messages": msgs, "summary": summary(recs)}

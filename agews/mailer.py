"""النشرة اليومية بالبريد: محتوى مختصر من اللوحة المبنية، وإرسال عبر SMTP مشفّر.

- الإعداد في ~/.iq-agews-mail.json خارج المستودع، لأن فيه كلمة مرور وعناوين. معطّل حتى يُضبط enabled على true.
- تُرسل كل يوم حتى بلا إنذارات، فغيابها يعني عطلاً لا سلامة. لوحة لم تُبنَ اليوم: الرسالة تقول ذلك ولا تعرض إنذاراتها.
- لا تُرسل بيانات بيئة الاختبار أو العرض أبداً.
- كل مستلم في رسالة مستقلة، فلا تظهر له عناوين غيره. السجل يحفظ بصمة العنوان لا العنوان.
- الشهادة تُفحص دائماً، ولا اتصال بلا تشفير.
"""
import hashlib
import html
import json
import os
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from . import i18n

CONFIG = Path.home() / ".iq-agews-mail.json"
TEMPLATE = {"enabled": False, "host": "smtp.example.org", "port": 587, "user": "", "password": "", "from": "",
            "recipients": [{"email": "", "lang": "ar", "governorates": []}]}
EMAIL = re.compile(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\".]+")
KEEP_LOG = 60
# اتجاه النص في HTML: في العربية تُعزل الأرقام والتواريخ والوحدات اتجاهاً من اليسار، وفي الإنجليزية يُعزل النص
# العربي (أسماء الأقضية وموضوعات البلاغات) من اليمين؛ وإلا قلبها المتصفح ("28-01-2027" و"dS/m 6.5").
LTR_RUN = re.compile(r"(?<![\w.])-?\d[\d.,:\-]*(?:[ T]\d[\d:]*)?(?:\s?(?:dS/m|μg/m³|m³/s|%))?(?:\s/\s\d+)?")
RTL_RUN = re.compile(r"[\u0600-\u06FF](?:[\u0600-\u06FF\s–\-]*[\u0600-\u06FF])?")


class MailError(Exception):
    pass


# ------------------------------------------------------------------ الإعداد

def init(path=None):
    """ينشئ قالباً يقرؤه صاحب الجهاز فقط. لا يكتب فوق ملف موجود."""
    path = Path(path or CONFIG)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(TEMPLATE, ensure_ascii=False, indent=2) + "\n")
    return path


def load(path=None):
    path = Path(path or CONFIG)
    if not path.exists():
        raise MailError(f"لا يوجد ملف إعداد: {path}. أنشئه بـ: python3 send_bulletin.py --init")
    if path.stat().st_mode & 0o077:
        raise MailError(f"ملف الإعداد يقرؤه غيرك. نفّذ: chmod 600 {path}")
    try:
        c = {**TEMPLATE, **json.loads(path.read_text("utf-8"))}
    except ValueError as e:
        raise MailError(f"ملف الإعداد ليس JSON صالحاً (سطر {getattr(e, 'lineno', '?')})") from None      # بلا محتوى الملف
    gids = {g["id"] for g in json.loads((i18n.DIR.parents[2] / "config" / "governorates.json").read_text("utf-8"))["governorates"]}
    if not c["host"] or c["host"] == TEMPLATE["host"] or not EMAIL.fullmatch(str(c["from"])):
        raise MailError("أكمل host وfrom في ملف الإعداد.")
    if c["port"] not in (465, 587):
        raise MailError("port يجب أن يكون 587 (STARTTLS) أو 465 (TLS).")
    if not c["recipients"]:
        raise MailError("لا مستلمين في ملف الإعداد.")
    for n, r in enumerate(c["recipients"], 1):
        if not EMAIL.fullmatch(str(r.get("email"))):
            raise MailError(f"عنوان المستلم رقم {n} غير صالح.")
        if r.get("lang", "ar") not in ("ar", "en"):
            raise MailError(f"لغة المستلم رقم {n}: ar أو en فقط.")
        if bad := set(r.get("governorates") or []) - gids:
            raise MailError(f"محافظات غير معروفة للمستلم رقم {n}: {sorted(bad)}")
    return c


def enabled(path=None):
    """الملف موجود والإرسال مفعّل. ملف تالف يُعد مفعّلاً، ليظهر الخطأ في التشغيل اليومي بدل أن يسكت."""
    path = Path(path or CONFIG)
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text("utf-8")).get("enabled") is True
    except (ValueError, OSError, AttributeError):
        return True


# ------------------------------------------------------------------ المحتوى

def _t(key, lang, **kw):
    s = i18n.load(lang)[key]
    for k, v in kw.items():
        s = s.replace("{" + k + "}", str(v))
    return s


def _num(v):
    return "—" if v is None else re.sub(r"\.0$", "", f"{float(v):.1f}")


def _first(*xs):
    """أول قيمة ليست None، مثل ?? في JavaScript."""
    return next((x for x in xs if x is not None), None)


def plain_reason(r, k, lang):
    """السبب بلغة غير المختص. مطابق لـplainReason في assets/app.js."""
    z = r["hazards"][k]
    i, lv = z.get("indicators") or {}, z["level"]
    met = {c["ind"] for e in z.get("evidence") or [] if e["level"] != "forecast" and e["level"] <= lv for c in e["conditions"] if c["met"]}
    t = lambda key, **kw: _t(key, lang, **kw)  # noqa: E731
    sep = t("sep.list")                      # الفاصل نفسه الذي تستخدمه الواجهة (SEP في i18n.js)
    if k == "drought":
        if z.get("forecast_raised"):
            return t("why.seasonal", p=int(i["seas3_pct_normal"] + 0.5))
        parts = [t(key) for key, inds in (("why.rain", {"spi1", "spi3"}), ("why.soil", {"sm_pct"}), ("why.river_low", {"q30_pct"}),
                                          ("why.reservoir", {"reservoir_pct"}), ("why.veg", {"vhi", "asi", "spei6"})) if met & inds]
        if not parts:
            return i18n.tx(z.get("reason", ""), lang)
        n = 0
        for h in reversed(z.get("history") or []):
            if (h.get("level") or 0) < 1:
                break
            n += 1
        return sep.join(parts + ([t("why.months", n=n)] if n >= 3 else [])) + "."
    if k == "heat":
        return t("why.heat", t=_num(i.get("tmax_fc_max")), n=i.get("heat_run_p90"))
    if k == "frost":
        return t("why.frost_spring", t=_num(i.get("tmin_fc_min_spring"))) if "tmin_fc_min_spring" in met else t("why.frost_winter", t=_num(i.get("tmin_fc_min")))
    if k == "livestock_heat":
        return t("why.livestock")
    if k == "fire":
        return t("why.fire", n=_first(i.get("fire_count_72h"), "—"), f=_num(i.get("fire_frp_72h")))
    if k == "dust":
        return t("why.dust2" if lv >= 2 else "why.dust1")
    if k == "flood":
        return t(f"why.flood{min(lv, 3)}", r=i18n.tx((r.get("water") or {}).get("river") or "", lang))
    m = (r.get("manual") or {}).get({"salinity": "ec_dsm", "pests": "pest_level", "animal_disease": "animal_disease_level"}.get(k)) or {}
    district = m.get("district_en") if lang != "ar" and m.get("district_en") else i18n.tx(m.get("district"), lang)
    place = t("why.place", d=district) if m.get("district") else ""
    if k == "salinity":
        return t("why.salinity", v=_num(_first(m.get("value"), i.get("ec_dsm"))), place=place)
    st = {"confirmed": "why.st_confirmed", "reported": "why.st_reported", "suspected": "why.st_suspected"}.get(m.get("report_status"), "why.st_none")
    subject = i18n.tx(m["subject"], lang) if m.get("subject") else t("why.unnamed", v=_first(m.get("value"), lv))
    return t("why.report", subject=subject, place=place, status=t(st))


def _bidi(escaped, lang):
    """يعزل المقاطع ذات الاتجاه المعاكس داخل نص HTML مهروب سلفاً."""
    if lang == "ar":
        return LTR_RUN.sub(lambda m: f'<span dir="ltr">{m[0]}</span>', escaped)
    return RTL_RUN.sub(lambda m: f'<span dir="rtl">{m[0]}</span>', escaped)


def _first_action(D, a):
    tasks = [x for x in D.get("action_tasks") or [] if not x.get("closed") and x["gov_id"] == a["gov_id"] and x["hazard_id"] == a["hazard_id"]
             and x["level"] == a["level"] and x.get("kind") == "action" and x["status"] in ("مفتوح", "جارٍ")]
    return min(tasks, key=lambda x: x["due"])["action"] if tasks else None


def content(payload, lang="ar", governorates=None, now=None):
    """(العنوان، أسطر النص، HTML). payload هو site/data.json."""
    D, cfg, now = payload["data"], payload["cfg"], now or datetime.now()
    t, tx = (lambda key, **kw: _t(key, lang, **kw)), (lambda s: i18n.tx(s, lang))
    gen = D["generated"]
    blocks = []                         # (نوع، نص أو صفوف)
    stale = gen[:10] != now.date().isoformat()
    rs = {r["id"]: r for r in D["results"] if not r.get("skipped") and (not governorates or r["id"] in governorates)}
    if stale:
        subject = t("mail.subject_stale", date=now.date().isoformat())
        blocks.append(("warn", t("mail.stale", date=gen.replace("T", " "))))
    else:
        al = sorted((a for a in D.get("alerts") or [] if a["gov_id"] in rs), key=lambda a: -a["level"])
        counts = [(tx(cfg["levels"][str(k)]["name"]), sum(a["level"] == k for a in al)) for k in (3, 2, 1)]
        summary = " · ".join(f"{name} {n}" for name, n in counts if n) or t("mail.none_short")
        subject = t("mail.subject", date=gen[:10], summary=summary)
        blocks.append(("h", t("mail.active", n=len(al))))
        if not al:
            blocks.append(("p", t("mail.none")))
        for a in al:
            blocks.append(("alert", {"level": a["level"], "name": tx(cfg["levels"][str(a["level"])]["name"]), "color": cfg["levels"][str(a["level"])]["color"],
                                     "title": f"{tx(a['gov'])} – {tx(a['hazard'])}", "why": plain_reason(rs[a["gov_id"]], a["hazard_id"], lang),
                                     "action": tx(_first_action(D, a) or "") or None, "until": a["valid_until"][:10],
                                     "confidence": tx(a["confidence"]), "review": tx(a["review"])}))
        # اسم الخطر الحالي من الإعداد حين يحمل السجل معرّفه (السجلات القديمة تحمل الاسم وقت التسجيل فقط)
        name = lambda x: cfg["hazards"].get(x.get("hazard_id"), {}).get("name") or x["hazard"]  # noqa: E731
        live, names = {(a["gov"], a["hazard"]) for a in al}, {r["name"] for r in rs.values()}
        since = (datetime.fromisoformat(gen) - timedelta(days=1)).isoformat()
        ended = dict.fromkeys((x["gov"], name(x)) for x in D.get("alerts_log") or []
                              if x["to"] == 0 and x["time"] >= since and x["gov"] in names and (x["gov"], name(x)) not in live)
        if ended:
            blocks += [("h", t("mail.ended")), ("ul", [f"{tx(g)} – {tx(h)}" for g, h in ended])]
        blank = {}
        for r in rs.values():
            for k, z in r["hazards"].items():
                if z.get("level") is None and not z.get("context_only") and k in payload["order"]:
                    blank[k] = blank.get(k, 0) + 1
        if blank:
            blocks += [("h", t("mail.blank")), ("ul", [f"{tx(cfg['hazards'][k]['name'])}: {n} / {len(rs)}" for k, n in blank.items()])]
        modes = [f.get("mode") for r in rs.values() for f in (r.get("data_status") or {}).values()]
        if old := modes.count("cache_fallback"):
            blocks.append(("warn", t("mail.fallback", n=old, total=len(modes))))
    foot = [t("mail.trial"), t("page.unofficial"), t("mail.generated", date=gen.replace("T", " "))]
    foot = [x for x in foot if x]
    text = [t("mail.title"), ""]
    h = []

    def e(x):
        return _bidi(html.escape(x), lang)
    for kind, v in blocks:
        if kind == "alert":
            text += [f"[{v['name']}] {v['title']}", f"  {v['why']}"]
            rows = [(t("mail.action"), v["action"])] if v["action"] else []
            rows += [(t("mail.until"), v["until"]), (t("mail.confidence"), v["confidence"]), (t("mail.review"), v["review"])]
            text += [f"  {k}: {x}" for k, x in rows] + [""]
            h.append(f'<div style="border:1px solid #ccd;border-inline-start:6px solid {html.escape(v["color"])};border-radius:6px;padding:10px 14px;margin:10px 0">'
                     f'<b>{e(v["title"])}</b> <span style="white-space:nowrap">[{e(v["name"])}]</span><p style="margin:6px 0">{e(v["why"])}</p>'
                     + "".join(f'<div style="font-size:14px;color:#444">{e(k)}: {e(x)}</div>' for k, x in rows) + "</div>")
        elif kind == "ul":
            text += [f"- {x}" for x in v] + [""]
            h.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in v) + "</ul>")
        else:
            text += [v, ""] if kind != "h" else [v]
            h.append({"h": '<h2 style="font-size:17px;color:#1b3a5c;margin:22px 0 6px">{}</h2>', "p": "<p>{}</p>",
                      "warn": '<p style="background:#fff4e5;padding:10px 12px;border-radius:6px">{}</p>'}[kind].format(e(v)))
    text += ["--", *foot]
    rtl = "rtl" if lang == "ar" else "ltr"
    doc = (f'<!doctype html><html lang="{lang}" dir="{rtl}"><head><meta charset="utf-8"><title>{html.escape(subject)}</title></head>'
           f'<body dir="{rtl}" style="font-family:Tahoma,Arial,sans-serif;font-size:16px;line-height:1.6;color:#222;max-width:640px;margin:0 auto;padding:16px">'
           f'<h1 style="font-size:20px;color:#1b3a5c">{e(t("mail.title"))}</h1>{"".join(h)}<hr>'
           + "".join(f'<p style="font-size:13px;color:#555;margin:4px 0">{e(x)}</p>' for x in foot) + "</body></html>")
    return subject, "\n".join(text) + "\n", doc


# ------------------------------------------------------------------ الإرسال

def _connect(c, context=None):
    ctx = context or ssl.create_default_context()
    if c["port"] == 465:
        s = smtplib.SMTP_SSL(c["host"], c["port"], timeout=60, context=ctx)
    else:
        s = smtplib.SMTP(c["host"], c["port"], timeout=60)
        try:
            s.starttls(context=ctx)         # خادم بلا STARTTLS يرفع خطأ، فلا تُرسل كلمة المرور مكشوفة
        except Exception:
            s.close()
            raise
    try:
        if c["user"]:
            s.login(c["user"], c["password"])
    except Exception:
        s.close()
        raise
    return s


def _mark(email):
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]


def send(payload, c, log_path, now=None, connect=_connect, only=None, log=print):
    """يعيد {sent, failed, skipped}. من استلم نشرة اليوم لا يستلمها ثانية. only: رسالة تجربة لعنوان واحد، لا تُسجَّل."""
    D, now = payload["data"], now or datetime.now()
    if D.get("demo") or D.get("sandbox"):
        raise MailError("بيانات اختبار أو عرض: لا تُرسل.")
    log_path, day = Path(log_path), now.date().isoformat()
    book = json.loads(log_path.read_text("utf-8")) if log_path.exists() else {}
    done = set(book.get(day, []))
    people = [{"email": only}] if only else c["recipients"]
    todo = [r for r in people if only or _mark(r["email"]) not in done]
    res = {"sent": 0, "failed": 0, "skipped": len(people) - len(todo)}
    if not todo:
        return res
    server = connect(c)
    try:
        for r in todo:
            lang = r.get("lang", "ar")
            subject, text, doc = content(payload, lang, r.get("governorates"), now)
            m = EmailMessage()
            m["Subject"], m["From"], m["To"] = subject, c["from"], r["email"]
            m["Date"], m["Message-ID"], m["Auto-Submitted"] = formatdate(localtime=True), make_msgid(domain=c["from"].split("@")[1]), "auto-generated"
            m.set_content(text)
            m.add_alternative(doc, subtype="html")
            try:
                server.send_message(m)
            except (smtplib.SMTPException, OSError) as e:
                res["failed"] += 1
                log(f"  فشل الإرسال إلى {_mark(r['email'])}: {type(e).__name__}")      # بلا العنوان
                continue
            res["sent"] += 1
            if not only:                    # يُكتب بعد كل رسالة: انقطاع في المنتصف لا يكرر ما أُرسل
                done.add(_mark(r["email"]))
                book[day] = sorted(done)
                tmp = log_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(dict(sorted(book.items())[-KEEP_LOG:]), indent=1), "utf-8")
                tmp.replace(log_path)
    finally:
        try:
            server.quit()
        except (smtplib.SMTPException, OSError):
            pass
    return res

"""بناء مخرجات المنظومة: لوحة HTML، ونشرة قابلة للطباعة، وتنبيهات CAP 1.2."""
import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from . import alerts as AL
from . import cropmask, i18n
from . import extension, kpi, outlook, protocols, research

ASSETS = Path(__file__).resolve().parent / "assets"
HAZ_ORDER = ["drought", "heat", "frost", "livestock_heat", "dust", "flood", "salinity", "pests", "animal_disease", "health"]
CAP_CATEGORY = {"drought": "Env", "heat": "Met", "frost": "Met", "livestock_heat": "Met", "dust": "Met", "flood": "Met",
                "salinity": "Env", "pests": "Env", "animal_disease": "Health", "health": "Health"}

CAP_SENDER = "iq-agews-prototype"


def hazard_order(cfg):
    """ترتيب العرض للمخاطر التشغيلية فقط؛ المخاطر المؤرشفة (operational=false) لا تظهر في اللوحة ولا CAP."""
    return [k for k in HAZ_ORDER if k in cfg["hazards"] and cfg["hazards"][k].get("operational", True) is not False]


def reason_text(h, cfg):
    """جملة مختصرة تشرح سبب المستوى من الأدلة المتحققة."""
    parts = []
    lvl = h.get("level") or 0
    for e in h.get("evidence", []):
        # نذكر شروط المستوى الحالي فقط (أو المحفز الاستشرافي إن كان هو سبب الرفع)
        if e.get("met") and ((e["level"] == "forecast" and h.get("forecast_raised")) or e["level"] == lvl):
            for c in e["conditions"]:
                if c.get("met"):
                    parts.append(f"{c['label']} = {c['value']} ({c['rule']})")
    return "؛ ".join(dict.fromkeys(parts))


def add_english(xml):
    """كتلة <info> ثانية بالإنجليزية (CAP 1.2 يسمح بتعددها): الحقول نفسها، والنصوص وحدها تُترجم."""
    info = re.search(r"  <info>.*?</info>\n", xml, re.S)[0]

    def text(m):
        s = unescape(m[2])
        if m[1] == "headline":                       # "المستوى: الخطر – المحافظة"
            lvl, rest = s.split(": ", 1)
            hz, gov = rest.rsplit(" – ", 1)
            s = f"{i18n.tx(lvl)}: {i18n.tx(hz)} – {i18n.tx(gov)}"
        elif m[1] == "instruction":
            s = " | ".join(i18n.tx(x) for x in s.split(" | "))
        else:
            s = i18n.tx(s)
        return f"<{m[1]}>{escape(s)}</{m[1]}>"
    en = info.replace("<language>ar</language>", "<language>en</language>")
    en = re.sub(r"<(event|headline|description|instruction|value|areaDesc)>(.*?)</\1>", text, en, flags=re.S)
    return xml.replace(info, info + en)


BAGHDAD = timezone(timedelta(hours=3))


def _stamp(s):
    """وقت محلي للجهاز إلى توقيت بغداد. نهاية اليوم (T23:59) تاريخ عراقي أصلاً، فلا تُحوَّل."""
    if s.endswith("T23:59"):
        return f"{s}:00+03:00"
    return datetime.fromisoformat(s).astimezone(BAGHDAD).isoformat(timespec="seconds")


def cap_area(gov):
    """حدود المحافظة (خط العرض أولاً كما في CAP)، أو نقطة المركز بلا نصف قطر إن غابت الحدود."""
    rings = [p[0] for p in cropmask.load_boundaries().get(gov["id"], [])]
    if not rings:
        return f"\n      <circle>{gov['lat']},{gov['lon']} 0</circle>"
    return "".join(f"\n      <polygon>{' '.join(f'{y:.4f},{x:.4f}' for x, y in r)}</polygon>" for r in rings)


def cap_info(cfg, r, hz, h, lvl, a, tasks):
    """كتلة <info> للمستوى الموافق عليه."""
    hname, lv = cfg["hazards"][hz]["name"], cfg["levels"][str(lvl)]
    params = "".join(f"\n    <parameter><valueName>{n}</valueName><value>{escape(str(v))}</value></parameter>"
                     for n, v in (("confidence", a.get("confidence")), ("confidence_reasons", "؛ ".join(a.get("confidence_reasons", []))),
                                  ("data_nature", a.get("data_nature")), ("review_status", AL.review_status(tasks, r["id"], hz, lvl)),
                                  ("recommendation_status", a.get("recommendation_status")),
                                  ("agricultural_domains", "، ".join(a.get("domains", [])))) if v)
    # مهل الإجراءات كلها بالساعات والأيام: Future في CAP ("إجراء في المستقبل القريب")، لا Immediate ولا Expected (خلال ساعة)
    return f"""  <info>
    <language>ar</language>
    <category>{CAP_CATEGORY[hz]}</category>
    <event>{escape(hname)}</event>
    <urgency>Future</urgency>
    <severity>{lv['cap_severity']}</severity>
    <certainty>{AL.CAP_CERTAINTY.get(a.get("confidence"), "Possible")}</certainty>
    <effective>{_stamp(a.get("since") or a["valid_until"])}</effective>
    <expires>{_stamp(a["valid_until"])}</expires>
    <headline>{escape(f"{lv['name']}: {hname} – {r['name']}")}</headline>
    <description>{escape(reason_text({**h, "level": lvl}, cfg))}</description>
    <instruction>{escape(protocols.instruction_text(cfg, hz, lvl))}</instruction>{params}
    <area>
      <areaDesc>{escape(r['name'])}</areaDesc>{cap_area(r)}
    </area>
  </info>
"""


def cap_message(ident, sent, kind, refs, info, note=""):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>{ident}</identifier>
  <sender>{CAP_SENDER}</sender>
  <sent>{sent}</sent>
  <status>Test</status>
  <msgType>{kind}</msgType>
  <scope>Restricted</scope>
  <restriction>نموذج أولي للاختبار – ليس تنبيهاً رسمياً / Prototype for testing – not an official alert</restriction>
{f"  <note>{escape(note)}</note>{chr(10)}" if note else ""}{f"  <references>{' '.join(refs)}</references>{chr(10)}" if refs else ""}{info}</alert>
"""
    return add_english(xml) if i18n.ready("en") else xml


def build_cap(data, cfg, out, tasks=(), store_dir=None):
    """رسائل CAP لما وافقت عليه لجنة التفعيل وحده. الإشارة الآلية لا تُنتج ملفاً.

    دورة الرسالة محفوظة في data/cap_state.json: Alert أول مرة، ثم Update عند تغيّر المحتوى، ثم Cancel عند الرفض
    أو زوال الخطر. لكل رسالة معرّف لا يتكرر، وتشير إلى ما سبقها. ما لم يتغير يُعاد نصه كما أُرسل.
    انقطاع البيانات لا يلغي الرسالة: تبقى حتى تنتهي صلاحيتها."""
    cap_dir = out / "cap"
    if cap_dir.exists():
        shutil.rmtree(cap_dir)
    cap_dir.mkdir(parents=True)
    store = Path(store_dir) if store_dir else Path(__file__).resolve().parent.parent / "data"
    state_p = store / f"cap_state{'_demo' if data.get('demo') else ''}.json"
    state = json.loads(state_p.read_text("utf-8")) if state_p.exists() else {"n": 0, "active": {}}
    sent = _stamp(data.get("generated") or datetime.now().isoformat())
    rec = {(a["gov_id"], a["hazard_id"]): a for a in data.get("alerts", [])}
    active = state["active"]

    def send(key, kind, info, expires, note=""):
        state["n"] += 1
        old = active.get(key) or {"refs": []}
        ident = f"IQAG-{key.replace('|', '-')}-{re.sub('[^0-9]', '', sent[:16])}-{state['n']}"
        active[key] = {"id": ident, "kind": kind, "info": info, "expires": expires, "refs": old["refs"] + [f"{CAP_SENDER},{ident},{sent}"],
                       "xml": cap_message(ident, sent, kind, old["refs"], info, note)}

    current, standing = {}, set()
    for r in data["results"]:
        for hz, h in r.get("hazards", {}).items():
            current[f"{r['id']}|{hz}"] = h
            a = rec.get((r["id"], hz))
            lvl = protocols.approved_level(tasks, r["id"], hz, h.get("level") or 0)
            if lvl < 2 or not a or hz not in hazard_order(cfg):
                continue
            key, prev = f"{r['id']}|{hz}", active.get(f"{r['id']}|{hz}")
            if prev and prev["kind"] == "Cancel":          # دورة جديدة بعد إلغاء
                del active[key]
                prev = None
            info = cap_info(cfg, r, hz, h, lvl, a, tasks)
            if not prev or prev["info"] != info:
                send(key, "Update" if prev else "Alert", info, _stamp(a["valid_until"]))
            standing.add(key)
    for key, m in list(active.items()):
        h = current.get(key)
        if datetime.fromisoformat(m["expires"]) <= datetime.fromisoformat(sent):
            del active[key]                                # انتهت صلاحيته: لا حاجة إلى إلغاء
        elif h is not None and key not in standing and m["kind"] != "Cancel":      # محافظة خارج التشغيل: تبقى رسالتها
            gid, hz = key.split("|", 1)
            outage = h.get("level") is None and not h.get("context_only") and (cfg["hazards"].get(hz) or {}).get("type") != "manual"
            rejected = (h.get("level") or 0) >= 2 or (outage and protocols.approved_level(tasks, gid, hz, 3) < 2)
            if rejected or not outage:
                bare = re.sub(r"\n    <(instruction|parameter)>.*?</\1>", "", m["info"], flags=re.S)    # الإلغاء لا يحمل تعليمات تنفيذ
                send(key, "Cancel", bare, m["expires"], "سُحبت موافقة لجنة التفعيل / Committee approval withdrawn" if rejected else
                     "لم يعد المستوى قائماً. الإلغاء لا يعني السلامة / The level no longer holds. Cancellation does not mean safety")
    store.mkdir(parents=True, exist_ok=True)
    state_p.write_text(json.dumps(state, ensure_ascii=False), "utf-8")
    files = []
    for m in active.values():
        (cap_dir / f"{m['id']}.xml").write_text(m["xml"], "utf-8")
        files.append(f"{m['id']}.xml")
    return files


def update_alert_log(data, cfg, keep=500, store_dir=None):
    """سجل تشغيلي: يقارن المستويات الحالية بالتشغيل السابق ويسجّل كل تغيير
    (جديد، تصاعد، تراجع، انتهاء). وضع العرض --demo يُسجَّل في ملف منفصل حتى لا يختلط بالحقيقي."""
    base = Path(store_dir) if store_dir else Path(__file__).resolve().parent.parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    suffix = "_demo" if data.get("demo") else ""
    state_p, log_p = base / f"alerts_state{suffix}.json", base / f"alerts_log{suffix}.json"
    prev = json.loads(state_p.read_text("utf-8")) if state_p.exists() else {}
    log = json.loads(log_p.read_text("utf-8")) if log_p.exists() else []
    now = data["generated"]
    cur = {}
    for r in data["results"]:
        for hz, h in r.get("hazards", {}).items():
            if h.get("level"):
                cur[f"{r['id']}|{hz}"] = {"level": h["level"], "gov": r["name"], "hazard": cfg["hazards"][hz]["name"],
                                          "reason": h.get("reason", "")}
            elif h.get("level") is None and not h.get("context_only") and cfg["hazards"].get(hz, {}).get("type") != "manual" and f"{r['id']}|{hz}" in prev:
                cur[f"{r['id']}|{hz}"] = prev[f"{r['id']}|{hz}"]   # انقطاع بيانات، لا انتهاء خطر
    for key in sorted(set(prev) | set(cur)):
        a, b = prev.get(key), cur.get(key)
        la, lb = (a or {}).get("level", 0), (b or {}).get("level", 0)
        if la == lb:
            continue
        kind = "جديد" if not la else ("انتهى" if not lb else ("تصاعد" if lb > la else "تراجع"))
        info = b or a
        # hazard_id ثابت؛ الاسم المعروض قد يتغير لاحقاً في الإعداد، فيُعرض الاسم الحالي حين يتوفر المعرّف
        log.append({"time": now, "gov": info["gov"], "hazard": info["hazard"], "hazard_id": key.split("|", 1)[1],
                    "from": la, "to": lb, "change": kind,
                    "reason": (b or {}).get("reason", "")})
    log = log[-keep:]
    state_p.write_text(json.dumps(cur, ensure_ascii=False), "utf-8")
    log_p.write_text(json.dumps(log, ensure_ascii=False, indent=1), "utf-8")
    return log[::-1]


def build(data, cfg, gcfg, out, status_paths=(), store_dir=None, approvers=frozenset()):
    """store_dir: مجلد حالة التشغيل (سجل الإنذارات والمهام). الافتراضي data/؛ الاختبارات تمرر مجلداً مؤقتاً."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for r in data["results"]:
        for hz, h in r.get("hazards", {}).items():
            if h.get("level") is not None:
                h["reason"] = reason_text(h, cfg)
    data["alerts_log"] = update_alert_log(data, cfg, store_dir=store_dir)
    tasks = []
    if "protocols" in cfg:
        tasks, k, issues = protocols.update(data, cfg, status_paths, store_dir=store_dir, approvers=approvers)
        # اللوحة تعرض المهام القائمة وآخر 200 مهمة مغلقة فقط
        data["action_tasks"] = [t for t in tasks if t["closed"] is None] + [t for t in tasks if t["closed"]][-200:]
        data["action_kpis"], data["action_issues"] = k, issues
    reg_p = Path(__file__).resolve().parent.parent / "config" / "indicator_registry.json"
    reg_full = json.loads(reg_p.read_text("utf-8")) if reg_p.exists() else {}
    registry = reg_full.get("indicators", {})
    data["alerts"] = AL.build(data, cfg, registry, tasks, store_dir)
    data["cap_files"] = build_cap(data, cfg, out, tasks, store_dir)
    payload = {"data": data, "cfg": cfg, "zones": gcfg["zones"], "order": hazard_order(cfg),
               "source_registry": data.get("source_registry", {}), "indicator_registry": reg_full,
               "confidence": json.loads(conf_p.read_text("utf-8"))["hazards"] if (conf_p := reg_p.parent / "hazard_confidence.json").exists() else {},
               # ملفات الترجمة المركزية؛ لغة ناقصة (_complete=false) تبقى غير مفعّلة في الواجهة
               "i18n": {f.stem: json.loads(f.read_text("utf-8")) for f in sorted((ASSETS / "i18n").glob("*.json"))}}
    # النشرة الشهرية غير الرسمية: أعداد يُعدّها إنسان (config/outlook)، والعدد الذي فيه خطأ لا يُنشر ويُذكر سببه
    issues, bad = outlook.load()
    # مؤشرات أداء المنظومة وسجل التفعيلات (المحور 10): من التشغيلات السابقة ومهام هذا البناء
    payload["kpi"] = kpi.build(data)
    # مدخل المرشد الزراعي (المحور 4): السبب بلغة غير المختص ورسالة جاهزة لكل خطر بلغ "مراقبة"
    payload["extension"] = extension.build(data, cfg)
    payload["outlook"] = {"issues": issues, "errors": bad}
    # بصمة فيلم الواجهة: تدخل رابطه (?v=) فيجلب المتصفح النسخة الجديدة متى تغيّر الملف
    film = ASSETS / "media" / "hero-film.mp4"
    payload["media_v"] = hashlib.sha256(film.read_bytes()).hexdigest()[:12] if film.exists() else ""
    src_p = reg_p.parent / "source_registry.json"
    payload["research"] = research.build(out, data, reg_full, json.loads(src_p.read_text("utf-8")), cfg)
    payload["data"] = {**data, "results": [{k: v for k, v in r.items() if k != "monthly_series"} for r in data["results"]]}
    (out / "data.js").write_text("window.AGEWS = " + json.dumps(payload, ensure_ascii=False, default=str) + ";\n", "utf-8")
    (out / "data.json").write_text(json.dumps(payload, ensure_ascii=False, default=str, indent=1), "utf-8")
    # نسخ الواجهة مع رقم إصدار في روابط الملفات حتى لا يعرض المتصفح نسخة قديمة مخزنة
    stamp = data["generated"].replace(":", "").replace("-", "")
    for name in ("index.html", "bulletin.html", "bulletin.js", "research.html", "research.js", "services.html", "services.js", "protocols.html", "protocols.js", "outlook.html", "outlook.js", "kpi.html", "kpi.js", "extension.html", "extension.js", "i18n.js", "app.js", "style.css"):
        text = (ASSETS / name).read_text("utf-8")
        if name.endswith(".html"):
            for ref in ("style.css", "data.js", "boundaries.js", "app.js", "bulletin.js", "research.js", "services.js", "protocols.js", "outlook.js", "kpi.js", "extension.js", "i18n.js"):
                text = text.replace(f'"{ref}"', f'"{ref}?v={stamp}"')
        (out / name).write_text(text, "utf-8")
    shutil.copytree(ASSETS / "media", out / "media", dirs_exist_ok=True)
    # خط الواجهة العربي (IBM Plex Sans Arabic، رخصة OFL) يُخدم من الموقع نفسه: لا خدمة خطوط خارجية
    shutil.copytree(ASSETS / "fonts", out / "fonts", dirs_exist_ok=True)
    shutil.copytree(ASSETS / "knowledge", out / "knowledge", dirs_exist_ok=True)  # مركز المعرفة والأدلة والأدوات
    # حزمة تنزيل موحدة لقوالب الـToolkit تُبنى من ملفات CSV الحالية.
    template_files = sorted((out / "knowledge").glob("*.csv"))
    if template_files:
        with zipfile.ZipFile(out / "knowledge" / "toolkit-templates.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for template in template_files:
                bundle.write(template, arcname=template.name)
    root = Path(__file__).resolve().parent.parent
    bnd = root / "data" / "external" / "boundaries.geojson"  # حدود رسمية محلية إن وُجدت
    if not bnd.exists():
        bnd = root / "config" / "boundaries" / "irq_adm1.geojson"  # geoBoundaries (CC0)
    if bnd.exists():
        (out / "boundaries.js").write_text("window.AGEWS_BOUNDARIES = " + bnd.read_text("utf-8") + ";\n", "utf-8")
    else:
        (out / "boundaries.js").write_text("window.AGEWS_BOUNDARIES = null;\n", "utf-8")
    inputs_dir = Path(__file__).resolve().parent.parent / "inputs"
    for template_name in (
        "observations_template.csv",
        "reporters_template.csv",
        "station_registry_template.csv",
        "station_observations_template.csv",
        "action_status_template.csv",
    ):
        tmpl = inputs_dir / template_name
        if tmpl.exists():
            shutil.copy(tmpl, out / template_name)

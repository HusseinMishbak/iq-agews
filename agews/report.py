"""بناء مخرجات المنظومة: لوحة HTML، ونشرة قابلة للطباعة، وتنبيهات CAP 1.2."""
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from . import alerts as AL
from . import i18n
from . import protocols

ASSETS = Path(__file__).resolve().parent / "assets"
HAZ_ORDER = ["drought", "heat", "frost", "livestock_heat", "dust", "flood", "salinity", "pests", "animal_disease", "health"]
CAP_CATEGORY = {"drought": "Env", "heat": "Met", "frost": "Met", "livestock_heat": "Met", "dust": "Met", "flood": "Met",
                "salinity": "Env", "pests": "Env", "animal_disease": "Health", "health": "Health"}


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


def build_cap(data, cfg, out):
    cap_dir = out / "cap"
    if cap_dir.exists():
        shutil.rmtree(cap_dir)
    cap_dir.mkdir(parents=True)
    sent = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    tz = datetime.now(timezone.utc).astimezone().strftime("%z")
    tz = tz[:3] + ":" + tz[3:]
    rec = {(a["gov_id"], a["hazard_id"]): a for a in data.get("alerts", [])}
    files = []
    for r in data["results"]:
        for hz, h in r.get("hazards", {}).items():
            lvl = h.get("level")
            if lvl is None or lvl < 2 or hz not in hazard_order(cfg):
                continue
            hname = cfg["hazards"][hz]["name"]
            lname = cfg["levels"][str(lvl)]["name"]
            a = rec.get((r["id"], hz), {})
            ident = a.get("id") or f"IQ-AgEWS-{r['id']}-{hz}-{data['today']}"
            certainty = AL.CAP_CERTAINTY.get(a.get("confidence"), "Possible")
            expires = f"\n    <expires>{a['valid_until']}:00{tz}</expires>" if a.get("valid_until") else ""
            params = "".join(f"\n    <parameter><valueName>{n}</valueName><value>{escape(str(v))}</value></parameter>"
                             for n, v in (("confidence", a.get("confidence")), ("confidence_reasons", "؛ ".join(a.get("confidence_reasons", []))),
                                          ("data_nature", a.get("data_nature")), ("review_status", a.get("review")),
                                          ("recommendation_status", a.get("recommendation_status")),
                                          ("agricultural_domains", "، ".join(a.get("domains", [])))) if v)
            actions = protocols.instruction_text(cfg, hz, lvl)
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>{ident}</identifier>
  <sender>iq-agews-prototype</sender>
  <sent>{sent}</sent>
  <status>Test</status>
  <msgType>Alert</msgType>
  <scope>Restricted</scope>
  <restriction>نموذج أولي للاختبار – ليس تنبيهاً رسمياً / Prototype for testing – not an official alert</restriction>
  <info>
    <language>ar</language>
    <category>{CAP_CATEGORY[hz]}</category>
    <event>{escape(hname)}</event>
    <urgency>{'Immediate' if cfg['hazards'][hz]['type'] == 'forecast' else 'Expected'}</urgency>
    <severity>{cfg['levels'][str(lvl)]['cap_severity']}</severity>
    <certainty>{certainty}</certainty>{expires}
    <headline>{escape(f"{lname}: {hname} – {r['name']}")}</headline>
    <description>{escape(reason_text(h, cfg))}</description>
    <instruction>{escape(actions)}</instruction>{params}
    <area>
      <areaDesc>{escape(r['name'])}</areaDesc>
      <circle>{r['lat']},{r['lon']} 40</circle>
    </area>
  </info>
</alert>
"""
            if i18n.ready("en"):
                xml = add_english(xml)
            fn = f"{ident}.xml"
            (cap_dir / fn).write_text(xml, "utf-8")
            files.append(fn)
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
            elif h.get("level") is None and cfg["hazards"].get(hz, {}).get("type") != "manual" and f"{r['id']}|{hz}" in prev:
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


def build(data, cfg, gcfg, out, status_paths=(), store_dir=None):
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
        tasks, k, issues = protocols.update(data, cfg, status_paths, store_dir=store_dir)
        # اللوحة تعرض المهام القائمة وآخر 200 مهمة مغلقة فقط
        data["action_tasks"] = [t for t in tasks if t["closed"] is None] + [t for t in tasks if t["closed"]][-200:]
        data["action_kpis"], data["action_issues"] = k, issues
    reg_p = Path(__file__).resolve().parent.parent / "config" / "indicator_registry.json"
    reg_full = json.loads(reg_p.read_text("utf-8")) if reg_p.exists() else {}
    registry = reg_full.get("indicators", {})
    data["alerts"] = AL.build(data, cfg, registry, tasks, store_dir)
    data["cap_files"] = build_cap(data, cfg, out)
    payload = {"data": data, "cfg": cfg, "zones": gcfg["zones"], "order": hazard_order(cfg),
               "source_registry": data.get("source_registry", {}), "indicator_registry": reg_full,
               # ملفات الترجمة المركزية؛ لغة ناقصة (_complete=false) تبقى غير مفعّلة في الواجهة
               "i18n": {f.stem: json.loads(f.read_text("utf-8")) for f in sorted((ASSETS / "i18n").glob("*.json"))}}
    (out / "data.js").write_text("window.AGEWS = " + json.dumps(payload, ensure_ascii=False, default=str) + ";\n", "utf-8")
    (out / "data.json").write_text(json.dumps(payload, ensure_ascii=False, default=str, indent=1), "utf-8")
    # نسخ الواجهة مع رقم إصدار في روابط الملفات حتى لا يعرض المتصفح نسخة قديمة مخزنة
    stamp = data["generated"].replace(":", "").replace("-", "")
    for name in ("index.html", "bulletin.html", "bulletin.js", "i18n.js", "app.js", "style.css"):
        text = (ASSETS / name).read_text("utf-8")
        if name.endswith(".html"):
            for ref in ("style.css", "data.js", "boundaries.js", "app.js", "bulletin.js", "i18n.js"):
                text = text.replace(f'"{ref}"', f'"{ref}?v={stamp}"')
        (out / name).write_text(text, "utf-8")
    shutil.copytree(ASSETS / "media", out / "media", dirs_exist_ok=True)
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
        "station_registry_template.csv",
        "station_observations_template.csv",
        "action_status_template.csv",
    ):
        tmpl = inputs_dir / template_name
        if tmpl.exists():
            shutil.copy(tmpl, out / template_name)

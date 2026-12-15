#!/usr/bin/env python3
"""تحقق من مكوّن دورة الإنذار وبوابة اللجنة وCAP مقابل مرجع خارجي: معيار OASIS CAP 1.2 (قياس فقط).

1. يُعاد تشغيل دورة كاملة على لقطة حقيقية من مخرجات المنظومة (site/data.json) لكل خطر تشغيلي وكل محافظة،
   في مجلد مؤقت لا يمس حالة التشغيل: إشارة آلية بلا موافقة، ثم موافقة اللجنة (Alert)، ثم رفع المستوى (Update)،
   ثم تشغيل بلا تغيير في المستوى (قد يصدر Update إن تقدّمت نهاية الصلاحية مع اليوم)، ثم زوال المستوى (Cancel)، ودورة ثانية ترفضها اللجنة. المستويات هنا مفروضة للاختبار، لا محسوبة.
2. تُفحص كل رسالة ناتجة بفاحص كُتب من نص المعيار، مستقلاً عن كود البناء: العناصر الإلزامية وترتيبها،
   والقيم المعدودة، وصيغة الوقت، والمعرّفات، والمراجع، والمضلعات (مغلقة، 4 نقاط فأكثر، العرض أولاً، داخل العراق).
3. البوابة: لا رسالة قبل موافقة اللجنة، ولا رسالة لمستوى رفضته.

4. اختياري: كل رسالة تُتحقق أيضاً بمخطط XSD الرسمي من OASIS عبر xmllint، إن أُعطي مسار المخطط. المخطط لا يُحفظ في
   المستودع (حقوقه لـOASIS): يُنزَّل من https://docs.oasis-open.org/emergency/cap/v1.2/CAP-v1.2.xsd وتُسجَّل بصمته.
  python3 verify_cap_lifecycle.py [--snapshot site/data.json] [--xsd CAP-v1.2.xsd]
"""
import argparse
import copy
import json
import hashlib
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

from agews import alerts as AL
from agews import protocols as PR
from agews import report

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "cap_lifecycle_verification.json"
NS = "{urn:oasis:names:tc:emergency:cap:1.2}"
IRAQ = (28.5, 38.0, 38.0, 49.0)          # عرض أدنى، أعلى، طول أدنى، أعلى (بهامش لدقة ملف الحدود)

# من نص CAP 1.2 (OASIS Standard، 1 تموز 2010) – الأقسام 3.2.1 إلى 3.2.4
ALERT_ORDER = ["identifier", "sender", "sent", "status", "msgType", "source", "scope", "restriction", "addresses",
               "code", "note", "references", "incidents", "info"]
ALERT_REQ = {"identifier", "sender", "sent", "status", "msgType", "scope"}
INFO_ORDER = ["language", "category", "event", "responseType", "urgency", "severity", "certainty", "audience", "eventCode",
              "effective", "onset", "expires", "senderName", "headline", "description", "instruction", "web", "contact",
              "parameter", "resource", "area"]
INFO_REQ = {"category", "event", "urgency", "severity", "certainty"}
AREA_ORDER = ["areaDesc", "polygon", "circle", "geocode", "altitude", "ceiling"]
ENUM = {"status": {"Actual", "Exercise", "System", "Test", "Draft"},
        "msgType": {"Alert", "Update", "Cancel", "Ack", "Error"},
        "scope": {"Public", "Restricted", "Private"},
        "category": {"Geo", "Met", "Safety", "Security", "Rescue", "Fire", "Health", "Env", "Transport", "Infra", "CBRNE", "Other"},
        "responseType": {"Shelter", "Evacuate", "Prepare", "Execute", "Avoid", "Monitor", "Assess", "AllClear", "None"},
        "urgency": {"Immediate", "Expected", "Future", "Past", "Unknown"},
        "severity": {"Extreme", "Severe", "Moderate", "Minor", "Unknown"},
        "certainty": {"Observed", "Likely", "Possible", "Unlikely", "Unknown"}}
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")    # CAP 1.2 لا يقبل Z
BAD_ID = re.compile(r"[\s,<&]")


def _tag(e):
    return e.tag.replace(NS, "")


def _order(children, order, where, errs):
    idx = [order.index(_tag(c)) if _tag(c) in order else -1 for c in children]
    for c, i in zip(children, idx):
        if i < 0:
            errs.append(f"{where}: عنصر غير معروف {_tag(c)}")
    if any(b < a for a, b in zip(idx, idx[1:]) if a >= 0 and b >= 0):
        errs.append(f"{where}: ترتيب العناصر يخالف المعيار")


def check_message(root, seen):
    """قائمة المخالفات لرسالة واحدة. seen: {(sender, identifier, sent)} لما سبقها."""
    errs = []
    if root.tag != NS + "alert":
        return ["الجذر ليس alert في نطاق CAP 1.2"]
    kids = list(root)
    _order(kids, ALERT_ORDER, "alert", errs)
    have = {_tag(c) for c in kids}
    errs += [f"alert: ينقص {t}" for t in ALERT_REQ - have]
    for t in ("status", "msgType", "scope"):
        for e in root.findall(NS + t):
            if e.text not in ENUM[t]:
                errs.append(f"{t}: قيمة غير مسموحة {e.text}")
    g = {t: (root.findtext(NS + t) or "") for t in ("identifier", "sender", "sent", "scope", "msgType")}
    for t in ("identifier", "sender"):
        if BAD_ID.search(g[t]):
            errs.append(f"{t}: يحوي مسافة أو فاصلة أو < أو &")
    if not TIME.match(g["sent"]):
        errs.append(f"sent: صيغة الوقت {g['sent']}")
    if g["scope"] == "Restricted" and root.find(NS + "restriction") is None:
        errs.append("scope=Restricted بلا restriction")
    if g["scope"] == "Private" and root.find(NS + "addresses") is None:
        errs.append("scope=Private بلا addresses")
    refs = (root.findtext(NS + "references") or "").split()
    if g["msgType"] in ("Update", "Cancel") and not refs:
        errs.append(f"{g['msgType']} بلا references")
    for r in refs:
        parts = r.split(",")
        if len(parts) != 3 or not TIME.match(parts[2]):
            errs.append(f"references: عنصر بصيغة خاطئة {r}")
        elif tuple(parts) not in seen:
            errs.append(f"references: يشير إلى رسالة لم تُرسل {parts[1]}")
    infos = root.findall(NS + "info")
    langs = [i.findtext(NS + "language") or "en-US" for i in infos]
    if len(set(langs)) != len(langs):
        errs.append("أكثر من كتلة info باللغة نفسها")
    sent = datetime.fromisoformat(g["sent"]) if TIME.match(g["sent"]) else None
    for i in infos:
        ik = list(i)
        _order(ik, INFO_ORDER, "info", errs)
        errs += [f"info: ينقص {t}" for t in INFO_REQ - {_tag(c) for c in ik}]
        for t in ("category", "responseType", "urgency", "severity", "certainty"):
            for e in i.findall(NS + t):
                if e.text not in ENUM[t]:
                    errs.append(f"{t}: قيمة غير مسموحة {e.text}")
        times = {}
        for t in ("effective", "onset", "expires"):
            v = i.findtext(NS + t)
            if v is not None:
                if not TIME.match(v):
                    errs.append(f"{t}: صيغة الوقت {v}")
                else:
                    times[t] = datetime.fromisoformat(v)
        if "effective" in times and "expires" in times and times["expires"] < times["effective"]:
            errs.append("expires قبل effective")
        if sent and "expires" in times and times["expires"] <= sent and g["msgType"] != "Cancel":
            errs.append("expires لا يأتي بعد sent")
        for p in i.findall(NS + "parameter"):
            if p.find(NS + "valueName") is None or p.find(NS + "value") is None:
                errs.append("parameter بلا valueName أو value")
        if g["msgType"] == "Cancel" and i.find(NS + "instruction") is not None:
            errs.append("Cancel يحمل instruction")
        for a in i.findall(NS + "area"):
            _order(list(a), AREA_ORDER, "area", errs)
            if a.find(NS + "areaDesc") is None:
                errs.append("area بلا areaDesc")
            for poly in a.findall(NS + "polygon"):
                errs += check_polygon(poly.text or "")
            for c in a.findall(NS + "circle"):
                m = re.match(r"^(-?[\d.]+),(-?[\d.]+) ([\d.]+)$", c.text or "")
                if not m:
                    errs.append(f"circle بصيغة خاطئة {c.text}")
    return errs


def check_polygon(text):
    pts = text.split()
    errs = []
    if len(pts) < 4:
        errs.append("polygon: أقل من 4 نقاط")
    if pts and pts[0] != pts[-1]:
        errs.append("polygon: غير مغلق")
    for p in pts:
        try:
            lat, lon = map(float, p.split(","))
        except ValueError:
            return errs + [f"polygon: نقطة بصيغة خاطئة {p[:30]}"]
        if not (IRAQ[0] <= lat <= IRAQ[1] and IRAQ[2] <= lon <= IRAQ[3]):
            return errs + [f"polygon: نقطة خارج العراق أو بترتيب طول/عرض مقلوب {p}"]
    return errs


def checker_selftest(msg):
    """الفاحص نفسه يُختبر: كل تشويه معروف في رسالة سليمة يجب أن يُكشف."""
    def mut(fn):
        m = copy.deepcopy(msg)
        fn(m)
        return bool(check_message(m, set()))
    info = lambda m: m.find(NS + "info")
    poly = lambda m: m.find(f".//{NS}polygon")
    cases = {
        "missing_sender": lambda m: m.remove(m.find(NS + "sender")),
        "bad_urgency": lambda m: setattr(info(m).find(NS + "urgency"), "text", "Soon"),
        "utc_Z_time": lambda m: setattr(m.find(NS + "sent"), "text", "2026-12-15T06:00:00Z"),
        "space_in_identifier": lambda m: setattr(m.find(NS + "identifier"), "text", "IQAG x"),
        "unclosed_polygon": lambda m: setattr(poly(m), "text", " ".join(poly(m).text.split()[:-1])),
        "lon_lat_swapped": lambda m: setattr(poly(m), "text", " ".join(",".join(reversed(p.split(","))) for p in poly(m).text.split())),
        "update_without_references": lambda m: setattr(m.find(NS + "msgType"), "text", "Update"),
        "expires_before_effective": lambda m: setattr(info(m).find(NS + "expires"), "text", "2000-01-01T00:00:00+03:00"),
        "info_out_of_order": lambda m: (lambda i, e: (i.remove(e), i.append(e)))(info(m), info(m).find(NS + "event")),
    }
    return {k: mut(f) for k, f in cases.items()}


def lifecycle(snapshot, cfg, registry, hz):
    """دورة كاملة لخطر واحد في كل المحافظات، في مجلد مؤقت. تعيد (الرسائل بالترتيب، ملاحظات البوابة)."""
    base = snapshot["data"]
    t0 = datetime.fromisoformat(base["generated"])
    msgs, gate = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        store, out = Path(tmp) / "state", Path(tmp) / "site"
        store.mkdir()
        tasks = []

        def run(n, level, decide=None, change=""):
            nonlocal tasks
            d = copy.deepcopy(base)
            d["generated"] = (t0 + timedelta(days=n)).isoformat(timespec="minutes")
            d["demo"] = False
            for r in d["results"]:
                h = r["hazards"].setdefault(hz, {"evidence": [], "indicators": {}})
                h.update(level=level, reason=(h.get("reason") or "") + change, forecast_raised=False, stale_data=False)
                h.pop("context_only", None)
            if decide:
                for t in tasks:
                    if t["kind"] == "confirm" and t["closed"] is None:
                        t["status"] = decide
            tasks = PR.track(d, cfg, tasks, {})
            d["alerts"] = AL.build(d, cfg, registry, tasks, store)
            files = report.build_cap(d, cfg, out, tasks, store)
            roots = {f: ET.parse(out / "cap" / f).getroot() for f in files}
            return roots

        steps = [("signal_no_approval", 2, None, ""), ("approved", 2, PR.DONE, ""), ("raised_to_3", 3, None, " "),
                 ("raised_approved", 3, PR.DONE, " "), ("unchanged", 3, None, " "), ("ended", 0, None, " "),
                 ("new_signal", 2, None, "  "), ("rejected", 2, PR.FAILED, "  ")]
        known = set()
        for i, (name, lvl, decide, change) in enumerate(steps):
            roots = run(i, lvl, decide, change)
            new = {f: r for f, r in roots.items() if f not in known}
            known |= set(roots)
            kinds = sorted({r.findtext(NS + "msgType") for r in new.values()})
            gate[name] = {"files": len(roots), "new": len(new), "new_types": kinds}
            msgs += [r for _, r in sorted(new.items())]
    return msgs, gate


def xsd_check(msgs, xsd):
    """(صالحة، كل الرسائل، أمثلة الأخطاء) بمخطط XSD الرسمي عبر xmllint."""
    if not shutil.which("xmllint"):
        return None
    ok, errs = 0, []
    with tempfile.TemporaryDirectory() as tmp:
        for i, m in enumerate(msgs):
            p = Path(tmp) / f"m{i}.xml"
            ET.ElementTree(m).write(p, encoding="UTF-8", xml_declaration=True)
            r = subprocess.run(["xmllint", "--noout", "--schema", str(xsd), str(p)], capture_output=True, text=True)
            if r.returncode == 0:
                ok += 1
            elif len(errs) < 5:
                errs.append(r.stderr.strip().splitlines()[0][:200])
    return ok, len(msgs), errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "site" / "data.json"))
    ap.add_argument("--xsd", help="مسار CAP-v1.2.xsd الرسمي (اختياري)")
    a = ap.parse_args()
    ET.register_namespace("", NS.strip("{}"))
    xsd_ok = xsd_all = 0
    xsd_errs = []
    snap = json.loads(Path(a.snapshot).read_text("utf-8"))
    cfg = PR.attach(json.loads((ROOT / "config/hazards.json").read_text("utf-8")))
    registry = json.loads((ROOT / "config/indicator_registry.json").read_text("utf-8"))
    registry = registry.get("indicators", registry)
    hazards = [h for h in report.hazard_order(cfg) if cfg["hazards"][h].get("type") != "manual" and h in report.CAP_CATEGORY]
    res, total, bad, rules, selftest = {}, 0, 0, {}, None
    for hz in hazards:
        msgs, gate = lifecycle(snap, cfg, registry, hz)
        if selftest is None:
            first = next(m for m in msgs if m.findtext(NS + "msgType") == "Alert" and m.find(f".//{NS}polygon") is not None)
            selftest = checker_selftest(first)
            print("checker self-test", selftest)
        seen, errs_h = set(), []
        ids = [m.findtext(NS + "identifier") for m in msgs]
        for m in msgs:
            e = check_message(m, seen)
            seen.add(tuple(m.findtext(NS + t) for t in ("sender", "identifier", "sent")))
            errs_h += e
            bad += bool(e)
            for x in e:
                rules[x.split(":")[0]] = rules.get(x.split(":")[0], 0) + 1
        total += len(msgs)
        if a.xsd:
            x = xsd_check(msgs, a.xsd)
            if x:
                xsd_ok, xsd_all, xsd_errs = xsd_ok + x[0], xsd_all + x[1], xsd_errs + x[2]
        ok_gate = (gate["signal_no_approval"]["files"] == 0 and set(gate["approved"]["new_types"]) == {"Alert"}
                   and set(gate["unchanged"]["new_types"]) <= {"Update"} and set(gate["ended"]["new_types"]) <= {"Cancel"}
                   and gate["new_signal"]["new"] == 0 and gate["rejected"]["new"] == 0)
        res[hz] = {"messages": len(msgs), "with_violations": sum(1 for m in msgs if check_message(m, {tuple(x.findtext(NS + t)
                   for t in ("sender", "identifier", "sent")) for x in msgs})), "unique_identifiers": len(set(ids)) == len(ids),
                   "gate_as_designed": ok_gate, "steps": gate, "violation_examples": sorted(set(errs_h))[:5]}
        print(hz, len(msgs), "msgs", "violations", sum(1 for _ in errs_h), "gate ok" if ok_gate else "GATE?", gate)
    out = {"_note": "قياس فقط. دورة CAP مُعادة على لقطة حقيقية بمستويات مفروضة للاختبار في مجلد مؤقت، وفاحص مستقل مكتوب من نص "
                    "OASIS CAP 1.2، ومخطط XSD الرسمي عبر xmllint إن أُعطي. لا يغيّر عتبة ولا خوارزمية ولا حالة التشغيل. يولّده verify_cap_lifecycle.py.",
           "generated": date.today().isoformat(), "snapshot_generated": snap["data"]["generated"],
           "standard": "OASIS Common Alerting Protocol 1.2 (2010)", "governorates": len(snap["data"]["results"]),
           "messages": total, "messages_with_violations": bad, "checker_selftest_detected": selftest, "violations_by_rule": rules,
           "official_xsd": ({"source": "https://docs.oasis-open.org/emergency/cap/v1.2/CAP-v1.2.xsd",
                             "sha256": hashlib.sha256(Path(a.xsd).read_bytes()).hexdigest(), "validator": "xmllint (libxml2)",
                             "valid": xsd_ok, "checked": xsd_all, "error_examples": xsd_errs[:5]} if a.xsd else None),
           "hazards": res}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("total", total, "with violations", bad, rules, "xsd valid", xsd_ok, "/", xsd_all, xsd_errs[:2])


if __name__ == "__main__":
    main()

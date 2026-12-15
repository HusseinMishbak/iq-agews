#!/usr/bin/env python3
"""تحقق من مكوّن اللوحة والنشرة (عربي/إنجليزي): هل تنقل الرسالة ما قاله المحرك ودرجة يقينه، بالأمانة نفسها في اللغتين؟ (قياس فقط)

1. اكتمال الواجهة: مفاتيح النصوص في العربية والإنجليزية، والنصوص الإنجليزية التي بقيت عربية، والأرقام التي تغيّرت بالترجمة.
2. نصوص البيانات (أسباب الإنذار، أسباب الثقة، طبيعة البيانات، حالة المراجعة والتوصية): تُجمع من لقطة حقيقية ومن دورة مُعادة
   بمستويات 1 و2 و3 مفروضة لكل خطر تشغيلي وكل محافظة، وتُترجم بالخوارزمية نفسها التي تعرضها (agews/i18n.py = i18n.js)،
   ويُقاس كم تُرجم كاملاً، وكم بقي فيه عربي، وهل بقيت الأرقام هي نفسها.
3. أمانة الرسالة: لكل إنذار درجة ثقة وأسبابها، وطبيعة البيانات، ونهاية صلاحية بعد البدء، ووسم أن التوصية غير معتمدة
   ما دام البروتوكول غير معتمد، ولا ثقة "عالية" قبل اعتماد العتبات رسمياً.

لا يقيس الفهم عند المستخدم: ذلك يحتاج اختبار فهم مع مرشدين ومزارعين (خارج قدرة المشروع وحده).
  python3 verify_bulletin.py [--snapshot site/data.json]
"""
import argparse
import copy
import json
import re
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from agews import alerts as AL
from agews import i18n
from agews import protocols as PR
from agews import report

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "bulletin_verification.json"
AR = re.compile("[ء-ي]")
NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")


def nums(s):
    return Counter(x.replace(",", ".") for x in NUM.findall(str(s).translate(AR_DIGITS)))


def ui_parity():
    ar, en = i18n.load("ar"), i18n.load("en")
    ka = {k for k in ar if not k.startswith("_")}
    ke = {k for k in en if not k.startswith("_")}
    both = ka & ke
    arabic_left = sorted(k for k in both if isinstance(en[k], str) and AR.search(en[k]))
    num_diff = sorted(k for k in both if isinstance(en[k], str) and isinstance(ar[k], str) and nums(ar[k]) != nums(en[k]))
    return {"keys_ar": len(ka), "keys_en": len(ke), "missing_in_en": sorted(ka - ke)[:20], "n_missing_in_en": len(ka - ke),
            "n_extra_in_en": len(ke - ka), "en_values_still_arabic": arabic_left[:20], "n_en_values_still_arabic": len(arabic_left),
            "n_number_mismatch": len(num_diff), "number_mismatch_keys": num_diff[:20],
            "en_complete_flag": bool(en.get("_complete"))}


def replay_alerts(snapshot, cfg, registry):
    """إنذارات بمستويات مفروضة 1 و2 و3 لكل خطر تشغيلي وكل محافظة (مجلد مؤقت)."""
    base = snapshot["data"]
    out = []
    hz_all = [h for h in report.hazard_order(cfg) if cfg["hazards"][h].get("type") != "manual"]
    with tempfile.TemporaryDirectory() as tmp:
        for lvl in (1, 2, 3):
            d = copy.deepcopy(base)
            d["generated"] = (datetime.fromisoformat(base["generated"]) + timedelta(days=lvl)).isoformat(timespec="minutes")
            for r in d["results"]:
                for hz in hz_all:
                    h = r["hazards"].setdefault(hz, {"evidence": [], "indicators": {}})
                    h["level"] = lvl
                    h.pop("context_only", None)
            tasks = PR.track(d, cfg, [], {})
            out += AL.build(d, cfg, registry, tasks, Path(tmp) / f"s{lvl}")
    return out


def data_texts(snapshot, alerts):
    texts = Counter()
    for a in snapshot["data"].get("alerts", []) + alerts:
        for k in ("gov", "hazard", "data_nature", "confidence", "review", "recommendation_status", "reason"):
            if a.get(k):
                texts[a[k]] += 1
        for x in a.get("confidence_reasons", []) + a.get("domains", []):
            texts[x] += 1
    for r in snapshot["data"]["results"]:
        for h in r["hazards"].values():
            for k in ("reason", "context_reason"):
                if h.get(k):
                    texts[h[k]] += 1
    full = partial = none = numbad = 0
    left = Counter()
    for s, n in texts.items():
        if not AR.search(s):
            continue
        t = i18n.tx(s, "en")
        if t == s:
            none += n
            left[s] += n
        elif AR.search(t):
            partial += n
            left[s] += n
        else:
            full += n
        if nums(s) != nums(t):
            numbad += n
    tot = full + partial + none
    return {"distinct_strings": len(texts), "occurrences": tot, "fully_translated": full, "partly_arabic": partial,
            "untranslated": none, "fully_translated_rate": round(full / tot, 3) if tot else None,
            "number_changed_by_translation": numbad, "top_untranslated": [s for s, _ in left.most_common(8)]}


def honesty(alerts, cfg):
    approved_thr = {hz for hz, h in cfg["hazards"].items() if AL.thresholds_approved(h.get("thresholds_approval"))}
    proto_ok = "غير معتمد" not in (cfg.get("protocols") or {}).get("status", "غير معتمد")
    checks = Counter()
    for a in alerts:
        checks["alerts"] += 1
        checks["has_confidence"] += a.get("confidence") in AL.CONF
        checks["has_confidence_reasons"] += bool(a.get("confidence_reasons"))
        checks["has_data_nature"] += bool(a.get("data_nature"))
        checks["valid_until_after_since"] += a["valid_until"][:16] >= a["since"][:16]
        checks["recommendation_marked_unapproved"] += proto_ok or "غير معتمدة" in a.get("recommendation_status", "")
        checks["no_high_confidence_before_approval"] += a.get("confidence") != "عالية" or a["hazard_id"] in approved_thr
        checks["level2plus_shows_review_state"] += a["level"] < 2 or bool(a.get("review"))
    n = checks.pop("alerts")
    return {"alerts": n, **{k: f"{v}/{n}" for k, v in checks.items()},
            "confidence_distribution": dict(Counter(a["confidence"] for a in alerts)),
            "thresholds_officially_approved": sorted(approved_thr), "protocol_status": (cfg.get("protocols") or {}).get("status")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "site" / "data.json"))
    a = ap.parse_args()
    snap = json.loads(Path(a.snapshot).read_text("utf-8"))
    cfg = PR.attach(json.loads((ROOT / "config/hazards.json").read_text("utf-8")))
    registry = json.loads((ROOT / "config/indicator_registry.json").read_text("utf-8"))
    registry = registry.get("indicators", registry)
    alerts = replay_alerts(snap, cfg, registry)
    out = {"_note": "قياس فقط. اكتمال الإنجليزية وأمانة الأرقام في الترجمة، وحمل كل إنذار لدرجة يقينه وحدوده، على لقطة حقيقية ودورة مُعادة "
                    "بمستويات مفروضة في مجلد مؤقت. لا يقيس فهم المستخدم. لا يغيّر عتبة ولا خوارزمية. يولّده verify_bulletin.py.",
           "generated": date.today().isoformat(), "snapshot_generated": snap["data"]["generated"],
           "ui": ui_parity(), "data_text": data_texts(snap, alerts), "message_honesty": honesty(alerts, cfg)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1)[:3500])


if __name__ == "__main__":
    main()

"""مؤشرات أداء المنظومة نفسها وسجل التفعيلات (المحور 10 من خطة التطوير).

يقيس ما يحدث فعلاً: انتظام التشغيل اليومي، وحداثة البيانات، وسرعة إنجاز المهام، وكل مستوى "إنذار" فأعلى وما فعلته
لجنة التفعيل به، ونتيجة التحقق العلمي المنشورة. الأهداف لا يضعها المبرمج: تبقى "لم تُحدَّد" حتى يصل قرار مكتوب.
"""
import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "data" / "run_history.json"
KEEP = 400


def record_run(res, path=HISTORY):
    """يُضاف سجل مختصر لكل تشغيل يومي. لا مسارات ولا أسماء ملفات محلية."""
    path = Path(path)
    hist = json.loads(path.read_text("utf-8")) if path.exists() else []
    s, f = datetime.fromisoformat(res["started"]), datetime.fromisoformat(res["finished"])
    hist.append({"started": res["started"], "ok": bool(res.get("ok")), "minutes": round((f - s).total_seconds() / 60, 1),
                 "published": res.get("steps", {}).get("publish_pages.py")})
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(hist[-KEEP:], ensure_ascii=False, indent=0), "utf-8")
    tmp.replace(path)


def operations(hist, now, days=30):
    recent = [h for h in hist if datetime.fromisoformat(h["started"]) >= now - timedelta(days=days)]
    ok = [h for h in recent if h["ok"]]
    run_days = {h["started"][:10] for h in ok}
    return {"window_days": days, "runs": len(recent), "ok": len(ok), "days_with_ok_run": len(run_days),
            "last_ok": max((h["started"] for h in ok), default=None),
            "median_minutes": statistics.median([h["minutes"] for h in ok]) if ok else None,
            "since": hist[0]["started"][:10] if hist else None}


def freshness(results):
    """حالة كل نوع بيانات مرة واحدة: الأسوأ عبر المحافظات."""
    order = {"fresh": 0, "stale": 1, "expired": 2, "missing": 3}
    worst = {}
    for r in results:
        if r.get("skipped"):
            continue
        for kind, s in (r.get("data_status") or {}).items():
            st = s.get("status", "missing")
            if order.get(st, 3) >= order.get(worst.get(kind, "fresh"), 0):
                worst[kind] = st
    return {"by_kind": dict(sorted(worst.items())), "counts": {k: sum(1 for v in worst.values() if v == k) for k in order}}


def activations(log, tasks):
    """كل ارتفاع إلى "إنذار" فأعلى، وحالة مهمة تأكيده من اللجنة (أحدث مهمة مطابقة)."""
    out = []
    for e in log:
        if (e.get("to") or 0) < 2 or (e.get("from") or 0) >= (e.get("to") or 0):
            continue
        match = [t for t in tasks if t.get("kind") == "confirm" and t.get("gov") == e.get("gov")
                 and t.get("hazard_id") == e.get("hazard_id") and t.get("level") == e.get("to") and t.get("opened", "") >= e["time"][:16]]
        t = min(match, key=lambda t: t["opened"]) if match else None
        out.append({"time": e["time"], "gov": e.get("gov"), "hazard": e.get("hazard"), "level": e["to"],
                    "confirm": t["status"] if t else None, "due": t.get("due") if t else None, "overdue": bool(t and t.get("overdue"))})
    return sorted(out, key=lambda x: x["time"], reverse=True)


def science(cfg_dir):
    p = Path(cfg_dir) / "drought_validation.json"
    if not p.exists():
        return None
    c = json.loads(p.read_text("utf-8"))["current_configuration"]
    pick = lambda k: {m: c[k][m] for m in ("pod", "far", "csi", "tp", "fp", "fn")}
    return {"drought_all": pick("all"), "drought_recent": pick("from_split"), "in_sample": True}


def targets(cfg_dir):
    p = Path(cfg_dir) / "verification_protocol.json"
    v = json.loads(p.read_text("utf-8")) if p.exists() else {}
    t = v.get("targets") or {}
    done = [k for k, x in t.items() if x.get("pod_min") is not None and x.get("set_by")]
    return {"total": len(t), "set": len(done)}


def build(data, history=HISTORY, cfg_dir=ROOT / "config", now=None):
    now = now or datetime.fromisoformat(data["generated"])
    synthetic = bool(data.get("sandbox") or data.get("demo"))      # بيئة الاختبار لا تعرض سجل التشغيل الحقيقي
    hist = json.loads(Path(history).read_text("utf-8")) if Path(history).exists() and not synthetic else []
    tasks = data.get("action_tasks") or []
    k = data.get("action_kpis") or {}
    return {"operations": operations(hist, now), "freshness": freshness(data.get("results") or []),
            "response": {**{x: k.get(x) for x in ("total", "open", "overdue", "done", "on_time_pct", "median_hours_to_done")},
                         "confirm_open": sum(1 for t in tasks if t.get("kind") == "confirm" and not t.get("closed"))},
            "activations": activations(data.get("alerts_log") or [], tasks),
            "science": science(cfg_dir), "targets": targets(cfg_dir)}

"""تجربة الظل التشغيلية (المرحلة E).

- سجل الظل: كل تشغيل يضيف مستوى الجفاف لمحافظات التجربة إلى ملف JSONL في data/pilot/،
  بسلسلة sha256 تكشف أي حذف أو تعديل لاحق. المستوى لا يُرسَل لأحد.
- الملاحظات الميدانية: المرشد يسجل الضرر أسبوعياً دون أن يرى الإنذار (inputs/field_observations.csv).
- التقييم بعد الموسم: يُحكم بأول مستوى صدر لكل شهر بيانات، لا بما أُعيد حسابه لاحقاً.
- المعايير تُقفل بـ sha256 قبل الحكم بها؛ قبل القفل تُعدّ النتائج استكشافية.
"""
import csv
import hashlib
import json
import statistics
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRITERIA = ("pod_min", "far_max", "min_lead_days", "max_approval_hours")
OBS_COLUMNS = ["date", "governorate_id", "site_id", "system", "crop", "stage", "damage", "water_short",
               "observer", "saw_warning", "note"]
FEEDBACK_COLUMNS = ["date", "governorate_id", "agency", "role", "useful", "timely", "clear", "comment"]
SYSTEMS = {"rainfed", "irrigated"}
KEPT_INDICATORS = ("spi1", "spi3", "spei6", "sm_pct", "q30_pct", "vhi", "asi")


def load(path=None):
    return json.loads(Path(path or ROOT / "config" / "pilot_trial.json").read_text("utf-8"))


def _canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def criteria_hash(trial):
    """البصمة المقفلة: المعايير، وتعريف الحدث، والمحافظات، ومستوى الإنذار."""
    keep = {k: trial[k] for k in ("criteria", "event_definition", "governorates", "warning_level", "hazard")}
    return hashlib.sha256(_canon(keep).encode()).hexdigest()


def validate(trial, gov_ids, protocols=None):
    errs = []
    for g in trial.get("governorates", []):
        if g not in gov_ids:
            errs.append(f"محافظة غير معروفة: {g}")
    if not 2 <= len(trial.get("governorates", [])) <= 3:
        errs.append("التجربة في محافظتين أو ثلاث")
    if trial.get("warning_level") not in (1, 2, 3):
        errs.append("warning_level يجب أن يكون 1 أو 2 أو 3")
    s = trial.get("season") or {}
    try:
        if date.fromisoformat(s["start"]) >= date.fromisoformat(s["end"]):
            errs.append("بداية الموسم بعد نهايته")
    except (KeyError, ValueError):
        errs.append("تاريخا الموسم غير صالحين")
    ev = trial.get("event_definition") or {}
    if ev.get("min_damage") not in (1, 2, 3):
        errs.append("event_definition.min_damage يجب أن يكون 1 أو 2 أو 3")
    if not 0 < (ev.get("min_share_of_sites") or 0) <= 1:
        errs.append("event_definition.min_share_of_sites بين 0 و1")
    for k in ("min_sites", "match_months"):
        if not isinstance(ev.get(k), int) or ev[k] < (1 if k == "min_sites" else 0):
            errs.append(f"event_definition.{k} عدد صحيح غير سالب")
    c = trial.get("criteria") or {}
    if protocols is not None and c.get("owner") not in protocols.get("agencies", {}):
        errs.append(f"criteria.owner جهة غير معرّفة: {c.get('owner')}")
    if protocols is not None and trial.get("hazard") not in protocols.get("hazards", {}):
        errs.append(f"لا بروتوكول للخطر {trial.get('hazard')}")
    lock = trial.get("lock") or {}
    if lock.get("sha256"):
        if lock["sha256"] != criteria_hash(trial):
            errs.append("المعايير أو تعريف الحدث تغيّرت بعد القفل")
        if any(c.get(k) is None for k in CRITERIA):
            errs.append("قفل بمعايير ناقصة")
    return errs


def lock(trial, by, today=None):
    """يقفل المعايير. يرفض إن كان فيها null أو لم تُسمَّ جهة وافقت. لا يُستدعى إلا بقرار بشري."""
    c = trial["criteria"]
    missing = [k for k in CRITERIA if c.get(k) is None]
    if missing:
        raise ValueError("لا قفل قبل تحديد: " + "، ".join(missing))
    if not c.get("agreed_by"):
        raise ValueError("لا قفل دون جهة وافقت (criteria.agreed_by)")
    if (trial.get("lock") or {}).get("sha256"):
        raise ValueError("المعايير مقفلة أصلاً")
    trial["lock"] = {"locked_on": (today or date.today()).isoformat(), "locked_by": by, "sha256": None}
    trial["lock"]["sha256"] = criteria_hash(trial)
    return trial


# ------------------------------------------------------------------ سجل الظل

def log_path(trial, store=None):
    return Path(store or ROOT / "data" / "pilot") / f"{trial['id']}.jsonl"


def read_log(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text("utf-8").splitlines() if line.strip()]


def _digest(rec):
    return hashlib.sha256(_canon({k: v for k, v in rec.items() if k != "hash"}).encode()).hexdigest()


def verify(path):
    """(سليم، عدد السجلات، أول خلل أو None)."""
    prev = None
    recs = read_log(path)
    for i, r in enumerate(recs, 1):
        if r.get("prev") != prev:
            return False, len(recs), f"السطر {i}: السلسلة مقطوعة (سجل محذوف أو مُعاد ترتيبه)"
        if r.get("hash") != _digest(r):
            return False, len(recs), f"السطر {i}: محتوى معدَّل بعد التسجيل"
        prev = r["hash"]
    return True, len(recs), None


def in_season(trial, month):
    s = trial["season"]
    return s["start"][:7] <= month <= s["end"][:7]


def record(data, trial, store=None):
    """يضيف مستويات التشغيل لمحافظات التجربة. لا يكرر سجلاً لم يتغير فيه شيء لنفس شهر البيانات.
    يرجع عدد السجلات المضافة. لا يسجل التشغيل التجريبي (demo) ولا خارج الموسم."""
    if trial.get("status") != "shadow" or data.get("demo"):
        return 0
    p = log_path(trial, store)
    ok, _, err = verify(p)
    if not ok:
        raise ValueError(f"سجل الظل تالف، لا إضافة: {err}")
    recs = read_log(p)
    last = {}
    for r in recs:
        last[(r["gov"], r["data_month"])] = r
    prev = recs[-1]["hash"] if recs else None
    hz = trial["hazard"]
    new = []
    for res in data["results"]:
        if res["id"] not in trial["governorates"]:
            continue
        h = (res.get("hazards") or {}).get(hz) or {}
        month = h.get("data_month")
        if not month or not in_season(trial, month):
            continue
        ind = h.get("indicators") or {}
        rec = {"trial": trial["id"], "run_at": data["generated"], "gov": res["id"], "data_month": month,
               "level": h.get("level"), "raw_level": h.get("raw_level"), "held_back": bool(h.get("held_back")),
               "stale": bool(h.get("stale_data")), "missing": h.get("missing") or [],
               "indicators": {k: ind.get(k) for k in KEPT_INDICATORS if k in ind}}
        old = last.get((res["id"], month))
        if old and all(old.get(k) == rec[k] for k in ("level", "raw_level", "held_back", "stale", "missing")):
            continue
        rec["prev"] = prev
        rec["hash"] = _digest(rec)
        prev = rec["hash"]
        new.append(rec)
    if new:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            for r in new:
                f.write(_canon(r) + "\n")
    return len(new)


# ------------------------------------------------------------------ الملاحظات الميدانية

def _rows(path):
    p = Path(path)
    if not p.exists():
        return []
    with p.open(encoding="utf-8-sig", newline="") as f:
        return [(n, r) for n, r in enumerate(csv.DictReader(f), 2)
                if (r.get("date") or "").strip() and not r["date"].strip().startswith("#")]


def load_observations(path, trial):
    """يرجع (ملاحظات صالحة، ملاحظات جودة، عدد المستبعد لأن المرشد رأى الإنذار)."""
    obs, issues, seen = [], [], 0
    name = Path(path).name
    for n, r in _rows(path):
        w = f"{name} سطر {n}"
        g = (r.get("governorate_id") or "").strip()
        try:
            d = date.fromisoformat(r["date"].strip())
        except ValueError:
            issues.append(f"{w}: تاريخ غير صالح")
            continue
        if g not in trial["governorates"]:
            issues.append(f"{w}: '{g}' ليست ضمن محافظات التجربة")
            continue
        if not trial["season"]["start"] <= d.isoformat() <= trial["season"]["end"]:
            issues.append(f"{w}: خارج الموسم")
            continue
        site, who = (r.get("site_id") or "").strip(), (r.get("observer") or "").strip()
        if not site or not who:
            issues.append(f"{w}: site_id وobserver إلزاميان")
            continue
        try:
            dmg = int((r.get("damage") or "").strip())
            assert 0 <= dmg <= 3
        except (ValueError, AssertionError):
            issues.append(f"{w}: damage من 0 إلى 3")
            continue
        sw = (r.get("saw_warning") or "").strip()
        if sw not in ("0", "1"):
            issues.append(f"{w}: saw_warning إلزامي (0 أو 1)")
            continue
        if sw == "1":
            seen += 1
            continue
        system = (r.get("system") or "").strip()
        if system and system not in SYSTEMS:
            issues.append(f"{w}: system غير معروف '{system}'")
        obs.append({"date": d, "gov": g, "site": site, "damage": dmg, "system": system,
                    "crop": (r.get("crop") or "").strip(), "observer": who})
    return obs, issues, seen


GROUPS = ("women", "men", "mixed", "unspecified")   # فئة المجيب، اختيارية ومجمّعة بلا أسماء (قرار المالك 2026-12-14)


def load_feedback(path, trial):
    """متوسط تقييم الجهات (1–5) لكل سؤال، مع عدد الردود والتعليقات، وعدد الردود حسب الفئة (اختياري ومجمّع)."""
    out, comments = {"useful": [], "timely": [], "clear": []}, []
    groups = dict.fromkeys(GROUPS, 0)
    for _, r in _rows(path):
        if (r.get("governorate_id") or "").strip() not in trial["governorates"]:
            continue
        for k in out:
            v = (r.get(k) or "").strip()
            if v in {"1", "2", "3", "4", "5"}:
                out[k].append(int(v))
        if (r.get("comment") or "").strip():
            comments.append(r["comment"].strip())
        g = (r.get("respondent_group") or "").strip().lower()
        groups[g if g in GROUPS else "unspecified"] += 1
    res = {k: {"n": len(v), "mean": round(statistics.mean(v), 2) if v else None} for k, v in out.items()}
    res["groups"] = groups
    return res, comments


# ------------------------------------------------------------------ التقييم

def _months_after(month, n):
    y, m = map(int, month.split("-"))
    out = []
    for i in range(n + 1):
        mm = m + i
        out.append(f"{y + (mm - 1) // 12:04d}-{(mm - 1) % 12 + 1:02d}")
    return out


def first_issue(recs):
    """أول سجل لكل (محافظة، شهر بيانات): ما صدر فعلاً حينها."""
    out = {}
    for r in sorted(recs, key=lambda r: r["run_at"]):
        out.setdefault((r["gov"], r["data_month"]), r)
    return out


def events(obs, trial):
    """{(محافظة، شهر): {"event": bool، "sites": n، "first": أول تاريخ ضرر}} للأشهر ذات المواقع الكافية."""
    ev = trial["event_definition"]
    by = {}
    for o in obs:
        k = (o["gov"], o["date"].isoformat()[:7])
        s = by.setdefault(k, {})
        s[o["site"]] = max(s.get(o["site"], 0), o["damage"])
    out = {}
    for k, sites in by.items():
        if len(sites) < ev["min_sites"]:
            continue
        hit = sum(1 for d in sites.values() if d >= ev["min_damage"]) / len(sites) >= ev["min_share_of_sites"]
        first = min((o["date"] for o in obs if (o["gov"], o["date"].isoformat()[:7]) == k
                     and o["damage"] >= ev["min_damage"]), default=None)
        out[k] = {"event": hit, "sites": len(sites), "first": first}
    return out


def evaluate(trial, recs, obs, tasks=()):
    lvl, win = trial["warning_level"], trial["event_definition"]["match_months"]
    issued = first_issue(recs)
    evs = events(obs, trial)
    warned = {k: r for k, r in issued.items() if (r.get("level") or 0) >= lvl}
    unknown = sorted(k for k, r in issued.items() if r.get("level") is None)
    hits, false, unevaluable, leads = [], [], [], []
    for (g, m), r in sorted(warned.items()):
        window = [(g, x) for x in _months_after(m, win)]
        seen = [evs[w] for w in window if w in evs]
        if not seen:
            unevaluable.append((g, m))
        elif any(s["event"] for s in seen):
            hits.append((g, m))
        else:
            false.append((g, m))
    detected, missed = [], []
    for (g, m), e in sorted(evs.items()):
        if not e["event"]:
            continue
        cands = [warned[(g, x)] for x in _months_before(m, win) if (g, x) in warned]
        if cands:
            detected.append((g, m))
            first = min(datetime.fromisoformat(c["run_at"]) for c in cands)
            if e["first"]:
                leads.append((datetime.combine(e["first"], datetime.min.time()) - first).total_seconds() / 86400)
        else:
            missed.append((g, m))
    approvals = []
    for t in tasks:
        if t.get("kind") == "confirm" and t.get("gov_id") in trial["governorates"] and t.get("updated") \
                and t.get("hazard_id") == trial["hazard"]:
            approvals.append((datetime.fromisoformat(t["updated"]) - datetime.fromisoformat(t["opened"])).total_seconds() / 3600)
    n_ev = len(detected) + len(missed)
    res = {
        "issued_months": len(issued), "warned_months": len(warned), "unknown_level_months": unknown,
        "events": n_ev, "detected": detected, "missed": missed, "hits": hits, "false_alarms": false,
        "unevaluable": unevaluable,
        "pod": round(len(detected) / n_ev, 3) if n_ev else None,
        "far": round(len(false) / (len(hits) + len(false)), 3) if hits or false else None,
        "median_lead_days": round(statistics.median(leads), 1) if leads else None,
        "median_approval_hours": round(statistics.median(approvals), 1) if approvals else None,
        "approvals": len(approvals),
    }
    res["verdict"] = verdict(trial, res)
    return res


def _months_before(month, n):
    y, m = map(int, month.split("-"))
    out = []
    for i in range(n + 1):
        mm = m - i
        out.append(f"{y + (mm - 1) // 12:04d}-{(mm - 1) % 12 + 1:02d}")
    return out


def verdict(trial, res):
    """{المعيار: (ناجح أو None، تفصيل)}. None: لا يُحكم (معايير غير مقفلة أو لا بيانات)."""
    c, locked = trial["criteria"], bool((trial.get("lock") or {}).get("sha256"))
    rows = {
        "pod_min": (res["pod"], lambda v, t: v >= t),
        "far_max": (res["far"], lambda v, t: v <= t),
        "min_lead_days": (res["median_lead_days"], lambda v, t: v >= t),
        "max_approval_hours": (res["median_approval_hours"], lambda v, t: v <= t),
    }
    out = {}
    for k, (v, ok) in rows.items():
        t = c.get(k)
        if not locked or t is None:
            out[k] = (None, "المعايير غير مقفلة: النتيجة استكشافية")
        elif v is None:
            out[k] = (None, "لا بيانات كافية")
        else:
            out[k] = (ok(v, t), f"{v} مقابل {t}")
    return out

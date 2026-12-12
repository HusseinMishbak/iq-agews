"""بروتوكولات الإجراء ومتابعة تنفيذها.

- config/protocols.json يحدد لكل خطر ومستوى: الإجراء، والجهة القائدة، والجهات الداعمة،
  والمهلة بالساعات، وهل يعتمد على تمويل متفق عليه مسبقاً.
- مستوى "مراقبة" داخلي: تُفتح مهامه مباشرة. مستوى "إنذار" فأعلى يفتح مهمة تأكيد لجنة التفعيل وحدها،
  ولا تُفتح إجراءاته إلا بعد موافقتها. الرفض يسحب ما فُتح. عند انخفاض المستوى تُغلق المهام الأعلى منه.
- الوزارات تحدّث حالة المهام عبر inputs/action_status.csv، فتُحسب المهام المتأخرة
  ومؤشرات الأداء: نسبة التنفيذ في الموعد، ووسيط الزمن من صدور المستوى حتى التنفيذ.
"""
import csv
import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVELS = ("1", "2", "3")
OPEN, IN_PROGRESS, DONE, FAILED = "مفتوح", "جارٍ", "منفذ", "متعذر"
CANCELLED = "أُلغي: انخفض المستوى"
NOT_APPROVED = "أُلغي: لا موافقة من لجنة التفعيل"
REPORTABLE = {IN_PROGRESS, DONE, FAILED}
STATUS_COLUMNS = ["task_id", "status", "date", "reporter", "note"]


def validate(proto, hazards=None):
    """قائمة أخطاء مقروءة؛ فارغة إذا كان الملف سليماً."""
    errs = []
    ag = proto.get("agencies") or {}
    if not ag:
        errs.append("لا توجد جهات في agencies")

    def agency(ref, where):
        if ref not in ag:
            errs.append(f"{where}: جهة غير معرّفة '{ref}'")

    act = proto.get("activation") or {}
    if act:
        agency(act.get("lead"), "activation")
        for s in act.get("support", []):
            agency(s, "activation")
        for lv, h in (act.get("confirm_within_hours") or {}).items():
            if lv not in LEVELS or not isinstance(h, int) or h <= 0:
                errs.append(f"activation: مهلة غير صالحة للمستوى {lv}")
    hz_map = proto.get("hazards") or {}
    for hz, block in hz_map.items():
        if hazards is not None and hz not in hazards:
            errs.append(f"خطر غير معروف في البروتوكولات: {hz}")
        for lv, actions in (block.get("levels") or {}).items():
            where = f"{hz}/{lv}"
            if lv not in LEVELS:
                errs.append(f"{where}: مستوى غير صالح")
            if not actions:
                errs.append(f"{where}: لا إجراءات")
            for i, a in enumerate(actions or [], 1):
                w = f"{where}/{i}"
                if not str(a.get("do", "")).strip():
                    errs.append(f"{w}: نص الإجراء فارغ")
                agency(a.get("lead"), w)
                for s in a.get("support", []):
                    agency(s, w)
                h = a.get("within_hours")
                if not isinstance(h, int) or isinstance(h, bool) or h <= 0:
                    errs.append(f"{w}: within_hours يجب أن يكون عدداً صحيحاً موجباً")
    if hazards is not None:
        for hz in hazards:
            if hz not in hz_map:
                errs.append(f"لا بروتوكول للخطر: {hz}")
    for hz, block in hz_map.items():
        if block.get("governance"):
            errs += _validate_governance(proto, hz, block, agency)
    return errs


GOV_FIELDS = ("cost", "beneficiaries", "funding", "stop")


def stages(proto):
    """مراحل دورة الإنذار بالترتيب: {معرّف: اسم}."""
    return {k: v for k, v in (proto.get("raci_stages") or {}).items() if not k.startswith("_")}


def _validate_governance(proto, hz, block, agency):
    """بروتوكول تجريبي: RACI يغطي كل المراحل بجهة محاسَبة واحدة، وكل إجراء يحمل حقول الحوكمة.
    القيم null مقبولة (تنتظر الجهة)، لكن المفتاح وصاحب القيمة (owner) إلزاميان."""
    errs, gov = [], block["governance"]
    st = stages(proto)
    if not st:
        errs.append("raci_stages غير معرّفة")
    raci = gov.get("raci") or {}
    for s in st:
        w = f"{hz}/raci/{s}"
        row = raci.get(s)
        if not row:
            errs.append(f"{w}: مرحلة بلا مسؤوليات")
            continue
        if not isinstance(row.get("A"), str) or not row["A"]:
            errs.append(f"{w}: يجب أن تكون الجهة المحاسَبة (A) جهة واحدة")
        else:
            agency(row["A"], w)
        if not row.get("R"):
            errs.append(f"{w}: لا جهة منفذة (R)")
        for k in ("R", "C", "I"):
            for a in row.get(k, []):
                agency(a, f"{w}/{k}")
    for s in raci:
        if s not in st:
            errs.append(f"{hz}/raci: مرحلة غير معروفة '{s}'")
    for lv, actions in (block.get("levels") or {}).items():
        for i, a in enumerate(actions or [], 1):
            w = f"{hz}/{lv}/{i}"
            for f in GOV_FIELDS:
                if f not in a:
                    errs.append(f"{w}: حقل الحوكمة '{f}' مفقود")
            for f in ("cost", "beneficiaries", "funding"):
                if isinstance(a.get(f), dict):
                    agency(a[f].get("owner"), f"{w}/{f}")
            if not str(a.get("stop") or "").strip():
                errs.append(f"{w}: شرط الإيقاف فارغ")
    sc = gov.get("stop_condition") or {}
    if sc.get("below_level") not in (1, 2, 3):
        errs.append(f"{hz}/stop_condition: below_level يجب أن يكون 1 أو 2 أو 3")
    if not isinstance(sc.get("consecutive_runs"), int) or sc["consecutive_runs"] < 1:
        errs.append(f"{hz}/stop_condition: consecutive_runs يجب أن يكون عدداً صحيحاً موجباً")
    for s in gov.get("signatories", []):
        agency(s.get("agency"), f"{hz}/signatories")
    return errs


def pending(proto, hz):
    """ما ينتظر الجهات في بروتوكول تجريبي: [(البند، الجهة المسؤولة)]. لا شيء يُملأ تقديراً."""
    block = proto["hazards"][hz]
    gov = block.get("governance") or {}
    out = []
    for lv, actions in block.get("levels", {}).items():
        for i, a in enumerate(actions, 1):
            for f, keys in (("cost", ("amount", "basis")), ("beneficiaries", ("count",)), ("funding", ("source", "agreement"))):
                v = a.get(f) or {}
                if f == "funding" and not a.get("finance"):
                    continue
                for k in keys:
                    if v.get(k) is None:
                        out.append((f"{lv}/{i} {a['do']}: {f}.{k}", v.get("owner") or a["lead"]))
    fa = gov.get("funding_agreement") or {}
    for k in ("amount", "trigger"):
        if fa and fa.get(k) is None:
            out.append((f"اتفاق التمويل: {k}", fa.get("owner")))
    for s in gov.get("signatories", []):
        if not s.get("signed"):
            out.append(("التوقيع على البروتوكول", s["agency"]))
    return out


def load(path=None, hazards=None):
    p = Path(path or ROOT / "config" / "protocols.json")
    proto = json.loads(p.read_text("utf-8"))
    errs = validate(proto, hazards)
    if errs:
        raise ValueError("config/protocols.json غير صالح: " + "؛ ".join(errs))
    return proto


def operational(cfg):
    """المخاطر الزراعية التشغيلية فقط؛ المؤرشفة (operational=false، مثل الصحة البشرية) بلا بروتوكول."""
    return {k for k, h in cfg["hazards"].items() if h.get("operational", True) is not False}


def attach(cfg, path=None):
    """يضيف البروتوكولات إلى الإعداد، ويشتق cfg['actions'] (نصوص فقط) للواجهات القديمة."""
    proto = load(path, operational(cfg))
    cfg["protocols"] = proto
    cfg["actions"] = {hz: {lv: [a["do"] for a in acts] for lv, acts in b["levels"].items()}
                      for hz, b in proto["hazards"].items()}
    return cfg


def instruction_text(cfg, hz, lvl):
    """نص تعليمات CAP: الإجراء مع الجهة القائدة والمهلة."""
    proto = cfg.get("protocols")
    if not proto:
        return " | ".join(cfg.get("actions", {}).get(hz, {}).get(str(lvl), []))
    ag = proto["agencies"]
    acts = proto["hazards"].get(hz, {}).get("levels", {}).get(str(lvl), [])
    return " | ".join(f"{a['do']} (الجهة القائدة: {ag[a['lead']]}، خلال {a['within_hours']} ساعة)" for a in acts)


# ------------------------------------------------------------------ المتابعة

def _parse_time(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace(" ", "T"))
    except ValueError:
        return None
    return t.replace(tzinfo=None)


def load_status(paths, approvers=frozenset()):
    """يقرأ تحديثات الحالة من الوزارات. يرجع ({task_id: update}, ملاحظات الجودة)."""
    updates, issues = {}, []
    for p in paths:
        p = Path(p)
        if not p.exists():
            continue
        with p.open(encoding="utf-8-sig", newline="") as f:
            for n, row in enumerate(csv.DictReader(f), 2):
                tid = (row.get("task_id") or "").strip()
                if not tid or tid.startswith("#"):
                    continue
                st = (row.get("status") or "").strip()
                when = _parse_time(row.get("date"))
                if st not in REPORTABLE:
                    issues.append(f"{p.name} سطر {n}: حالة غير مقبولة '{st}' (المقبول: {'، '.join(sorted(REPORTABLE))})")
                    continue
                if when is None:
                    issues.append(f"{p.name} سطر {n}: تاريخ غير صالح '{row.get('date', '')}'")
                    continue
                who = (row.get("reporter") or "").strip()
                if tid.split("-")[-2:-1] == ["C"] and who not in approvers:      # قرار اللجنة: باسم عضو مسجَّل فقط
                    issues.append(f"{p.name} سطر {n}: '{who}' غير مسجَّل بدور activate في inputs/reporters.csv، فلا يُعدّ قراره موافقة ولا رفضاً")
                    continue
                prev = updates.get(tid)
                if prev is None or when >= prev["date"]:
                    updates[tid] = {"status": st, "date": when, "reporter": who,
                                    "note": (row.get("note") or "").strip()}
    return updates, issues


def confirm_hours(cfg, lv):
    """مهلة التأكيد بالساعات إن كان المستوى يحتاج موافقة لجنة التفعيل."""
    return ((cfg["protocols"].get("activation") or {}).get("confirm_within_hours") or {}).get(str(lv))


def approved_level(tasks, gid, hz, cur):
    """أعلى مستوى وافقت عليه لجنة التفعيل ضمن المستوى القائم، أو 0. مصدر الحكم مهمة التأكيد المفتوحة وحدها."""
    return max((t["level"] for t in tasks if t["kind"] == "confirm" and t["closed"] is None and t["status"] == DONE
                and t["gov_id"] == gid and t["hazard_id"] == hz and t["level"] <= cur), default=0)


def _new_tasks(cfg, r, hz, lv, now, kind):
    proto = cfg["protocols"]
    stamp = now.strftime("%Y%m%d%H%M")
    base = {"gov_id": r["id"], "gov": r["name"], "hazard_id": hz, "hazard": cfg["hazards"][hz]["name"],
            "level": lv, "opened": now.isoformat(timespec="minutes"), "status": OPEN, "closed": None}
    out = []
    if kind == "confirm":
        confirm = confirm_hours(cfg, lv)
        act = proto["activation"]
        out.append({**base, "id": f"{r['id']}-{hz}-L{lv}-C-{stamp}", "action": "تأكيد المستوى رسمياً أو رفضه",
                    "lead": act["lead"], "support": act.get("support", []), "within_hours": confirm,
                    "finance": False, "kind": "confirm",
                    "due": (now + timedelta(hours=confirm)).isoformat(timespec="minutes")})
        return out
    for i, a in enumerate(proto["hazards"].get(hz, {}).get("levels", {}).get(str(lv), []), 1):
        out.append({**base, "id": f"{r['id']}-{hz}-L{lv}-{i}-{stamp}", "action": a["do"], "lead": a["lead"],
                    "support": a.get("support", []), "within_hours": a["within_hours"],
                    "finance": bool(a.get("finance")), "kind": "action",
                    "due": (now + timedelta(hours=a["within_hours"])).isoformat(timespec="minutes")})
    return out


def track(data, cfg, tasks, updates, now=None):
    """يحدّث قائمة المهام من المستويات الحالية وتحديثات الحالة. لا يحذف شيئاً من السجل."""
    if "protocols" not in cfg:
        return tasks
    now = now or _parse_time(data["generated"])
    ops = operational(cfg)
    levels = {(r["id"], hz): (h.get("level") or 0, r)
              for r in data["results"] for hz, h in (r.get("hazards") or {}).items() if hz in ops}
    # بيانات آلية منقطعة: المستوى مجهول لا "عادي"، فتبقى المهام مفتوحة حتى تعود البيانات أو تغلقها الجهة
    unknown = {(r["id"], hz) for r in data["results"] for hz, h in (r.get("hazards") or {}).items()
               if h.get("level") is None and not h.get("context_only") and cfg["hazards"].get(hz, {}).get("type") != "manual"}
    active = {}
    for t in tasks:
        if t.get("closed") is None:
            active.setdefault((t["gov_id"], t["hazard_id"], t["level"]), []).append(t)
    # 1) إغلاق مهام المستويات التي لم تعد قائمة
    for (gid, hz, lv), ts in active.items():
        cur = levels.get((gid, hz), (0, None))[0]
        if cur < lv and (gid, hz) not in unknown:
            for t in ts:
                t["closed"] = now.isoformat(timespec="minutes")
                if t["status"] in (OPEN, IN_PROGRESS):
                    t["status"] = CANCELLED
    def standing(gid, hz, lv, kind):
        return any(t["closed"] is None and t["kind"] == kind and (t["gov_id"], t["hazard_id"], t["level"]) == (gid, hz, lv) for t in tasks)

    # 2) مهام التأكيد، ومهام المستويات التي لا تحتاج موافقة (تراكمياً)
    for (gid, hz), (cur, r) in levels.items():
        for lv in range(1, cur + 1):
            kind = "confirm" if confirm_hours(cfg, lv) else "action"
            if not standing(gid, hz, lv, kind):
                tasks.extend(_new_tasks(cfg, r, hz, lv, now, kind))
    # 3) تحديثات الوزارات
    for t in tasks:
        u = updates.get(t["id"])
        if u and t["status"] not in (CANCELLED, NOT_APPROVED):
            t["status"], t["updated"] = u["status"], u["date"].isoformat(timespec="minutes")
            t["reporter"], t["note"] = u["reporter"], u["note"]
            if u["status"] == DONE:
                t["done"] = t["updated"]
    # 4) بوابة الموافقة: إجراءات "إنذار" فأعلى تُفتح بموافقة اللجنة، وتُسحب بغيابها أو بالرفض
    for (gid, hz), (cur, r) in levels.items():
        ok = approved_level(tasks, gid, hz, cur)
        for lv in range(1, cur + 1):
            if confirm_hours(cfg, lv) and lv <= ok and not standing(gid, hz, lv, "action"):
                tasks.extend(_new_tasks(cfg, r, hz, lv, now, "action"))
    for t in tasks:
        if t["kind"] == "action" and t["closed"] is None and confirm_hours(cfg, t["level"]) \
                and t["level"] > approved_level(tasks, t["gov_id"], t["hazard_id"], 3):
            t["closed"] = now.isoformat(timespec="minutes")
            if t["status"] in (OPEN, IN_PROGRESS):
                t["status"] = NOT_APPROVED
    # 5) التأخر
    for t in tasks:
        t["overdue"] = t["closed"] is None and t["status"] in (OPEN, IN_PROGRESS) and now > _parse_time(t["due"])
    return tasks


def kpis(tasks):
    """مؤشرات أداء الاستجابة من سجل المهام."""
    done = [t for t in tasks if t["status"] == DONE and t.get("done")]
    hours = [(_parse_time(t["done"]) - _parse_time(t["opened"])).total_seconds() / 3600 for t in done]
    on_time = [t for t in done if _parse_time(t["done"]) <= _parse_time(t["due"])]
    by_status = {}
    for t in tasks:
        by_status[t["status"]] = by_status.get(t["status"], 0) + 1
    return {
        "total": len(tasks),
        "open": sum(1 for t in tasks if t["closed"] is None and t["status"] in (OPEN, IN_PROGRESS)),
        "overdue": sum(1 for t in tasks if t.get("overdue")),
        "done": len(done),
        "on_time_pct": round(100 * len(on_time) / len(done), 1) if done else None,
        "median_hours_to_done": round(statistics.median(hours), 1) if hours else None,
        "by_status": by_status,
    }


def update(data, cfg, status_paths, store_dir=None, keep=2000, approvers=frozenset()):
    """approvers: معرّفات أعضاء لجنة التفعيل (دور activate في inputs/reporters.csv).
    يقرأ السجل المحفوظ، ويحدّثه، ويحفظه، ويرجع (المهام، المؤشرات، ملاحظات الجودة)."""
    store = Path(store_dir or ROOT / "data")
    store.mkdir(parents=True, exist_ok=True)
    p = store / f"action_tasks{'_demo' if data.get('demo') else ''}.json"
    tasks = json.loads(p.read_text("utf-8")) if p.exists() else []
    updates, issues = load_status(status_paths, approvers)
    known = {t["id"] for t in tasks}
    tasks = track(data, cfg, tasks, updates)
    known |= {t["id"] for t in tasks}
    issues += [f"action_status: مهمة غير معروفة '{tid}'" for tid in sorted(set(updates) - known)]
    tasks = tasks[-keep:]
    p.write_text(json.dumps(tasks, ensure_ascii=False, indent=1), "utf-8")
    return tasks, kpis(tasks), issues

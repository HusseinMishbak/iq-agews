"""قراءة الإدخالات اليدوية من الوزارات (ملف CSV يُحفظ من Excel).

الأعمدة: date, governorate_id, indicator, value, source, reporter, note
واختياري للآفات والأمراض الحيوانية: report_status (suspected | reported | confirmed)، وsubject (الآفة أو المرض
والنوع الحيواني أو المحصول)، وdistrict، وarea_ha. لا تُسجَّل أسماء المربين ولا المزارعين.

الهوية والاعتماد (inputs/reporters.csv: reporter_id, organization, role=enter|approve|activate, active_from, active_to):
- reporter معرّف مسجَّل بدور enter وساري، وإلا رُفض السطر. رمز وظيفي لا اسم شخص.
- approved_by معرّف آخر بدور approve. بدونه يبقى البلاغ معلقاً: مراقبة داخلية كحد أقصى، ولا يمحو بلاغاً معتمداً،
  ولا يدخل الجفاف (vhi وreservoir_pct).
- activate: عضو لجنة التفعيل، وهو وحده من يوافق على مستوى "إنذار" فأعلى في inputs/action_status.csv.
- ملفات الموصلات (inputs/connectors/) هويتها الموصل الذي فعّله المشغّل في الإعداد، بالقيمة connector:<id>.
هذا ضبط إجرائي لا مصادقة تقنية: من يملك الكتابة على الجهاز يستطيع كتابة أي رمز.
يُعتمد آخر قياس صالح لكل محافظة ومؤشر ضمن مدة الصلاحية المحددة في الإعداد.
البلاغات الموضعية (SITE_INDICATORS) يُحفظ آخرها لكل قضاء وموضوع، ثم يُؤخذ أشدها: "لا إصابة" في قضاء لا تمحو إصابة في قضاء آخر.
"""
import csv
import math

from . import districts as DI
from datetime import date, timedelta
from pathlib import Path

MAX_BYTES = 20_000_000
# المدى المقبول لكل مؤشر يدوي. القيمة خارجه تُرفض مع السبب، ولا تُصحَّح آلياً
RANGES = {"ec_dsm": (0, 100, "EC بوحدة dS/m؛ قيمة بالمئات أو الآلاف تعني µS/cm، فتُقسم على 1000 عند المصدر"),
          "pest_level": (0, 3, "0 لا إصابة، 1–3 درجة البلاغ"), "animal_disease_level": (0, 3, "0 لا إصابة، 1–3 درجة البلاغ"),
          "vhi": (0, 1, "VHI كسر بين 0 و1؛ قيمة بين 1 و100 تُقسم على 100 عند المصدر"), "asi": (0, 100, "نسبة مئوية"),
          "reservoir_pct": (0, 120, "نسبة مئوية من حاجة الموسم، لا من السعة"), "sm_pct": (0, 100, "مئين، لا رطوبة حجمية")}

REPORT_STATUS = {"suspected": "اشتباه", "reported": "بلاغ ميداني", "confirmed": "مؤكد"}
ROLES = {"enter", "approve", "activate"}
MANUAL_INDICATORS = {"vhi", "reservoir_pct", "ec_dsm", "pest_level", "animal_disease_level"}   # غيرها يُحسب آلياً
GRADES = {"pest_level", "animal_disease_level"}                                                # درجات صحيحة 0–3
LOW_IS_WORSE = {"vhi", "reservoir_pct"}
OPTIONAL = ("approved_by", "subject", "district", "area_ha")
SITE_INDICATORS = {"ec_dsm", "pest_level", "animal_disease_level"}  # الأعلى أسوأ، والقيمة تخص موقعها


def severity(ind, rec):
    """الشدة الفعلية. الاشتباه لا يتجاوز 1، فلا يحجب إصابة مؤكدة أدنى درجة."""
    suspected = ind != "ec_dsm" and rec["report_status"] == "suspected"
    if rec.get("pending"):
        return (min(rec["value"], 2 if ind == "ec_dsm" else 1), False, rec["date"])      # ما يعادل "مراقبة"
    return (min(rec["value"], 1) if suspected else rec["value"], rec["report_status"] == "confirmed", rec["date"])

REQUIRED = ["date", "governorate_id", "indicator", "value", "source", "reporter"]


def load_reporters(path, today=None):
    """{(المعرّف، الدور)} السارية اليوم. ملف غائب أو تالف: لا أحد مخوّل."""
    today, out = (today or date.today()).isoformat(), set()
    path = Path(path)
    if not path.exists():
        return out
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rid, role, start, end = ((row.get(k) or "").strip() for k in ("reporter_id", "role", "active_from", "active_to"))
            if not rid or rid.startswith("#") or role not in ROLES:
                continue
            try:
                ok = date.fromisoformat(start).isoformat() <= today and (not end or today <= date.fromisoformat(end).isoformat())
            except ValueError:
                ok = False
            if ok:
                out.add((rid, role))
    return out


def _worse(ind, a, b):
    """هل a أشد من b عند تعارض قيمتين لليوم نفسه؟"""
    return a["value"] < b["value"] if ind in LOW_IS_WORSE else severity(ind, a) > severity(ind, b)


def load(paths, gov_ids, valid_inds, validity_days, today=None, reporters=frozenset()):
    today = today or date.today()
    latest, issues, rows_read = {}, [], 0
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        if path.stat().st_size > MAX_BYTES:
            issues.append(f"{path.name}: الملف أكبر من الحد المسموح ({MAX_BYTES // 1_000_000} MB)، ولم يُقرأ")
            continue
        expired = 0
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            miss = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
            if miss:
                issues.append(f"{path.name}: أعمدة ناقصة {miss}")
                continue
            for n, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values()):
                    continue
                rows_read += 1
                where = f"{path.name} سطر {n}"
                try:
                    d = date.fromisoformat(row["date"].strip())
                except ValueError:
                    issues.append(f"{where}: تاريخ غير صالح '{row['date']}' (الصيغة YYYY-MM-DD)")
                    continue
                g, ind = row["governorate_id"].strip(), row["indicator"].strip()
                if g not in gov_ids:
                    issues.append(f"{where}: محافظة غير معروفة '{g}'")
                    continue
                if ind not in valid_inds:
                    issues.append(f"{where}: مؤشر غير معروف '{ind}'")
                    continue
                if ind not in MANUAL_INDICATORS:
                    issues.append(f"{where}: {ind} يُحسب آلياً ولا يُدخل يدوياً، فلم يُستخدم")
                    continue
                try:
                    v = float(row["value"])
                except ValueError:
                    issues.append(f"{where}: قيمة غير رقمية '{row['value']}'")
                    continue
                if not math.isfinite(v):  # nan يمر من كل مقارنة فيبدو "عادياً"
                    issues.append(f"{where}: قيمة غير محدودة '{row['value']}'")
                    continue
                lo, hi, hint = RANGES.get(ind, (-math.inf, math.inf, ""))
                if not lo <= v <= hi:
                    issues.append(f"{where}: {ind} = {v:g} خارج المدى {lo}–{hi} ({hint})")
                    continue
                if ind in GRADES and v != int(v):
                    issues.append(f"{where}: {ind} درجة صحيحة من 0 إلى 3، لا {v:g}")
                    continue
                if d > today:
                    issues.append(f"{where}: تاريخ في المستقبل")
                    continue
                if today - d > timedelta(days=validity_days.get(ind, 30)):
                    expired += 1  # منتهي الصلاحية: لا يدخل في القرار
                    continue
                who, ok_by = (row["reporter"] or "").strip(), (row.get("approved_by") or "").strip()
                connector = who.startswith("connector:") and path.parent.name == "connectors"
                if not connector and (who, "enter") not in reporters:
                    issues.append(f"{where}: المُدخِل '{who or 'فارغ'}' غير مسجَّل أو غير سارٍ في inputs/reporters.csv، فرُفض السطر")
                    continue
                pending = not connector and not (ok_by and ok_by != who and (ok_by, "approve") in reporters)
                if pending:
                    use = "لا يدخل الجفاف" if ind in LOW_IS_WORSE else "مراقبة داخلية كحد أقصى"
                    issues.append(f"{where}: بانتظار اعتماد شخص ثانٍ مخوّل (approved_by): {use}")
                    if ind in LOW_IS_WORSE:
                        continue
                st = (row.get("report_status") or "").strip().lower()
                if st and st not in REPORT_STATUS:
                    issues.append(f"{where}: حالة بلاغ غير مقبولة '{st}' (المقبول: {'، '.join(REPORT_STATUS)})")
                    continue
                # القضاء يُطابق مع جدول OCHA ضمن محافظته. لا يُغيَّر النص المكتوب؛ يُضاف الاسم الإنجليزي والرمز.
                # اسم بلا مطابقة يُقبل كما كُتب مع ملاحظة جودة. الإحداثيات (محطات الموصلات) لا تُطابق.
                dist, dist_rec = (row.get("district") or "").strip(), None
                if dist and DI.ARABIC.search(dist):
                    dist_rec, why = DI.match(g, dist)
                    if why:
                        issues.append(f"{where}: {why} (يُقبل البلاغ، ويظهر الاسم كما كُتب)")
                # بلاغ بلا قضاء ولا موضوع موقع قائم بذاته: لا يلغي بلاغات الأقضية. القضاء المطابق يُعرَّف برمزه
                site = ((dist_rec["pcode"] if dist_rec else " ".join(dist.split()).casefold()),
                        " ".join((row.get("subject") or "").split()).casefold()) if ind in SITE_INDICATORS else ()
                key = (g, ind, site, pending)
                rec = {"date": d, "value": v, "source": row["source"], "reporter": who, "note": row.get("note", ""),
                       "file": path.name, "report_status": st or None, **({"pending": True} if pending else {}),
                       **{k: row[k].strip() for k in OPTIONAL if (row.get(k) or "").strip()},
                       **({"district_en": dist_rec["en"], "district_pcode": dist_rec["pcode"]} if dist_rec else {})}
                old = latest.get(key)
                if old and old["date"] == d and old["value"] != v:
                    issues.append(f"{where}: تعارض بين {old['value']:g} و{v:g} لليوم والموقع نفسيهما، واعتُمدت الأشد")
                    if not _worse(ind, rec, old):
                        continue
                if not old or d >= old["date"]:
                    latest[key] = rec
        if expired:
            issues.append(f"{path.name}: أسطر منتهية الصلاحية لم تدخل القرار: {expired}")
    worst = {}
    for (g, ind, site, pending), rec in latest.items():
        approved = latest.get((g, ind, site, False))
        if pending and approved and approved["date"] >= rec["date"]:
            continue  # بلاغ معتمد أحدث للموقع نفسه
        if (g, ind) not in worst or severity(ind, rec) > severity(ind, worst[g, ind]):
            worst[g, ind] = rec
    return worst, issues, rows_read

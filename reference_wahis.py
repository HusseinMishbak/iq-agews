#!/usr/bin/env python3
"""سجل مرجعي لأحداث الأمراض الحيوانية في العراق من WAHIS (المنظمة العالمية لصحة الحيوان). قياس وتوثيق فقط.

  python3 reference_wahis.py     # يكتب config/animal_disease_reference.json

المصدر: واجهة WAHIS العامة (wahis.woah.org)، الإخطارات الفورية وتقارير المتابعة. شروط استخدام WAHIS تسمح بالاستعمال
  مع ذكر WOAH مصدراً، وبيان أي تعديل، وإخلاء مسؤولية WOAH عن دقة البيانات (الحقل "terms" في الناتج). الواجهة غير موثّقة
  رسمياً، فقد تتغير دون إشعار.
لا يغيّر هذا أي قاعدة: مستوى الأمراض الحيوانية في المنظومة درجة يضعها المبلِّغ (agews/manual.py). السجل مرجع لمراجعة
  البلاغات لاحقاً، ولقياس هل تُبلَّغ المنظومة بالأحداث التي أبلغ بها العراق دولياً.
"""
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from agews import net

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "animal_disease_reference.json"
API = "https://wahis.woah.org/api/v1/pi"
UA = "IQ-AgEWS/reference"
IRAQ = "IRQ"


def post(path, body):
    return net.with_retry(lambda: net.request(f"{API}/{path}", params={"language": "en"}, json_body=body, method="POST", ua=UA)).json()


def get(path):
    return net.with_retry(lambda: net.request(f"{API}/{path}", params={"language": "en"}, ua=UA)).json()


def country_id(countries, iso=IRAQ):
    return next(c["areaId"] for c in countries if c.get("isoCode") == iso)


def events(area, fetch=post, page=200):
    """[{تقرير}] لكل تقارير العراق، صفحة بعد صفحة."""
    out, n = [], 0
    while True:
        body = {"eventIds": [], "reportIds": [], "countries": [area], "firstDiseases": [], "secondDiseases": [], "typeStatuses": [],
                "reasons": [], "eventStatuses": [], "reportTypes": [], "reportStatuses": [], "eventStartDate": None,
                "submissionDate": None, "animalTypes": [], "sortColumn": "submissionDate", "sortOrder": "desc",
                "pageSize": page, "pageNumber": n}
        r = fetch("event/filtered-list", body)
        out += r.get("list", [])
        if len(out) >= r.get("totalSize", 0) or not r.get("list"):
            return out
        n += 1


def summarise(reports):
    """أحداث فريدة وملخص حسب المرض وشهر البداية. القائمة العامة تعطي آخر تقرير لكل حدث، فلا يُحسب منها تأخر الإبلاغ."""
    by_event = {}
    for r in sorted(reports, key=lambda x: x.get("submissionDate") or ""):
        e = by_event.setdefault(r["eventId"], {"event_id": r["eventId"], "start": (r.get("eventStartDate") or "")[:10],
                                               "disease": r.get("disease"), "subtype": r.get("subType"), "reason": r.get("reason"),
                                               "latest_report": (r.get("submissionDate") or "")[:10], "reports_listed": 0})
        e["reports_listed"] += 1
        e["latest_report"] = max(e["latest_report"], (r.get("submissionDate") or "")[:10])
        e["status"] = r.get("eventStatus")
    ev = sorted(by_event.values(), key=lambda e: e["start"])
    return {"events": ev,
            "by_disease": dict(Counter(e["disease"] for e in ev).most_common()),
            "by_start_month": {f"{m:02d}": sum(e["start"][5:7] == f"{m:02d}" for e in ev) for m in range(1, 13)},
            "by_reason": dict(Counter(e["reason"] for e in ev).most_common())}


def main():
    area = country_id(get("country/list"))
    s = summarise(events(area))
    out = {"_note": "أحداث الأمراض الحيوانية في العراق كما أبلغ بها العراق WOAH (WAHIS). مرجع لا يغيّر قاعدة. يولّده reference_wahis.py.",
           "generated": date.today().isoformat(), "source": "WOAH WAHIS public interface (wahis.woah.org)، immediate notifications and follow-up reports",
           "terms": "WOAH bears no responsibility for the integrity or accuracy of the data contained herein. Source: WOAH WAHIS (https://wahis.woah.org); events grouped and summarised by IQ-AgEWS.",
           **s}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("أحداث", len(s["events"]))
    print(s["by_disease"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

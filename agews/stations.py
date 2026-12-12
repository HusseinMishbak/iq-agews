"""محطات رصد عامة (NOAA) مرجعاً مستقلاً للتحقق: GSOD اليومي حتى آب 2025، وGHCNh الساعي للمطارات بعده.

للتحقق فقط، ولا تدخل القرار. ليست السجل الرسمي لهيئة الأنواء الجوية. الأعلى من قراءات ساعية أو كل 3 ساعات
قد يقل عن العظمى الحقيقية بنحو درجة.
"""
import csv
import io
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from . import net

ROOT = Path(__file__).resolve().parent.parent
GSOD = "https://www.ncei.noaa.gov/data/global-summary-of-the-day/access/{y}/{s}.csv"
GHCNH = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/{y}/psv/GHCNh_{s}_{y}.psv"
MIN_REPORTS = 8             # تقارير اليوم في GSOD
MIN_HOURS = 20              # ساعات مختلفة في اليوم المحلي لـGHCNh
PHYSICAL = (-30, 56)        # خارجها خطأ قياس في العراق
BAD_QC = {"2", "3", "6", "7"}   # رموز ISD: مشكوك فيه أو خاطئ
UTC = timedelta(hours=3)


def _ok(v):
    return PHYSICAL[0] <= v <= PHYSICAL[1]


def parse_gsod(text):
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        x, n = float(r["MAX"]), float(r["MIN"])
        if x > 900 or n > 900 or int(r["TEMP_ATTRIBUTES"]) < MIN_REPORTS:
            continue
        x, n = round((x - 32) / 1.8, 1), round((n - 32) / 1.8, 1)
        if _ok(x) and _ok(n) and x >= n:
            out[r["DATE"]] = (x, n)
    return out


def parse_ghcnh(text):
    days = {}
    for r in csv.DictReader(io.StringIO(text), delimiter="|"):
        if not r["temperature"] or (r.get("temperature_Quality_Code") or "") in BAD_QC or not _ok(float(r["temperature"])):
            continue
        t = datetime.fromisoformat(r["DATE"]) + UTC
        days.setdefault(t.date().isoformat(), []).append((t.hour, float(r["temperature"])))
    return {d: (max(v for _, v in h), min(v for _, v in h)) for d, h in days.items() if len({x for x, _ in h}) >= MIN_HOURS}


def load(kind, gov_id, years, cache, offline=False, get=None, config=None):
    """{يوم: (عظمى، صغرى)} من المخزن، ويُجلب الناقص. سنة غير منشورة (404) تُتجاوز."""
    sid = (config or json.loads((ROOT / "config/stations_noaa.json").read_text("utf-8")))["stations"].get(gov_id, {}).get(kind)
    out = {}
    if not sid:
        return out
    cache = Path(cache)
    for y in years:
        p = cache / f"station_{kind}_{sid}_{y}.json"
        if p.exists() and (offline or y < date.today().year):      # السنة الجارية تُعاد، فهي ناقصة
            out.update({d: tuple(v) for d, v in json.loads(p.read_text("utf-8")).items()})
            continue
        if offline:
            continue
        url = (GSOD if kind == "gsod" else GHCNH).format(y=y, s=sid)
        try:
            text = get(url) if get else net.with_retry(lambda: net.request(url)).text()
        except net.HttpError as e:
            if e.code != 404:
                raise
            text = None
        part = (parse_gsod if kind == "gsod" else parse_ghcnh)(text) if text else {}
        cache.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(part), "utf-8")
        out.update(part)
    return out

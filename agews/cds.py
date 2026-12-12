"""موصل Copernicus Climate Data Store (CDS) بلا مكتبات خارجية.

يستخدم مجموعتي السلاسل الزمنية النقطية (CSV):
- reanalysis-era5-land-timeseries  (9 كم، 1950–الآن)
- reanalysis-era5-single-levels-timeseries (31 كم، 1940–الآن)

المفتاح يُقرأ من متغير البيئة CDSAPI_KEY أو من ~/.cdsapirc (صيغة cdsapi الرسمية).
لا يُطبع المفتاح ولا يُكتب في أي ملف من ملفات المشروع.

مسار الطلب في واجهة CDS الحالية (OGC API Processes):
  POST /retrieve/v1/processes/{dataset}/execution  → jobID
  GET  /retrieve/v1/jobs/{jobID}                    → status: accepted|running|successful|failed
  GET  /retrieve/v1/jobs/{jobID}/results            → asset.value.href (رابط التنزيل)
"""
import io
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_URL = "https://cds.climate.copernicus.eu/api"
UA = "IQ-AgEWS-cds/0.1"


class CDSError(RuntimeError):
    pass


def credentials(env=None, rc_path=None):
    """(url, key) من البيئة أولاً ثم ~/.cdsapirc. None إن لم يُضبط شيء."""
    env = os.environ if env is None else env
    if env.get("CDSAPI_KEY"):
        return env.get("CDSAPI_URL", DEFAULT_URL).rstrip("/"), env["CDSAPI_KEY"].strip()
    p = Path(rc_path) if rc_path else Path.home() / ".cdsapirc"
    if not p.exists():
        return None
    cfg = {}
    for line in p.read_text("utf-8").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            cfg[k.strip()] = v.strip()
    if not cfg.get("key"):
        return None
    return cfg.get("url", DEFAULT_URL).rstrip("/"), cfg["key"]


class Client:
    def __init__(self, url, key, opener=None, sleep=time.sleep, timeout=120):
        if not url.startswith("https://"):
            raise CDSError("يُسمح بـ https فقط")
        self.url, self._key = url, key
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=timeout,
                                                                    context=ssl.create_default_context()))
        self.sleep = sleep

    def __repr__(self):  # لا يظهر المفتاح في السجلات
        return f"cds.Client({self.url})"

    def _req(self, path_or_url, body=None, auth=True):
        url = path_or_url if path_or_url.startswith("https://") else f"{self.url}{path_or_url}"
        headers = {"User-Agent": UA, "Accept": "application/json"}
        if auth:
            headers["PRIVATE-TOKEN"] = self._key
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            with self._open(urllib.request.Request(url, data=data, headers=headers)) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            msg = e.read(600).decode("utf-8", "ignore")
            try:
                d = json.loads(msg)
                msg = d.get("traceback") or d.get("detail") or d.get("title") or msg
            except ValueError:
                pass
            if e.code in (401, 403) and "licen" in str(msg).lower():
                raise CDSError(f"HTTP {e.code}: يجب قبول ترخيص المجموعة في موقع CDS أولاً – {msg}") from e
            raise CDSError(f"HTTP {e.code}: {msg}") from e

    def submit(self, dataset, inputs):
        d = json.loads(self._req(f"/retrieve/v1/processes/{dataset}/execution", {"inputs": inputs}))
        if "jobID" not in d:
            raise CDSError(f"استجابة غير متوقعة عند الإرسال: {str(d)[:200]}")
        return d["jobID"]

    def wait(self, job_id, max_wait=1800, log=print):
        delay, waited, last = 3, 0, None
        while waited <= max_wait:
            d = json.loads(self._req(f"/retrieve/v1/jobs/{job_id}"))
            status = d.get("status")
            if status != last:
                log(f"    CDS {job_id[:8]}: {status}")
                last = status
            if status == "successful":
                return d
            if status in ("failed", "rejected", "dismissed", "deleted"):
                raise CDSError(f"فشل الطلب في CDS ({status}): {self._failure_reason(job_id)}")
            self.sleep(delay)
            waited += delay
            delay = min(delay * 2, 60)
        raise CDSError(f"انتهت مهلة الانتظار ({max_wait} ث) للطلب {job_id}")

    def _failure_reason(self, job_id):
        """سبب الفشل من نقطة النتائج (traceback مختصر)، مثل MultiAdaptorNoDataError."""
        try:
            self._req(f"/retrieve/v1/jobs/{job_id}/results")
            return "غير معروف"
        except CDSError as e:
            return str(e)[:300]
        except Exception:  # noqa: BLE001 – السبب معلومة إضافية فقط
            return "غير معروف"

    def result_href(self, job_id):
        d = json.loads(self._req(f"/retrieve/v1/jobs/{job_id}/results"))
        href = ((d.get("asset") or {}).get("value") or {}).get("href")
        if not href:
            raise CDSError("لا رابط تنزيل في نتيجة الطلب")
        return href

    def retrieve(self, dataset, inputs, log=print, max_wait=1800):
        """يرسل الطلب، ينتظر، وينزّل الملف. يعيد البايتات."""
        job = self.submit(dataset, inputs)
        self.wait(job, max_wait=max_wait, log=log)
        href = self.result_href(job)
        if not href.startswith("https://"):
            raise CDSError("رابط التنزيل ليس https")
        return self._req(href, auth=False)


def csv_texts(payload):
    """CDS يعيد CSV مباشرة أو داخل ZIP. يعيد قائمة (اسم الملف، النص)."""
    if payload[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            return [(n, z.read(n).decode("utf-8")) for n in z.namelist() if n.lower().endswith(".csv")]
    return [("data.csv", payload.decode("utf-8"))]

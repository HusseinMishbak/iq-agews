"""عميل HTTP واحد لكل مصادر المنظومة. مكتبة Python القياسية فقط.

قواعد ثابتة لكل طلب، لا تُعطَّل من المستدعي:
- https فقط، والتحقق من شهادة TLS إلزامي. لشهادة حكومية خاصة: ca_bundle (ملف CA رسمي)، لا تجاوز.
- User-Agent معرّف، ومهلة لكل طلب.

سياسة الإعادة الموحدة (retry):
- 429 و503: تُحترم Retry-After (بحد أقصى). الحد اليومي ("daily") لا ينفع معه الانتظار: يُوقف المضيف حتى نهاية التشغيل.
- أخطاء 5xx الأخرى وانقطاع الاتصال والمهلة: إعادة بتأخير متزايد.
- 4xx الأخرى وأخطاء TLS: لا إعادة، لأنها لا تتغير بالانتظار.
- لا تُعاد أخطاء البرمجة أو التحليل، فلا تختفي خلف إعادات صامتة.

الاستثناء الموثق: nogp.py يستخدم curl بمخزن شهادات النظام (docs/NATIONAL_DATA_GATEWAY.md).
"""
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "IQ-AgEWS"
MAX_WAIT = 120          # ثانية: أقصى انتظار لطلب واحد بعد 429
_BLOCKED = {}           # المضيف → سبب الإيقاف (لهذه العملية فقط)


class HttpError(RuntimeError):
    """فشل الطلب. code: حالة HTTP إن وُجدت؛ kind: http | tls | dns | timeout | unreachable | invalid."""

    def __init__(self, msg, code=None, body=b"", headers=None, kind="http"):
        super().__init__(msg)
        self.code, self.body, self.headers, self.kind = code, body, headers or {}, kind


class TLSError(HttpError):
    pass


class RateLimited(HttpError):
    """تجاوز حد الطلبات. الحد اليومي يوقف المضيف حتى نهاية التشغيل."""


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict = field(default_factory=dict)

    @property
    def content_type(self):
        return self.headers.get("Content-Type", "")

    def json(self):
        return json.loads(self.body.decode("utf-8-sig"))

    def text(self):
        return self.body.decode("utf-8-sig", "replace")


def build_url(url, params=None, safe=""):
    if params:
        url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params, safe=safe)}"
    return url


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """رأس Authorization لا يُرسل إلى مضيف آخر عند إعادة التوجيه (urllib ينسخه افتراضياً)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        a, b = urllib.parse.urlparse(req.full_url), urllib.parse.urlparse(newurl)
        if new is not None and (a.scheme, a.netloc) != (b.scheme, b.netloc):
            new.headers.pop("Authorization", None)
        return new


def default_opener(timeout, ca_bundle=None):
    ctx = ssl.create_default_context(cafile=str(ROOT / ca_bundle) if ca_bundle else None)
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx), _SafeRedirect)

    def op(req):
        return opener.open(req, timeout=timeout)
    op.context = ctx
    return op


def _reason(body):
    text = body.decode("utf-8", "ignore") if isinstance(body, bytes) else str(body)
    try:
        return str(json.loads(text).get("reason") or text)[:200]
    except (ValueError, AttributeError):
        return text[:200]


def retry_after(headers, cap=MAX_WAIT):
    """Retry-After بالثواني فقط؛ الصيغة التاريخية نادرة هنا فتُهمل."""
    ra = (headers or {}).get("Retry-After") if headers else None
    return min(int(ra), cap) if ra and str(ra).strip().isdigit() else None


def request(url, params=None, data=None, json_body=None, headers=None, method=None, timeout=120,
            ca_bundle=None, ua=UA, opener=None, max_bytes=None, safe=""):
    """طلب واحد بلا إعادة. يرفع HttpError بأنواعه، ويعيد Response."""
    full = build_url(url, params, safe)
    host = urllib.parse.urlparse(full).netloc
    if not full.lower().startswith("https://"):
        raise HttpError(f"يُسمح بـ https فقط: {full.split('?')[0]}", kind="invalid")
    if host in _BLOCKED:
        raise RateLimited(f"{host}: موقوف في هذا التشغيل – {_BLOCKED[host]}", code=429)
    h = {"User-Agent": ua, "Accept": "application/json, text/csv, text/html, */*", **(headers or {})}
    if json_body is not None:
        data = json.dumps(json_body).encode()
        h.setdefault("Content-Type", "application/json")
    elif isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(full, data=data, headers=h, method=method)
    open_ = opener or default_opener(timeout, ca_bundle)
    try:
        with open_(req) as r:
            body = r.read(max_bytes) if max_bytes else r.read()
            return Response(getattr(r, "status", 200) or 200, body, dict(getattr(r, "headers", {}) or {}))
    except urllib.error.HTTPError as e:
        body = e.read(5000) if hasattr(e, "read") else b""
        hdrs = dict(e.headers or {}) if getattr(e, "headers", None) else {}
        cls = RateLimited if e.code == 429 else HttpError
        raise cls(f"HTTP {e.code} from {host}: {_reason(body)}", code=e.code, body=body, headers=hdrs) from e
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise TLSError(f"فشل التحقق من شهادة TLS لـ {host} ({getattr(reason, 'verify_message', None) or reason}). لا يُتجاوز هذا الفحص.",
                           kind="tls") from e
        if isinstance(reason, ssl.SSLError):
            raise TLSError(f"TLS: {reason}", kind="tls") from e
        if isinstance(reason, socket.gaierror):
            raise HttpError(f"DNS: {reason}", kind="dns") from e
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise HttpError(f"مهلة: {reason}", kind="timeout") from e
        raise HttpError(f"تعذر الاتصال بـ {host}: {reason}", kind="unreachable") from e
    except (TimeoutError, socket.timeout) as e:
        raise HttpError(f"مهلة: {e}", kind="timeout") from e


def with_retry(fn, retries=3, sleep=time.sleep, host=None, log=print, backoff=5, daily_stops=True):
    """يعيد fn() وفق السياسة الموحدة. host: لإيقاف المضيف عند الحد اليومي."""
    for attempt in range(retries):
        try:
            return fn()
        except RateLimited as e:
            reason = _reason(e.body)
            if host and (attempt == retries - 1 or (daily_stops and "daily" in reason.lower())):
                if daily_stops:
                    _BLOCKED[host] = reason
                raise
            if attempt == retries - 1:
                raise
            wait = retry_after(e.headers) or min(30 * (attempt + 1), MAX_WAIT)
            log(f"    حد الطلبات (429)، انتظار {wait} ث...")
            sleep(wait)
        except TLSError:
            raise
        except HttpError as e:
            transient = e.kind in ("unreachable", "timeout", "dns") or (e.code is not None and e.code >= 500)
            if not transient or attempt == retries - 1:
                raise
            sleep(retry_after(e.headers) or backoff * (attempt + 1))
    raise HttpError("لا محاولات")      # retries < 1


def get_json(url, params=None, retries=3, sleep=time.sleep, opener=None, timeout=120, ua=UA, safe="", log=print, **kw):
    host = urllib.parse.urlparse(url).netloc
    return with_retry(lambda: request(url, params, opener=opener, timeout=timeout, ua=ua, safe=safe, **kw).json(),
                      retries=retries, sleep=sleep, host=host, log=log)

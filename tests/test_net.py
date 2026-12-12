"""عميل HTTP الموحد: https فقط، وأنواع الأخطاء، وسياسة الإعادة، وإيقاف المضيف عند الحد اليومي. بلا شبكة."""
import io
import json
import socket
import ssl
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import net  # noqa: E402


class Resp(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(body)
        self.status, self.headers = status, headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, body=b"", headers=None):
    return urllib.error.HTTPError("https://h.test/x", code, "err", headers or {}, io.BytesIO(body))


def scripted(*steps):
    calls = []

    def opener(req):
        calls.append(req)
        s = steps[min(len(calls), len(steps)) - 1]
        if isinstance(s, Exception):
            raise s
        return s
    opener.calls = calls
    return opener


class RequestTest(unittest.TestCase):
    def setUp(self):
        net._BLOCKED.clear()
        self.addCleanup(net._BLOCKED.clear)

    def test_https_only(self):
        with self.assertRaises(net.HttpError) as e:
            net.request("http://h.test/x", opener=scripted(Resp(b"{}")))
        self.assertEqual(e.exception.kind, "invalid")

    def test_headers_params_and_json(self):
        op = scripted(Resp(b'{"a": 1}', headers={"Content-Type": "application/json"}))
        r = net.request("https://h.test/x", {"q": "a,b"}, json_body={"k": 1}, ua="IQ-AgEWS-test", opener=op, safe=",")
        req = op.calls[0]
        self.assertEqual(req.full_url, "https://h.test/x?q=a,b")
        self.assertEqual(req.get_header("User-agent"), "IQ-AgEWS-test")
        self.assertEqual(json.loads(req.data), {"k": 1})
        self.assertEqual((r.json(), r.content_type), ({"a": 1}, "application/json"))

    def test_error_kinds(self):
        cases = [(urllib.error.URLError(ssl.SSLCertVerificationError(1, "x")), net.TLSError, "tls"),
                 (urllib.error.URLError(socket.gaierror("no host")), net.HttpError, "dns"),
                 (urllib.error.URLError(ConnectionRefusedError("refused")), net.HttpError, "unreachable"),
                 (TimeoutError("slow"), net.HttpError, "timeout"),
                 (http_error(404, b"missing"), net.HttpError, "http"),
                 (http_error(429, b"{}"), net.RateLimited, "http")]
        for exc, cls, kind in cases:
            with self.assertRaises(cls) as e:
                net.request("https://h.test/x", opener=scripted(exc))
            self.assertEqual(e.exception.kind, kind, exc)

    def test_cert_check_cannot_be_disabled(self):
        # لا خيار لتعطيل الفحص: السياق الافتراضي يتحقق من الشهادة واسم المضيف
        ctx = net.default_opener(10).context
        self.assertEqual((ctx.verify_mode, ctx.check_hostname), (ssl.CERT_REQUIRED, True))


class RetryTest(unittest.TestCase):
    def setUp(self):
        net._BLOCKED.clear()
        self.addCleanup(net._BLOCKED.clear)

    def call(self, op, **kw):
        sleeps = []
        out = net.with_retry(lambda: net.request("https://h.test/x", opener=op).json(), sleep=sleeps.append,
                             host="h.test", log=lambda m: None, **kw)
        return out, sleeps

    def test_transient_errors_are_retried(self):
        op = scripted(http_error(503), urllib.error.URLError(ConnectionResetError()), Resp(b'{"ok": 1}'))
        out, sleeps = self.call(op)
        self.assertEqual((out, len(op.calls), sleeps), ({"ok": 1}, 3, [5, 10]))

    def test_client_and_tls_errors_are_not_retried(self):
        for exc in (http_error(404), urllib.error.URLError(ssl.SSLCertVerificationError(1, "x"))):
            op = scripted(exc, Resp(b"{}"))
            with self.assertRaises(net.HttpError):
                self.call(op)
            self.assertEqual(len(op.calls), 1)

    def test_programming_errors_are_not_retried(self):
        op = scripted(Resp(b"not json"), Resp(b"{}"))
        with self.assertRaises(ValueError):
            self.call(op)
        self.assertEqual(len(op.calls), 1)

    def test_retry_after_and_daily_limit(self):
        op = scripted(http_error(429, b'{"reason": "Minutely limit"}', {"Retry-After": "7"}), Resp(b"{}"))
        _, sleeps = self.call(op)
        self.assertEqual(sleeps, [7])
        op = scripted(http_error(429, b'{"reason": "Daily API request limit exceeded"}'))
        with self.assertRaises(net.RateLimited):
            self.call(op)
        self.assertIn("h.test", net._BLOCKED)
        with self.assertRaises(net.RateLimited):                           # لا يُرسل طلب آخر لنفس المضيف
            net.request("https://h.test/y", opener=op)
        self.assertEqual(len(op.calls), 1)


class LocalTlsTest(unittest.TestCase):
    """خادم HTTPS محلي بشهادة ذاتية التوقيع: العميل يرفضها، ويقبلها فقط إن وُثق بملف CA صريح."""

    @classmethod
    def setUpClass(cls):
        import http.server
        import shutil
        import subprocess
        import tempfile
        import threading
        if not shutil.which("openssl"):
            raise unittest.SkipTest("openssl غير متوفر")
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(d / "k.pem"),
                        "-out", str(d / "c.pem"), "-days", "1", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok": true}')

            def log_message(self, *a):
                pass
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(d / "c.pem", d / "k.pem")
        cls.srv.socket = ctx.wrap_socket(cls.srv.socket, server_side=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"https://127.0.0.1:{cls.srv.server_address[1]}/x"
        cls.cert = d / "c.pem"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def test_untrusted_certificate_is_refused(self):
        with self.assertRaises(net.TLSError):
            net.request(self.url, timeout=10)

    def test_explicit_ca_bundle_is_the_only_way_in(self):
        import os                                                          # ca_bundle نسبي لجذر المشروع
        ca = os.path.relpath(self.cert, net.ROOT)
        self.assertEqual(net.request(self.url, timeout=10, ca_bundle=ca).json(), {"ok": True})


class CallersTest(unittest.TestCase):
    """الوحدات المنقولة إلى العميل الموحد تحتفظ بواجهاتها وأنواع أخطائها."""

    def test_source_probe_labels_and_failure_categories(self):
        from agews import source_probe as SP
        self.assertEqual(SP.AVAILABILITY["auth_required"], "يتطلب مصادقة")            # قاموس التسميات سليم
        cases = [(http_error(401), "auth_required"), (http_error(429), "rate_limited"),
                 (urllib.error.URLError(ssl.SSLCertVerificationError(1, "x")), "tls_error"),
                 (urllib.error.URLError(socket.gaierror("x")), "dns_error")]
        for exc, av in cases:
            self.assertEqual(SP.fetch("https://h.test/x", opener=scripted(exc)).availability, av)
        self.assertEqual(SP.fetch("http://h.test/x").availability, "invalid_response")
        self.assertEqual(SP.fetch("https://h.test/x", opener=scripted(Resp(b"", status=204))).availability, "empty")

    def test_connectors_keep_their_error_type_and_tls_message(self):
        from agews import connectors as C
        with self.assertRaisesRegex(C.ConnectorError, "https فقط"):
            C.http_get("http://h.test/x")
        with self.assertRaisesRegex(C.ConnectorError, "لا يُتجاوز هذا الفحص"):
            C.http_get("https://h.test/x", opener=scripted(urllib.error.URLError(ssl.SSLCertVerificationError(1, "expired"))))
        body, ctype = C.http_get("https://h.test/x", opener=scripted(Resp(b"a,b\n1,2", headers={"Content-Type": "text/csv"})))
        self.assertEqual((body, ctype), (b"a,b\n1,2", "text/csv"))

    def test_no_module_opens_connections_outside_the_shared_client(self):
        import re as _re
        allowed = {"net.py", "nogp.py"}       # nogp: curl بمخزن شهادات النظام، موثق
        offenders = [p.name for p in [*(ROOT / "agews").glob("*.py"), *ROOT.glob("*.py")]
                     if p.name not in allowed and _re.search(r"urlopen\(|http\.client|requests\.", p.read_text("utf-8"))]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()

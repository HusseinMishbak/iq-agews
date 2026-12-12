"""موصل CDS: بلا شبكة وبلا مفتاح حقيقي."""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import cds  # noqa: E402

FAKE_KEY = "00000000-0000-0000-0000-000000000000"


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def scripted(responses, seen):
    """opener يعيد الردود بالترتيب ويسجل الطلبات."""
    it = iter(responses)

    def opener(req):
        seen.append(req)
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return Resp(r if isinstance(r, bytes) else json.dumps(r).encode())
    return opener


class CredentialsTest(unittest.TestCase):
    def test_env_first(self):
        self.assertEqual(cds.credentials({"CDSAPI_KEY": FAKE_KEY}, rc_path="/nonexistent"),
                         (cds.DEFAULT_URL, FAKE_KEY))

    def test_rc_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rc"
            p.write_text(f"url: https://cds.climate.copernicus.eu/api\nkey: {FAKE_KEY}\n", "utf-8")
            self.assertEqual(cds.credentials({}, rc_path=p), ("https://cds.climate.copernicus.eu/api", FAKE_KEY))

    def test_missing(self):
        self.assertIsNone(cds.credentials({}, rc_path="/nonexistent"))

    def test_key_not_in_repr(self):
        self.assertNotIn(FAKE_KEY, repr(cds.Client(cds.DEFAULT_URL, FAKE_KEY)))

    def test_https_only(self):
        with self.assertRaises(cds.CDSError):
            cds.Client("http://example.test/api", FAKE_KEY)


class RetrieveTest(unittest.TestCase):
    def test_submit_wait_download(self):
        seen, sleeps = [], []
        responses = [{"jobID": "abc12345"}, {"status": "accepted"}, {"status": "running"}, {"status": "successful"},
                     {"asset": {"value": {"href": "https://download.test/f.csv"}}}, b"time,x\n2026-01-01,1\n"]
        c = cds.Client(cds.DEFAULT_URL, FAKE_KEY, opener=scripted(responses, seen), sleep=sleeps.append)
        data = c.retrieve("reanalysis-era5-land-timeseries", {"variable": ["2m_temperature"]}, log=lambda *_: None)
        self.assertTrue(data.startswith(b"time"))
        self.assertTrue(seen[0].full_url.endswith("/processes/reanalysis-era5-land-timeseries/execution"))
        self.assertEqual(json.loads(seen[0].data)["inputs"]["variable"], ["2m_temperature"])
        self.assertEqual(seen[0].get_header("Private-token"), FAKE_KEY)
        self.assertIsNone(seen[-1].get_header("Private-token"))  # رابط التنزيل لا يحمل المفتاح
        self.assertEqual(sleeps, [3, 6])

    def test_failed_job(self):
        c = cds.Client(cds.DEFAULT_URL, FAKE_KEY, opener=scripted([{"jobID": "x"}, {"status": "failed"}], []),
                       sleep=lambda s: None)
        with self.assertRaises(cds.CDSError):
            c.retrieve("d", {}, log=lambda *_: None)

    def test_rejected_job_fails_at_once(self):
        """CDS يرفض الطلبات الزائدة بحالة rejected؛ الانتظار حتى انتهاء المهلة كان يعلّق الجلب."""
        c = cds.Client(cds.DEFAULT_URL, FAKE_KEY, opener=scripted([{"jobID": "x"}, {"status": "rejected"}], []),
                       sleep=lambda s: self.fail("لا انتظار بعد الرفض"))
        with self.assertRaisesRegex(cds.CDSError, "rejected"):
            c.retrieve("d", {}, log=lambda *_: None)

    def test_timeout(self):
        c = cds.Client(cds.DEFAULT_URL, FAKE_KEY, opener=scripted([{"status": "running"}] * 10, []), sleep=lambda s: None)
        with self.assertRaises(cds.CDSError):
            c.wait("x", max_wait=5, log=lambda *_: None)

    def test_licence_error_is_explained(self):
        err = urllib.error.HTTPError("u", 403, "x", {}, io.BytesIO(b'{"detail": "required licences not accepted"}'))
        c = cds.Client(cds.DEFAULT_URL, FAKE_KEY, opener=scripted([err], []))
        with self.assertRaisesRegex(cds.CDSError, "ترخيص"):
            c.submit("d", {})


class CsvTest(unittest.TestCase):
    def test_plain_and_zip(self):
        self.assertEqual(cds.csv_texts(b"a,b\n1,2\n"), [("data.csv", "a,b\n1,2\n")])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("x.csv", "a\n1\n")
            z.writestr("readme.txt", "ignore")
        self.assertEqual(cds.csv_texts(buf.getvalue()), [("x.csv", "a\n1\n")])


if __name__ == "__main__":
    unittest.main()

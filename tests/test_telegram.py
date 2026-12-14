"""إرسال Telegram التجريبي: إعداد خاص بصلاحية 600، وHTTPS مفحوص، ولا يظهر الرمز في الأخطاء، ولا بيانات اختبار. بلا شبكة."""
import io
import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path

from agews import telegram as TG

TOKEN = "123456789:" + "A" * 35
H = json.loads((Path(__file__).resolve().parent.parent / "config/hazards.json").read_text("utf-8"))


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = Path(self.d.name) / "tg.json"

    def tearDown(self):
        self.d.cleanup()

    def test_init_is_private_and_never_overwrites(self):
        TG.init(self.p)
        self.assertEqual(self.p.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            TG.init(self.p)

    def test_template_is_disabled_and_rejected_until_filled(self):
        TG.init(self.p)
        self.assertFalse(json.loads(self.p.read_text())["enabled"])
        with self.assertRaises(TG.TelegramError):
            TG.load(self.p)

    def test_readable_by_others_is_refused(self):
        self.p.write_text(json.dumps({"token": TOKEN, "test_chat": "123456789"}))
        os.chmod(self.p, 0o644)
        with self.assertRaises(TG.TelegramError) as e:
            TG.load(self.p)
        self.assertIn("chmod 600", str(e.exception))

    def test_valid_file_loads(self):
        self.p.write_text(json.dumps({"token": TOKEN, "test_chat": "123456789"}))
        os.chmod(self.p, 0o600)
        self.assertEqual(TG.load(self.p)["test_chat"], "123456789")


class SendTest(unittest.TestCase):
    def test_posts_over_verified_https_to_the_test_chat(self):
        seen = {}

        def opener(req, timeout, context):
            seen.update(url=req.full_url, data=req.data.decode(), ctx=context)
            return FakeResp(json.dumps({"ok": True, "result": {"message_id": 7}}).encode())
        self.assertEqual(TG.send(TOKEN, "123456789", "مرحبا", opener=opener), 7)
        self.assertTrue(seen["url"].startswith("https://api.telegram.org/bot"))
        self.assertIn("chat_id=123456789", seen["data"])
        self.assertEqual(seen["ctx"].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(seen["ctx"].check_hostname)

    def test_errors_never_contain_the_token(self):
        def boom(req, timeout, context):
            raise OSError(f"failed {req.full_url}")
        with self.assertRaises(TG.TelegramError) as e:
            TG.send(TOKEN, "123456789", "x", opener=boom)
        self.assertNotIn(TOKEN, str(e.exception))

    def test_rejection_is_reported(self):
        with self.assertRaises(TG.TelegramError):
            TG.send(TOKEN, "1", "x", opener=lambda *a, **k: FakeResp(b'{"ok": false, "description": "chat not found"}'))


class MessageTest(unittest.TestCase):
    CFG = {"levels": H["levels"], "hazards": H["hazards"]}

    def test_sandbox_is_never_sent(self):
        with self.assertRaises(TG.TelegramError):
            TG.test_message({"data": {"sandbox": "winter", "results": []}, "cfg": self.CFG})

    def test_message_is_marked_test_and_unofficial(self):
        data = {"results": [{"id": "wasit", "name": "واسط", "hazards": {"dust": {"level": 1}}}]}
        m = TG.test_message({"data": data, "cfg": self.CFG})
        self.assertTrue(m.startswith("[تجربة]"))
        self.assertIn("غير رسمي", m)


if __name__ == "__main__":
    unittest.main()

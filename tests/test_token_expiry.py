import base64
import json
import unittest
from datetime import date, datetime
from unittest import mock

import check
from agews import imerg


def fake_jwt(exp):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{enc({'alg': 'none'})}.{enc({'exp': exp})}.sig"


class Expiry(unittest.TestCase):
    def test_reads_exp_claim(self):
        ts = int(datetime(2027, 2, 10, 12).timestamp())
        self.assertEqual(imerg.token_expiry(fake_jwt(ts)), date(2027, 2, 10))

    def test_unreadable_token_is_none(self):
        for t in ("not-a-jwt", "a.b.c", fake_jwt("x")):
            self.assertIsNone(imerg.token_expiry(t))

    def test_check_rows(self):
        ts = int(datetime(2027, 2, 10, 12).timestamp())
        with mock.patch.object(imerg, "token", return_value=fake_jwt(ts)):
            self.assertEqual(check.token_rows(date(2026, 12, 1))[0][0], check.OK)
            warn = check.token_rows(date(2027, 1, 20))[0]
            self.assertEqual(warn[0], check.WARN)
            self.assertIn("جدّده", warn[2])
            self.assertIn("انتهى", check.token_rows(date(2027, 3, 1))[0][2])
        with mock.patch.object(imerg, "token", return_value=None):
            self.assertEqual(check.token_rows(), [])

    def test_token_never_in_messages(self):
        tok = fake_jwt(int(datetime(2027, 2, 10).timestamp()))
        with mock.patch.object(imerg, "token", return_value=tok):
            for d in (date(2026, 12, 1), date(2027, 1, 20), date(2027, 3, 1)):
                self.assertNotIn(tok, " ".join(check.token_rows(d)[0]))


if __name__ == "__main__":
    unittest.main()

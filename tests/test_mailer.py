"""النشرة اليومية بالبريد: المحتوى، والإعداد، والإرسال، وتطابق الأسباب مع الواجهة. بلا شبكة خارجية.

البيانات من مشهدي بيئة الاختبار (sandbox.py). الإرسال الحقيقي لا يُجرَّب هنا: الخادم وهمي، أو خادم SMTP محلي
على 127.0.0.1 (tests/smtp_local.py) لا يوصل شيئاً إلى أي مكان.
"""
import copy
import html
import json
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import daily  # noqa: E402
import sandbox  # noqa: E402
from agews import mailer  # noqa: E402
from smtp_local import LocalSMTP, self_signed  # noqa: E402

ARABIC = re.compile("[ء-ي]")
TAGS = re.compile(r"<[^>]+>")
SCENES = {}
_TMP = None


def setUpModule():
    global _TMP
    _TMP = tempfile.mkdtemp()
    sandbox.build(out=_TMP, log=lambda *a: None)
    for s in ("winter", "summer"):
        SCENES[s] = json.loads((Path(_TMP) / s / "data.json").read_text("utf-8"))


def tearDownModule():
    shutil.rmtree(_TMP, ignore_errors=True)


def live(scene="winter"):
    """نسخة من بيانات المشهد كأنها حقيقية (بلا وسم الاختبار)، لاختبار الإرسال."""
    p = copy.deepcopy(SCENES[scene])
    p["data"].pop("sandbox", None)
    p["data"]["demo"] = False
    return p


def built_at(p):
    return datetime.fromisoformat(p["data"]["generated"])


def recipients(*emails, lang="ar"):
    return {"enabled": True, "host": "127.0.0.1", "port": 587, "user": "", "password": "", "from": "bulletin@example.org",
            "recipients": [{"email": e, "lang": lang, "governorates": []} for e in emails]}


class FakeServer:
    def __init__(self, fail=()):
        self.sent, self.fail, self.closed = [], set(fail), False

    def send_message(self, m):
        if m["To"] in self.fail:
            raise smtplib.SMTPRecipientsRefused({m["To"]: (550, b"no")})
        self.sent.append(m)

    def quit(self):
        self.closed = True


class ContentTest(unittest.TestCase):
    def test_both_languages_list_every_alert(self):
        p = SCENES["winter"]
        n = len(p["data"]["alerts"])
        for lang in ("ar", "en"):
            subject, text, doc = mailer.content(p, lang, now=built_at(p))
            self.assertIn(p["data"]["generated"][:10], subject)
            self.assertIn(f"({n})", text)
            self.assertIn(f'lang="{lang}" dir="{"rtl" if lang == "ar" else "ltr"}"', doc)
        _, text_en, doc_en = mailer.content(p, "en", now=built_at(p))
        # موضوع البلاغ نص حر يُعرض كما كُتب، كما في اللوحة (i18n.js). الأقضية مترجمة من جدول OCHA، وكل ما عداها مترجم.
        free = {m["subject"] for r in p["data"]["results"] for m in (r.get("manual") or {}).values() if m.get("subject")}
        self.assertIn("in Al-Shatra", text_en)
        for doc in (text_en, html.unescape(TAGS.sub("", doc_en))):
            for f in sorted(free, key=len, reverse=True):
                doc = doc.replace(f, "")
            self.assertIsNone(ARABIC.search(doc), "نص عربي غير مترجم في النسخة الإنجليزية خارج نصوص البلاغات الحرة")

    def test_html_is_escaped(self):
        p = copy.deepcopy(SCENES["winter"])
        r = next(r for r in p["data"]["results"] if r["id"] == "dhiqar")
        r["manual"]["animal_disease_level"]["subject"] = '<script>alert("x")</script> & co'
        _, text, doc = mailer.content(p, "ar", now=built_at(p))
        self.assertNotIn("<script>", doc)
        self.assertIn("&lt;script&gt;", doc)
        self.assertIn("&amp; co", doc)
        self.assertIn('<script>alert("x")</script> & co', text)                # النص العادي بلا هروب

    def test_opposite_direction_runs_are_isolated_in_html_only(self):
        p = SCENES["winter"]
        _, text_ar, doc_ar = mailer.content(p, "ar", now=built_at(p))
        _, text_en, doc_en = mailer.content(p, "en", now=built_at(p))
        until = p["data"]["alerts"][0]["valid_until"][:10]
        self.assertIn(f'<span dir="ltr">{until}</span>', doc_ar)                # وإلا ظهر التاريخ مقلوباً
        self.assertIn('<span dir="ltr">6.5 dS/m</span>', doc_ar)                # الرقم قبل الوحدة
        self.assertRegex(doc_ar, r'<span dir="ltr">\d+ / \d+</span>')
        self.assertIn('<span dir="rtl">السونة</span>', doc_en)                  # موضوع البلاغ العربي الحر في سطر إنجليزي
        self.assertIn("in Abu Al-Khaseeb", doc_en)                              # القضاء بالإنجليزية من جدول OCHA
        self.assertNotIn('dir="ltr">', doc_en.split("<body", 1)[1].split(">", 1)[1])
        self.assertNotIn("<span", text_ar + text_en)                            # النص العادي بلا وسوم
        self.assertIn('<title>IQ-AgEWS', doc_ar)                                 # العنوان بلا وسوم

    def test_stale_dashboard_hides_old_alerts(self):
        p = SCENES["winter"]
        later = datetime(2027, 1, 17, 6)
        for lang in ("ar", "en"):
            subject, text, doc = mailer.content(p, lang, now=later)
            self.assertIn("2027-01-17", subject)
            self.assertIn(mailer._t("mail.stale", lang, date=p["data"]["generated"].replace("T", " ")), text)
            for a in p["data"]["alerts"]:
                self.assertNotIn(mailer.i18n.tx(a["hazard"], lang) if lang == "en" else a["hazard"], text)

    def test_ended_alerts_use_the_current_hazard_name(self):
        p = live()
        gen = p["data"]["generated"]
        p["data"]["alerts_log"] = [
            {"time": gen, "gov": "ميسان", "hazard": "اسم قديم للغبار", "hazard_id": "dust", "from": 1, "to": 0, "change": "انتهى"},
            {"time": gen, "gov": "ميسان", "hazard": "خطر بلا معرّف", "from": 1, "to": 0, "change": "انتهى"}]
        _, text, _ = mailer.content(p, "en", now=built_at(p))
        self.assertIn(f"Maysan – {mailer.i18n.tx(p['cfg']['hazards']['dust']['name'], 'en')}", text)
        self.assertNotIn("اسم قديم", text)
        self.assertIn("خطر بلا معرّف", text)                                  # سجل قديم بلا معرّف: يبقى كما سُجل

    def test_alert_log_records_the_hazard_id(self):
        from agews import report
        cfg = {"hazards": {"dust": {"name": "الغبار"}}}
        with tempfile.TemporaryDirectory() as d:
            report.update_alert_log({"generated": "2027-01-01T06:00", "results": [
                {"id": "maysan", "name": "ميسان", "hazards": {"dust": {"level": 2}}}]}, cfg, store_dir=d)
            log = json.loads((Path(d) / "alerts_log.json").read_text("utf-8"))
        self.assertEqual(log[-1]["hazard_id"], "dust")

    def test_governorate_filter(self):
        p = SCENES["winter"]
        _, text, _ = mailer.content(p, "ar", governorates=["basra"], now=built_at(p))
        basra = [a for a in p["data"]["alerts"] if a["gov_id"] == "basra"]
        self.assertIn(f"({len(basra)})", text)
        others = {a["gov"] for a in p["data"]["alerts"] if a["gov_id"] != "basra"}
        for g in others:
            self.assertNotIn(f"] {g} – ", text)

    def test_no_alerts_says_so_and_lists_missing_hazards(self):
        p = live()
        p["data"]["alerts"] = []
        _, text, _ = mailer.content(p, "ar", now=built_at(p))
        self.assertIn(mailer._t("mail.none", "ar"), text)
        self.assertIn(mailer._t("mail.blank", "ar"), text)                   # بغداد بلا بيانات في المشهد


class ReasonParityTest(unittest.TestCase):
    """plain_reason في mailer.py يطابق plainReason في assets/app.js على كل إنذار في المشهدين وباللغتين."""

    JS = r"""
const fs=require('fs');const [,i18nPath,appPath]=process.argv;   /* مع node -e لا يوجد اسم ملف في argv */const input=JSON.parse(fs.readFileSync(0,'utf8'));
const store={};
global.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v);}};
global.document={documentElement:{},querySelectorAll:()=>[],getElementById:()=>null};
global.window={};
eval(fs.readFileSync(i18nPath,'utf8'));
const app=fs.readFileSync(appPath,'utf8');
const start=app.indexOf('  function plainReason(r, k) {');const end=app.indexOf('\n  }\n',start)+4;
const src=app.slice(start,end);
const out=[];
for(const job of input){
  global.location={search:'?lang='+job.lang};
  for(const k in store) delete store[k];
  const A=job.payload;
  const {t,tx,SEP,LANG}=window.AGEWS_I18N(A);
  const D=A.data;const hz=(r,k)=>(r.hazards||{})[k]||{};
  const esc=(s)=>String(tx(s??'')).replace(/[&<>"']/g,(c)=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const plainReason=eval('('+src.trim().replace(/^function plainReason/,'function')+')');
  const byId=Object.fromEntries(D.results.map(r=>[r.id,r]));
  for(const a of D.alerts) out.push({scene:job.scene,lang:job.lang,gov:a.gov_id,hazard:a.hazard_id,js:plainReason(byId[a.gov_id],a.hazard_id)});
}
process.stdout.write(JSON.stringify(out));
"""

    def test_reasons_match_dashboard(self):
        if not shutil.which("node"):
            self.skipTest("node غير متوفر")
        jobs = [{"scene": s, "lang": lang, "payload": SCENES[s]} for s in SCENES for lang in ("ar", "en")]
        p = subprocess.run(["node", "-e", self.JS, str(ROOT / "agews/assets/i18n.js"), str(ROOT / "agews/assets/app.js")],
                           input=json.dumps(jobs), capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        js = json.loads(p.stdout)
        self.assertGreater(len(js), 10)
        self.assertEqual(len(js), sum(len(SCENES[j["scene"]]["data"]["alerts"]) for j in jobs))
        diffs = []
        for row in js:
            r = next(r for r in SCENES[row["scene"]]["data"]["results"] if r["id"] == row["gov"])
            py = mailer.plain_reason(r, row["hazard"], row["lang"])
            shown = html.unescape(TAGS.sub("", row["js"]))                       # الواجهة تلف الأرقام بوسم ltr وتهرب HTML
            if py != shown:
                diffs.append((row["scene"], row["lang"], row["gov"], row["hazard"], py, shown))
        self.assertEqual(diffs, [], "\n".join(map(str, diffs)))


class ReasonEdgeTest(unittest.TestCase):
    def test_missing_report_value_falls_back_like_the_dashboard(self):
        r = {"hazards": {"salinity": {"level": 2, "indicators": {"ec_dsm": 4.2}, "evidence": []},
                         "pests": {"level": 1, "indicators": {}, "evidence": []}},
             "manual": {"ec_dsm": {"value": None}, "pest_level": {"value": None}}}
        self.assertIn("4.2", mailer.plain_reason(r, "salinity", "en"))          # m.value ?? i.ec_dsm
        self.assertIn(mailer._t("why.unnamed", "ar", v=1), mailer.plain_reason(r, "pests", "ar"))   # m.value ?? level

    def test_separator_comes_from_the_translation_files(self):
        r = {"hazards": {"drought": {"level": 2, "indicators": {}, "history": [], "evidence": [
            {"level": 1, "met": True, "conditions": [{"ind": "spi3", "met": True}]},
            {"level": 2, "met": True, "conditions": [{"ind": "sm_pct", "met": True}]}]}}}
        for lang in ("ar", "en"):
            self.assertIn(mailer._t("why.rain", lang) + mailer._t("sep.list", lang) + mailer._t("why.soil", lang),
                          mailer.plain_reason(r, "drought", lang))


class ConfigTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name) / "mail.json"

    def test_init_is_private_and_never_overwrites(self):
        mailer.init(self.path)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(json.loads(self.path.read_text())["enabled"])
        with self.assertRaises(FileExistsError):
            mailer.init(self.path)

    def test_readable_by_others_is_refused(self):
        self.path.write_text(json.dumps(recipients("a@example.org")))
        os.chmod(self.path, 0o644)
        with self.assertRaisesRegex(mailer.MailError, "chmod 600"):
            mailer.load(self.path)
        os.chmod(self.path, 0o600)
        self.assertEqual(mailer.load(self.path)["recipients"][0]["email"], "a@example.org")

    def test_invalid_settings_are_explained_without_echoing_the_file(self):
        bad = [({"host": "smtp.example.org"}, "host"), ({"port": 25}, "port"), ({"recipients": []}, "مستلمين"),
               ({"recipients": [{"email": "not-an-address"}]}, "غير صالح"),
               ({"recipients": [{"email": "a@example.org", "lang": "fr"}]}, "لغة"),
               ({"recipients": [{"email": "a@example.org", "governorates": ["atlantis"]}]}, "atlantis")]
        for change, msg in bad:
            self.path.write_text(json.dumps({**recipients("a@example.org"), **change}))
            os.chmod(self.path, 0o600)
            with self.assertRaisesRegex(mailer.MailError, msg):
                mailer.load(self.path)
        self.path.write_text('{"password": "S3cret!", ')
        os.chmod(self.path, 0o600)
        with self.assertRaises(mailer.MailError) as e:
            mailer.load(self.path)
        self.assertNotIn("S3cret", str(e.exception))

    def test_enabled_flag(self):
        self.assertFalse(mailer.enabled(self.path))                         # لا ملف
        self.path.write_text(json.dumps({"enabled": False}))
        self.assertFalse(mailer.enabled(self.path))
        self.path.write_text(json.dumps({"enabled": True}))
        self.assertTrue(mailer.enabled(self.path))
        self.path.write_text("{تالف")
        self.assertTrue(mailer.enabled(self.path))                          # التالف يظهر خطؤه ولا يسكت


class SendTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.log = Path(t.name) / "bulletin_log.json"
        self.p = live()
        self.now = built_at(self.p)

    def test_test_or_demo_data_is_never_sent(self):
        for flag in ({"sandbox": "winter"}, {"demo": True}):
            p = copy.deepcopy(self.p)
            p["data"].update(flag)
            with self.assertRaisesRegex(mailer.MailError, "اختبار أو عرض"):
                mailer.send(p, recipients("a@example.org"), self.log, now=self.now, connect=lambda c: FakeServer())
        self.assertFalse(self.log.exists())

    def test_one_message_per_recipient_and_no_resend_the_same_day(self):
        srv = FakeServer()
        c = recipients("a@example.org", "b@example.org")
        r = mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: srv, log=lambda m: None)
        self.assertEqual((r["sent"], r["failed"], r["skipped"]), (2, 0, 0))
        self.assertEqual([m["To"] for m in srv.sent], ["a@example.org", "b@example.org"])
        self.assertTrue(all(m["Auto-Submitted"] == "auto-generated" for m in srv.sent))
        self.assertTrue(srv.closed)
        called = []
        r = mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: called.append(1) or FakeServer())
        self.assertEqual((r["sent"], r["skipped"], called), (0, 2, []))        # لا اتصال إن لم يبقَ أحد

    def test_failed_recipients_are_retried_and_addresses_never_logged(self):
        printed = []
        c = recipients("a@example.org", "b@example.org")
        r = mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: FakeServer(fail={"b@example.org"}), log=printed.append)
        self.assertEqual((r["sent"], r["failed"]), (1, 1))
        srv = FakeServer()
        r = mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: srv, log=printed.append)
        self.assertEqual((r["sent"], r["skipped"], [m["To"] for m in srv.sent]), (1, 1, ["b@example.org"]))
        stored = self.log.read_text()
        self.assertNotIn("@", stored)
        self.assertNotIn("@", " ".join(printed))
        self.assertEqual(json.loads(stored)[self.now.date().isoformat()], sorted({mailer._mark("a@example.org"), mailer._mark("b@example.org")}))

    def test_test_message_goes_to_one_address_and_is_not_logged(self):
        srv = FakeServer()
        r = mailer.send(self.p, recipients("a@example.org", "b@example.org"), self.log, now=self.now, connect=lambda c: srv,
                        only="bulletin@example.org")
        self.assertEqual((r["sent"], [m["To"] for m in srv.sent]), (1, ["bulletin@example.org"]))
        self.assertFalse(self.log.exists())

    def test_recipient_language_and_governorates_are_respected(self):
        srv = FakeServer()
        c = recipients("a@example.org")
        c["recipients"][0].update(lang="en", governorates=["basra"])
        mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: srv)
        body = srv.sent[0].get_body(("plain",)).get_content()
        self.assertIn("IQ-AgEWS", srv.sent[0]["Subject"])
        self.assertIsNone(ARABIC.search(body.split("\n", 1)[0]))             # العنوان إنجليزي
        n = sum(a["gov_id"] == "basra" for a in self.p["data"]["alerts"])
        self.assertIn(f"({n})", body)


class LocalSmtpTest(unittest.TestCase):
    """تجربة على خادم SMTP محلي فقط (127.0.0.1). لا اتصال بأي خادم خارجي."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("openssl"):
            raise unittest.SkipTest("openssl غير متوفر لإنشاء شهادة الاختبار")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cert, cls.key = self_signed(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.log = Path(t.name) / "bulletin_log.json"
        self.p = live()
        self.now = built_at(self.p)

    def server(self, **kw):
        s = LocalSMTP(self.cert, self.key, **kw)
        self.addCleanup(s.close)
        return s

    def conf(self, s, *emails, user="", password=""):
        c = recipients(*(emails or ("a@example.org",)))
        c.update(port=s.port, user=user, password=password)
        return c

    def trusted(self):
        return ssl.create_default_context(cafile=str(self.cert))

    def test_delivery_over_starttls_with_trusted_certificate(self):
        s = self.server()
        c = self.conf(s, "a@example.org", "b@example.org", user="bulletin", password="Pa55-word")
        r = mailer.send(self.p, c, self.log, now=self.now, connect=lambda c: mailer._connect(c, self.trusted()), log=lambda m: None)
        self.assertEqual((r["sent"], r["failed"]), (2, 0))
        self.assertEqual([m["to"] for m in s.messages], [["a@example.org"], ["b@example.org"]])
        self.assertTrue(all(m["secure"] for m in s.messages))
        self.assertEqual(s.auth, [("bulletin", "Pa55-word")])
        self.assertNotIn(b"Pa55-word", bytes(s.plain_bytes))                  # كلمة المرور لم تمر قبل التشفير
        self.assertNotIn(b"UGE1NS13b3Jk", bytes(s.plain_bytes))               # ولا بترميز base64
        raw = s.messages[0]["data"].decode("utf-8", "replace")
        self.assertIn("multipart/alternative", raw)
        self.assertNotIn("b@example.org", raw)                                # كل مستلم في رسالة مستقلة

    def test_untrusted_certificate_is_refused(self):
        s = self.server()
        with self.assertRaises(ssl.SSLCertVerificationError):
            mailer.send(self.p, self.conf(s), self.log, now=self.now, connect=mailer._connect)    # السياق الافتراضي
        self.assertEqual(s.messages, [])
        self.assertFalse(self.log.exists())

    def test_server_without_starttls_is_refused(self):
        s = self.server(starttls=False)
        with self.assertRaises(smtplib.SMTPNotSupportedError):
            mailer.send(self.p, self.conf(s, user="u", password="secret-pw"), self.log, now=self.now,
                        connect=lambda c: mailer._connect(c, self.trusted()))
        self.assertEqual((s.messages, s.auth), ([], []))
        self.assertNotIn(b"secret-pw", bytes(s.plain_bytes))

    def test_refused_recipient_is_counted_and_retried_later(self):
        s = self.server(refuse={"b@example.org"})
        c = self.conf(s, "a@example.org", "b@example.org")
        connect = (lambda c: mailer._connect(c, self.trusted()))
        r = mailer.send(self.p, c, self.log, now=self.now, connect=connect, log=lambda m: None)
        self.assertEqual((r["sent"], r["failed"]), (1, 1))
        s.refuse.clear()
        r = mailer.send(self.p, c, self.log, now=self.now, connect=connect, log=lambda m: None)
        self.assertEqual((r["sent"], r["skipped"]), (1, 1))
        self.assertEqual([m["to"] for m in s.messages], [["a@example.org"], ["b@example.org"]])


class DailyMailTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        p = mock.patch.object(daily, "BACKUP", self.d / "backup")
        p.start()
        self.addCleanup(p.stop)

    def run_daily(self, mail, ok=True):
        seen = []

        def runner(name, log):
            seen.append(name)
            return ok
        r = daily.daily(datetime(2027, 1, 1, 6), self.d, runner, self.d / "site", mail=mail)
        return r, seen

    def test_bulletin_follows_the_build_when_enabled(self):
        r, seen = self.run_daily(mail=True)
        self.assertEqual(seen[-2:], ["run.py", "send_bulletin.py"])
        self.assertTrue(r["ok"])

    def test_bulletin_still_goes_out_when_the_build_fails(self):
        r, seen = self.run_daily(mail=True, ok=False)
        self.assertEqual(seen[-2:], ["run.py", "send_bulletin.py"])           # لتقول إن المنظومة لم تُحدَّث
        self.assertFalse(r["ok"])

    def test_no_bulletin_when_disabled(self):
        _, seen = self.run_daily(mail=False)
        self.assertNotIn("send_bulletin.py", seen)


if __name__ == "__main__":
    unittest.main()

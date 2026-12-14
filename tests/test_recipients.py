"""سجل المستلمين: يرفض العنوان الذي لا يناسب قناته والسطر بلا موافقة، ولا يكتب عنواناً في أي مخرج، ولا يرسل شيئاً."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from agews import pilot, recipients as R

ROOT = Path(__file__).resolve().parent.parent
CFG = {"levels": json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["levels"],
       "hazards": json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]}
GOOD = {"recipient_id": "wasit-ext-01", "role": "extension", "organization": "moa_ext", "channel": "telegram",
        "address": "@example_wasit_ext", "lang": "ar", "governorates": "wasit", "hazards": "drought;heat",
        "min_level": "1", "consent_date": "2027-01-10", "active": "yes", "reach_women": "40", "reach_men": "120"}


def write(rows):
    d = tempfile.mkdtemp()
    p = Path(d) / "recipients.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, R.COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: "" for c in R.COLS} | r)
    return p


def data(level=2, sandbox=False, tasks=()):
    return {"generated": "2027-01-15T06:00", "sandbox": sandbox, "action_tasks": list(tasks),
            "results": [{"id": "wasit", "name": "واسط", "hazards": {"drought": {"level": level}, "heat": {"level": 0},
                                                                     "flood": {"level": 3, "context_only": True}}},
                        {"id": "basra", "name": "البصرة", "hazards": {"drought": {"level": 3}}}]}


class LoadTest(unittest.TestCase):
    def test_template_is_valid_and_has_no_real_rows(self):
        recs, errs = R.load(R.TEMPLATE)
        self.assertEqual((recs, errs), ([], []))

    def test_good_row_is_accepted(self):
        recs, errs = R.load(write([GOOD]))
        self.assertEqual(errs, [])
        self.assertEqual((recs[0]["governorates"], recs[0]["hazards"], recs[0]["reach_women"]), (["wasit"], ["drought", "heat"], 40))

    def test_address_must_match_channel_and_is_not_echoed_in_errors(self):
        for ch, addr in (("sms", "07701234567"), ("whatsapp", "@abc"), ("email", "not-an-email"), ("telegram", "@ab")):
            recs, errs = R.load(write([GOOD | {"channel": ch, "address": addr}]))
            self.assertEqual(recs, [], ch)
            self.assertNotIn(addr, errs[0])

    def test_row_without_consent_is_rejected(self):
        self.assertEqual(R.load(write([GOOD | {"consent_date": ""}]))[0], [])

    def test_unknown_role_governorate_hazard_and_level_are_rejected(self):
        for bad in ({"role": "farmer"}, {"governorates": "atlantis"}, {"hazards": "meteor"}, {"min_level": "4"},
                    {"reach_women": "-3"}, {"channel": "fax"}):
            self.assertEqual(R.load(write([GOOD | bad]))[0], [], bad)

    def test_duplicate_ids_keep_the_first(self):
        recs, errs = R.load(write([GOOD, GOOD]))
        self.assertEqual((len(recs), len(errs)), (1, 1))


class SummaryAndPreviewTest(unittest.TestCase):
    def setUp(self):
        self.recs = R.load(write([GOOD, GOOD | {"recipient_id": "basra-sms", "channel": "sms", "address": "+9647700000000",
                                                "governorates": "basra", "hazards": "", "min_level": "3", "reach_women": "",
                                                "reach_men": ""},
                                  GOOD | {"recipient_id": "off", "active": "no"}]))[0]

    def test_summary_is_aggregated_without_addresses(self):
        s = R.summary(self.recs)
        self.assertEqual((s["active"], s["inactive"], s["by_channel"]["sms"], s["reach_women"], s["reach_reported"]), (2, 1, 1, 40, 1))
        self.assertNotIn("+964", json.dumps(s))

    def test_preview_routes_by_governorate_hazard_and_level_and_hides_addresses(self):
        out = R.preview(data(level=2), CFG, self.recs)
        m = {x["recipient_id"]: x for x in out["messages"]}
        self.assertEqual(set(m), {"wasit-ext-01", "basra-sms"})          # غير النشط لا يُعاين
        self.assertEqual(m["wasit-ext-01"]["items"], 1)                   # الفيضان سياق فقط، والحر عادي
        self.assertIn("لم تؤكده لجنة التفعيل", m["wasit-ext-01"]["text"])
        self.assertIn("غير رسمي", m["basra-sms"]["text"])
        self.assertLessEqual(len(m["basra-sms"]["text"]), R.SMS_MAX)
        dump = json.dumps(out, ensure_ascii=False)
        self.assertNotIn("@example_wasit_ext", dump)
        self.assertNotIn("+9647700000000", dump)

    def test_confirmed_level_is_not_marked_unconfirmed(self):
        task = {"kind": "confirm", "closed": None, "status": "منجز", "gov_id": "wasit", "hazard_id": "drought", "level": 2}
        from agews import protocols
        task["status"] = protocols.DONE
        out = R.preview(data(level=2, tasks=[task]), CFG, self.recs)
        self.assertNotIn("لم تؤكده", next(x for x in out["messages"] if x["recipient_id"] == "wasit-ext-01")["text"])

    def test_sandbox_data_is_never_prepared_for_sending(self):
        out = R.preview(data(sandbox=True), CFG, self.recs)
        self.assertEqual(out["messages"], [])
        self.assertIn("refused", out)

    def test_english_message(self):
        en = [r | {"lang": "en"} for r in self.recs]
        t = next(x for x in R.preview(data(), CFG, en)["messages"] if x["recipient_id"] == "wasit-ext-01")["text"]
        self.assertIn("unofficial", t)
        self.assertIn("?lang=en", t)

    def test_module_has_no_sending_code(self):
        src = (ROOT / "agews" / "recipients.py").read_text("utf-8")
        for word in ("smtplib", "urlopen", "requests", "http.client", "socket"):
            self.assertNotIn(word, src)

    def test_local_file_is_ignored_by_git(self):
        self.assertIn("inputs/recipients.csv", (ROOT / ".gitignore").read_text("utf-8").splitlines())


class FeedbackGroupTest(unittest.TestCase):
    def test_groups_are_counted_and_unknown_values_are_unspecified(self):
        d = tempfile.mkdtemp()
        p = Path(d) / "fb.csv"
        p.write_text("date,governorate_id,agency,role,useful,timely,clear,comment,respondent_group\n"
                     "2027-02-01,wasit,moa_ext,x,4,3,5,,women\n2027-02-02,wasit,moa_ext,x,3,3,3,,men\n"
                     "2027-02-03,wasit,moa_ext,x,5,5,5,,\n2027-02-04,wasit,moa_ext,x,5,5,5,,Fatima\n", "utf-8")
        res, _ = pilot.load_feedback(p, {"governorates": ["wasit"]})
        self.assertEqual(res["groups"], {"women": 1, "men": 1, "mixed": 0, "unspecified": 2})
        self.assertEqual(res["useful"]["n"], 4)


if __name__ == "__main__":
    unittest.main()

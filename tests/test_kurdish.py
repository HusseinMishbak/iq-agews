"""بنية اللغة الكردية: ملف جاهز غير مفعَّل، وأداة تصدير واستيراد ترفض ما يكسر الواجهة، ولا ترجمة آلية."""
import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import i18n_kit
from agews import i18n

ROOT = Path(__file__).resolve().parent.parent
CKB = ROOT / "agews" / "assets" / "i18n" / "ckb.json"


class KurdishScaffoldTest(unittest.TestCase):
    def test_file_is_rtl_and_not_enabled_until_reviewed(self):
        d = json.loads(CKB.read_text("utf-8"))
        self.assertEqual((d["_lang"], d["_dir"], d["_name"]), ("ckb", "rtl", "کوردی"))
        self.assertFalse(d["_complete"])
        self.assertFalse(i18n.ready("ckb"))

    def test_no_machine_translation_was_added(self):
        d = json.loads(CKB.read_text("utf-8"))
        self.assertEqual([k for k in d if not k.startswith("_")], [])
        self.assertEqual(d["_data"], {})

    def test_status_counts_every_interface_key_and_data_text(self):
        s = i18n_kit.status("ckb")
        ar = json.loads((CKB.parent / "ar.json").read_text("utf-8"))
        self.assertEqual(s["key"], (0, sum(1 for k in ar if not k.startswith("_"))))
        self.assertGreater(s["data"][1], 0)


class KitRoundTripTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for f in ("ar.json", "en.json", "ckb.json"):
            shutil.copy(CKB.parent / f, self.dir / f)
        self.patch = mock.patch.object(i18n_kit, "DIR", self.dir)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _csv(self, rows):
        p = self.dir / "t.csv"
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, i18n_kit.COLS)
            w.writeheader()
            for r in rows:
                w.writerow({c: "" for c in i18n_kit.COLS} | r)
        return p

    def test_export_then_import_writes_only_filled_rows(self):
        out = self.dir / "all.csv"
        i18n_kit.export("ckb", out)
        with open(out, encoding="utf-8-sig") as f:
            R = list(csv.DictReader(f))
        R[0]["translation"] = "نەخشە"
        p = self._csv(R[:3])
        self.assertEqual(i18n_kit.import_("ckb", p), 1)
        d = json.loads((self.dir / "ckb.json").read_text("utf-8"))
        self.assertEqual(d[R[0]["id"]], "نەخشە")
        self.assertFalse(d["_complete"])                      # الاستيراد لا يفعّل اللغة

    def test_import_rejects_wrong_placeholders_and_writes_nothing(self):
        ar = json.loads((self.dir / "ar.json").read_text("utf-8"))
        k = next(k for k, v in ar.items() if not k.startswith("_") and "{n}" in v)
        before = (self.dir / "ckb.json").read_text("utf-8")
        with self.assertRaises(SystemExit):
            i18n_kit.import_("ckb", self._csv([{"kind": "key", "id": k, "translation": "بێ گۆڕاو"}]))
        self.assertEqual((self.dir / "ckb.json").read_text("utf-8"), before)

    def test_import_rejects_unknown_ids(self):
        with self.assertRaises(SystemExit):
            i18n_kit.import_("ckb", self._csv([{"kind": "key", "id": "no.such.key", "translation": "x"}]))


class SeparatorTest(unittest.TestCase):
    def test_rtl_language_keeps_arabic_separators(self):
        fake = {"_dir": "rtl", "_data": {"أ": "ئا", "ب": "بێ"}}
        with mock.patch.object(i18n, "load", lambda lang: fake if lang == "xx" else {}):
            self.assertEqual(i18n.tx("أ، ب", "xx"), "ئا، بێ")


if __name__ == "__main__":
    unittest.main()

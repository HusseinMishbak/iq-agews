"""الواجهة الإنجليزية: اكتمال الترجمة، وتطابق الأرقام، وعدم تأثر أي قيمة محسوبة."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import sandbox
from agews import i18n, protocols, report

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "agews/assets"
AR, EN = (json.loads((A / f"i18n/{x}.json").read_text("utf-8")) for x in ("ar", "en"))
ARABIC = re.compile("[ء-ي]")
NS = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
# قيم تكتبها الجهات في ملف الحالة بالعربية، فتظهر كما هي داخل الشرح الإنجليزي
KEEP_ARABIC = {"txt.ui.110"}
REG_FIELDS = ("name_ar", "definition_ar", "unit", "source", "method_ar", "spatial_resolution", "temporal_resolution", "latency",
              "validity_limits_ar", "threshold_method_ar")
SRC_FIELDS = ("source_name", "provider", "limitations")     # الحقول المعروضة في صفحة المصادر


def numbers(s):
    return sorted(re.findall(r"\d+(?:\.\d+)?", s))


def config(name):
    return json.loads((ROOT / f"config/{name}.json").read_text("utf-8"))


def texts(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from texts(v)
    elif isinstance(o, list):
        for v in o:
            yield from texts(v)
    elif isinstance(o, str) and ARABIC.search(o):
        yield o


class TranslationTest(unittest.TestCase):
    def test_interface_keys_are_complete_and_english(self):
        ui = [k for k in AR if not k.startswith("_")]
        self.assertEqual(sorted(set(ui) ^ {k for k in EN if not k.startswith("_")}), [])
        self.assertEqual([k for k in ui if ARABIC.search(EN[k]) and k not in KEEP_ARABIC], [])

    def test_no_number_changes_in_translation(self):
        self.assertEqual([k for k in AR if not k.startswith("_") and numbers(AR[k]) != numbers(EN[k])], [])
        self.assertEqual([k for k, v in EN["_data"].items() if numbers(k) != numbers(v)], [])

    def test_every_displayed_registry_text_is_translated(self):
        reg, h, p = config("indicator_registry"), config("hazards"), config("protocols")
        shown = [v for i in reg["indicators"].values() for v in texts([i.get(f) for f in REG_FIELDS])]
        shown += texts([[s.get(f) for f in SRC_FIELDS] for s in config("source_registry")["sources"]])
        shown += texts([[g["name"], g.get("river")] for g in config("governorates")["governorates"]])
        shown += texts([h["levels"], h["indicators"], [x["name"] for x in h["hazards"].values()]])
        shown += texts({k: v for k, v in p.items() if k != "_note"})
        self.assertGreater(len(shown), 400)
        self.assertEqual(sorted({s for s in shown if ARABIC.search(i18n.tx(s))}), [])

    def test_translation_is_marked_unofficial_until_reviewed(self):
        self.assertTrue(i18n.ready("en"))
        self.assertEqual(EN["_review"], "pending")
        self.assertIn("Arabic text prevails", EN["page.unofficial"])
        self.assertEqual(AR["page.unofficial"], "")

    def test_compound_texts(self):
        for ar, en in {
            "ملوحة مياه الري ECw (ديسيسيمنز/م) = 6.5 (>= 6)": "Irrigation water salinity ECw (dS/m) = 6.5 (>= 6)",
            "الجفاف الزراعي، الصقيع": "Agricultural drought, Frost",
            "أفق التوقع انتهى في 2027-01-05؛ لا يوجد ملف مخزن": "Forecast horizon ended on 2027-01-05; No cached file",
            "تقاطع أدلة من مصادر مختلفة: الهطول، رطوبة التربة": "Agreement of evidence from different sources: rainfall, soil moisture",
            "نص لا ترجمة له": "نص لا ترجمة له",          # يبقى كما هو، ولا يُحذف
        }.items():
            self.assertEqual(i18n.tx(ar), en)
        self.assertIsNone(i18n.tx(None))


class SandboxInEnglish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        sandbox.build(out=cls.out, log=lambda *_: None)
        cls.data = [json.loads((cls.out / s / "data.json").read_text("utf-8"))["data"] for s in sandbox.SIM]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def computed(self):
        for d in self.data:
            for r in d["results"]:
                for h in r["hazards"].values():
                    yield from texts([h.get("reason"), h.get("reasons"), [[c.get("label"), c.get("note")] for e in h.get("evidence", []) for c in e["conditions"]]])
                yield from texts([(r.get("water") or {}).get("status"), [f.get("reasons") for f in r["data_status"].values()]])
            yield from texts([[a[k] for k in ("gov", "hazard", "confidence", "confidence_reasons", "data_nature", "domains", "review", "recommendation_status", "reason")] for a in d["alerts"]])
            yield from texts([[t[k] for k in ("action", "status", "hazard")] for t in d["action_tasks"]])
            yield from texts([d["quality_issues"], [e["change"] for e in d["alerts_log"]]])

    def test_every_computed_text_is_translated(self):
        left = sorted({s for s in self.computed() if ARABIC.search(i18n.tx(s))})
        self.assertEqual(left, [])
        self.assertEqual(sorted({s for s in self.computed() if numbers(s) != numbers(i18n.tx(s))}), [])

    def test_cap_has_an_equivalent_english_block(self):
        files = []
        for s, d in zip(sandbox.SIM, self.data):                        # كأن لجنة التفعيل وافقت على كل الإشارات
            tasks = [{**t, "status": protocols.DONE} if t["kind"] == "confirm" else t for t in d["action_tasks"]]
            files += [self.out / s / "cap" / f for f in report.build_cap(d, sandbox.CFG, self.out / s, tasks, self.out / f"store-{s}")]
        self.assertGreater(len(files), 5)
        for f in files:
            root = ET.parse(f).getroot()
            self.assertEqual(root.find("c:status", NS).text, "Test")
            self.assertIn("not an official alert", root.find("c:restriction", NS).text)
            ar, en = root.findall("c:info", NS)
            self.assertEqual([i.find("c:language", NS).text for i in (ar, en)], ["ar", "en"])
            for tag in ("category", "urgency", "severity", "certainty", "expires"):
                self.assertEqual(ar.find(f"c:{tag}", NS).text, en.find(f"c:{tag}", NS).text)
            self.assertEqual([e.tag for e in ar], [e.tag for e in en])
            self.assertEqual([x for x in en.itertext() if ARABIC.search(x)], [], f.name)
            self.assertEqual(numbers(" ".join(ar.itertext())), numbers(" ".join(en.itertext())))

    @unittest.skipUnless(shutil.which("node"), "node غير متاح")
    def test_browser_and_python_translate_alike(self):
        samples = sorted(set(self.computed()))
        js = ("global.window={};const ls={getItem:()=>'en',setItem(){}};global.localStorage=ls;global.location={search:'',href:'http://x/'};"
              "const el={};global.document={documentElement:el,querySelectorAll:()=>[],getElementById:()=>null};"
              "const fs=require('fs');eval(fs.readFileSync(process.argv[1],'utf8'));"
              "const en=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const x=window.AGEWS_I18N({i18n:{ar:{_complete:true},en}});"
              "const s=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify([s.map(x.tx),el.dir,el.lang]))")
        p = subprocess.run(["node", "-e", js, str(A / "i18n.js"), str(A / "i18n/en.json")], input=json.dumps(samples), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        out, direction, lang = json.loads(p.stdout)
        self.assertEqual((direction, lang), ("ltr", "en"))
        self.assertEqual(out, [i18n.tx(s) for s in samples])


if __name__ == "__main__":
    unittest.main()

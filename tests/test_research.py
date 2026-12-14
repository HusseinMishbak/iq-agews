"""حزمة الباحثين: ما يُنشر وما يُستبعد، والسلسلة الشهرية، والقاموس والتراخيص، والصفحة."""
import csv
import io
import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

import sandbox
from agews import i18n, pipeline, report, research

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
REG = json.loads((ROOT / "config/indicator_registry.json").read_text("utf-8"))
SRC = json.loads((ROOT / "config/source_registry.json").read_text("utf-8"))
RC = research.load_config()
MONTHLY = {"complete": ["2026-10", "2026-11"],
           "p_mm": {"2026-10": 12.34, "2026-11": 0.0}, "spi3": {"2026-10": -0.5, "2026-11": None}, "vhi": {"2026-10": 0.4},
           "drought_level": {"2026-10": 0, "2026-11": 2}, "drought_level_raw": {"2026-10": 1, "2026-11": 2}}
DATA = {
    "generated": "2026-12-13T06:00",
    "results": [
        {"id": "basra", "name": "البصرة", "zone": "south", "lat": 30.5, "lon": 47.8, "pilot": True, "archive_source": "archive_era5land",
         "soil_moisture_source": "cropland", "monthly_series": MONTHLY,
         "hazards": {"drought": {"level": 2, "data_month": "2026-11", "indicators": {"spi3": -0.5, "vhi": 0.4, "reservoir_pct": 41}},
                     "heat": {"level": 1, "indicators": {"heat_run_p90": 4, "unregistered_thing": 7}},
                     "pests": {"level": 3, "indicators": {"pest_level": 3}}}},
        {"id": "najaf", "name": "النجف", "skipped": True, "hazards": {}},
    ],
    "alerts_log": [
        {"time": "t1", "gov": "البصرة", "hazard_id": "heat", "hazard": "x", "from": 0, "to": 1},
        {"time": "t2", "gov": "البصرة", "hazard_id": "pests", "hazard": "x", "from": 0, "to": 3},
        {"time": "t3", "gov": "البصرة", "hazard_id": "drought", "hazard": "x", "from": 0, "to": 2},
        {"time": "t4", "gov": "البصرة", "hazard": CFG["hazards"]["dust"]["name"], "from": 0, "to": 1},
        {"time": "t5", "gov": "البصرة", "hazard": "خطر لا نعرفه", "from": 0, "to": 1},
    ],
}


def rows(tables, name):
    return list(csv.DictReader(io.StringIO(tables[name][0].lstrip("﻿"))))


class TablesTest(unittest.TestCase):
    def setUp(self):
        self.t = research.tables(DATA, REG, SRC, CFG, RC)

    def test_monthly_file_has_one_row_per_complete_month(self):
        r = rows(self.t, "monthly_indicators.csv")
        self.assertEqual([(x["gov_id"], x["month"]) for x in r], [("basra", "2026-10"), ("basra", "2026-11")])
        self.assertEqual((r[0]["p_mm"], r[0]["spi3"]), ("12.34", "-0.5"))
        self.assertEqual((r[1]["p_mm"], r[1]["spi3"]), ("0.0", ""))          # الصفر قيمة، والغائب فراغ
        self.assertEqual(self.t["monthly_indicators.csv"][1], 2)

    def test_nothing_from_fao_or_agency_reports_is_published(self):
        drop = research.excluded(RC)
        self.assertTrue({"vhi", "asi", "pest_level", "reservoir_pct"} <= drop)
        self.assertFalse(drop & set(rows(self.t, "monthly_indicators.csv")[0]))
        self.assertFalse(drop & {x["indicator"] for x in rows(self.t, "indicators_current.csv")})

    def test_drought_and_pest_levels_are_published(self):
        """قرار المالك (2026-12-13): مستويات الجفاف والآفات تُنشر، والقيم الخام التي تستند إليها لا تُنشر."""
        lv = {x["hazard"]: x["level"] for x in rows(self.t, "levels_current.csv")}
        self.assertEqual(lv, {"drought": "2", "heat": "1", "pests": "3"})
        self.assertEqual([(x["time"], x["hazard_id"]) for x in rows(self.t, "alerts_log.csv")],
                         [("t1", "heat"), ("t2", "pests"), ("t3", "drought"), ("t4", "dust")])
        m = rows(self.t, "monthly_indicators.csv")
        self.assertEqual([(x["drought_level"], x["drought_level_raw"]) for x in m], [("0", "1"), ("2", "2")])

    def test_other_report_based_levels_wait_for_a_decision(self):
        self.assertEqual(set(RC["withheld_levels"]), {"salinity", "animal_disease"})
        d = {**DATA, "results": [{**DATA["results"][0], "hazards": {"salinity": {"level": 3}}}],
             "alerts_log": [{"time": "t", "hazard_id": "animal_disease", "from": 0, "to": 3}]}
        t = research.tables(d, REG, SRC, CFG, RC)
        self.assertEqual((rows(t, "levels_current.csv"), rows(t, "alerts_log.csv")), ([], []))

    def test_only_the_level_relies_on_fao_and_the_dictionary_says_so(self):
        dic = {x["name"]: x["source_ids"] for x in rows(self.t, "data_dictionary.csv") if x["in_downloads"] == "yes"}
        self.assertEqual({k for k, v in dic.items() if "fao" in v}, {"drought_level", "drought_level_raw"})

    def test_dictionary_explains_every_published_column(self):
        dic = {x["name"]: x for x in rows(self.t, "data_dictionary.csv")}
        used = set(research.MONTHLY_COLS) | {k for k in REG["indicators"] if k not in research.excluded(RC)}
        self.assertEqual(sorted(used - set(dic)), [])
        for k in used:
            for f in ("name_en", "name_ar", "unit", "source_ids", "licence"):
                self.assertTrue(dic[k][f], (k, f))
            self.assertEqual(dic[k]["in_downloads"], "yes")
        self.assertEqual((dic["vhi"]["in_downloads"], bool(dic["vhi"]["excluded_reason"])), ("no", True))

    def test_licences_come_from_the_source_registry(self):
        known = {s["source_id"]: s["license"] for s in SRC["sources"]}
        for ids in RC["sources"].values():
            for i in ids:
                self.assertIn(i, known)
                self.assertFalse(re.search("[ء-ي]", i18n.tx(known[i])), known[i])      # الترخيص معروض بالإنجليزية أيضاً

    def test_governorates_say_which_source_was_used(self):
        g = rows(self.t, "governorates.csv")
        self.assertEqual([(x["gov_id"], x["archive_source"], x["soil_moisture_source"]) for x in g], [("basra", "archive_era5land", "cropland")])


class BuildTest(unittest.TestCase):
    def test_manifest_matches_the_files(self):
        with tempfile.TemporaryDirectory() as d:
            m = research.build(d, DATA, REG, SRC, CFG)
            names = {f["file"] for f in m["files"]}
            self.assertIn("research/CITATION.cff", names)
            self.assertIn("research/RESEARCH_DATA.md", names)
            for f in m["files"]:
                self.assertEqual((Path(d) / f["file"]).stat().st_size, f["bytes"])
            with zipfile.ZipFile(Path(d) / m["archive"]["file"]) as z:
                self.assertEqual({f"research/{n}" for n in z.namelist()}, names)
            self.assertEqual(m["data_licence"], "CC BY 4.0")   # أقرّه المالك في 2026-12-14

    def test_synthetic_data_is_never_packaged(self):
        for flag in ("sandbox", "demo"):
            with tempfile.TemporaryDirectory() as d:
                m = research.build(d, {**DATA, flag: True}, REG, SRC, CFG)
                self.assertEqual((m["files"], m["archive"], m["synthetic"]), ([], None, True))
                self.assertFalse((Path(d) / "research").exists())


class PipelineSeriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, keep, cls.seen = tempfile.TemporaryDirectory(), report.build, []
        report.build = lambda data, *a, **k: (cls.seen.append(data), keep(data, *a, **k))[1]
        try:
            sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        finally:
            report.build = keep

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_series_starts_in_1991_and_equals_the_dashboard(self):
        for data in self.seen:
            r = next(x for x in data["results"] if x["id"] == "ninawa")
            s, h = r["monthly_series"], r["hazards"]["drought"]["history"]
            self.assertEqual(s["complete"][0], "1991-01")
            for x in h:
                for a, b in (("spi3", "spi3"), ("spei3", "spei3"), ("sm_pct", "sm_pct")):
                    self.assertEqual(s[a].get(x["m"]), x[b])
                self.assertEqual((s["drought_level"][x["m"]], s["drought_level_raw"][x["m"]]), (x["level"], x["raw"]))
                self.assertEqual(round(s["p_mm"][x["m"]], 1), x["p"])

    def test_series_is_not_written_into_the_dashboard_payload(self):
        for s in sandbox.SIM:
            self.assertNotIn("monthly_series", (Path(self.tmp.name) / s / "data.json").read_text("utf-8"))


class DocumentsTest(unittest.TestCase):
    def test_citation_file_has_the_required_fields(self):
        t = (ROOT / "CITATION.cff").read_text("utf-8")
        for f in ("cff-version: 1.2.0", "message:", "title:", "authors:", "type: dataset", f'repository-code: "{RC["repository"]}"'):
            self.assertIn(f, t)
        self.assertNotRegex(t, r"(?m)^doi:")                    # لا معرّف قبل إصداره
        self.assertRegex(t, r"(?m)^license: CC-BY-4\.0$")      # قرار المالك في 2026-12-14
        self.assertIn(RC["citation"]["title"], t)

    def test_guide_states_the_limits_in_both_languages(self):
        t = (ROOT / "docs/RESEARCH_DATA.md").read_text("utf-8")
        for x in ("نقطة واحدة", "مبدئية", "غير رسمية", "one point", "provisional", "unofficial", "Copernicus"):
            self.assertIn(x, t)

    def test_page_loads_only_its_own_scripts(self):
        html = (ROOT / "agews/assets/research.html").read_text("utf-8")
        self.assertIn("script-src 'self';", html)
        self.assertNotRegex(html, r"<script>|onclick=")
        self.assertIn('name="viewport"', html)


if __name__ == "__main__":
    unittest.main()


class CsvInjectionTest(unittest.TestCase):
    def test_formula_text_is_neutralised_and_numbers_kept(self):
        from agews import research
        text, n = research._csv([{"a": "=HYPERLINK(1)", "b": -1.5}, {"a": "@x", "b": "-2"}], ["a", "b"])
        self.assertIn("'=HYPERLINK(1)", text)
        self.assertIn("'@x", text)
        self.assertIn(",-1.5", text)
        self.assertIn(",-2", text)
        self.assertEqual(n, 2)

"""سجل المصادر الزراعية وأداة اختبار الاتصال: بلا شبكة، باستجابات مصطنعة."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import source_probe as SP  # noqa: E402

REG = json.loads((ROOT / "config" / "source_registry.json").read_text("utf-8"))
HAZ = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))


def fake(responses):
    """fetcher مصطنع: يطابق بداية الرابط ويعيد Fetch جاهزاً."""
    def f(url, params=None):
        for prefix, resp in responses.items():
            if url.startswith(prefix):
                return resp
        return SP.Fetch(error="غير متوقع", availability="unreachable")
    return f


def ok(obj, status=200):
    return SP.Fetch(status, json.dumps(obj).encode(), "application/json", 10)


class RegistryTest(unittest.TestCase):
    def test_required_fields_present(self):
        for s in REG["sources"]:
            missing = [k for k in REG["required_fields"] if k not in s]
            self.assertEqual(missing, [], s["source_id"])

    def test_unique_ids_and_enums(self):
        ids = [s["source_id"] for s in REG["sources"]]
        self.assertEqual(len(ids), len(set(ids)))
        for s in REG["sources"]:
            self.assertIn(s["catalog_status"], REG["enums"]["catalog_status"], s["source_id"])
            self.assertIn(s["operational_status"], REG["enums"]["operational_status"], s["source_id"])

    def test_runtime_fields_not_hand_written(self):
        """last_successful_fetch وما يشبهه تُملأ من الفحص فقط."""
        for s in REG["sources"]:
            for k in REG["runtime_fields"]:
                self.assertIsNone(s[k], f"{s['source_id']}.{k}")

    def test_hazards_are_known_and_agricultural(self):
        known = set(HAZ["hazards"])
        for s in REG["sources"]:
            self.assertTrue(s["hazards_supported"], s["source_id"])
            self.assertLessEqual(set(s["hazards_supported"]), known, s["source_id"])
            self.assertNotIn("health", s["hazards_supported"], s["source_id"])
            self.assertTrue(s["agricultural_domain"], s["source_id"])

    def test_every_operational_hazard_has_a_source(self):
        covered = {h for s in REG["sources"] for h in s["hazards_supported"]}
        for hz, h in HAZ["hazards"].items():
            if h.get("operational", True) is not False:
                self.assertIn(hz, covered, hz)

    def test_https_only_and_no_secrets(self):
        text = json.dumps(REG, ensure_ascii=False).lower()
        for bad in ("api_key=", "apikey=", "password=", "token="):
            self.assertNotIn(bad, text)
        for s in REG["sources"]:
            for k in ("api_endpoint", "documentation_url"):
                if s[k]:
                    self.assertTrue(s[k].startswith("https://"), f"{s['source_id']}.{k}")
            if s["probe"]:
                self.assertTrue(s["probe"]["url"].startswith("https://"), s["source_id"])

    def test_auth_sources_name_method(self):
        for s in REG["sources"]:
            if s["authentication_required"]:
                self.assertNotEqual(s["authentication_method"], "none", s["source_id"])

    def test_alert_eligible_only_if_tested(self):
        for s in REG["sources"]:
            if s["alert_eligible"]:
                self.assertEqual(s["catalog_status"], "available_tested", s["source_id"])

    def test_moh_excluded(self):
        self.assertNotIn("moh_dhis2", [s["source_id"] for s in REG["sources"]])


class ProbeTest(unittest.TestCase):
    def test_expand_relative_dates(self):
        t = date(2026, 12, 11)
        self.assertEqual(SP.expand("{d-1}", t), "2026-12-10")
        self.assertEqual(SP.expand("{d-40:%Y%m%d}", t), "20261101")
        self.assertEqual(SP.expand({"u": "x/{year}/"}, t), {"u": "x/2026/"})

    def test_http_200_with_error_body_is_not_ok(self):
        """Open-Meteo يعيد خطأ داخل JSON: الحالة 200 وحدها ليست نجاحاً."""
        src = {"source_id": "x", "probe": {"kind": "open_meteo", "url": "https://a.test/v1", "block": "daily", "variables": ["v"]}}
        r = SP.probe(src, fake({"https://a.test": ok({"error": True, "reason": "Daily API request limit exceeded"})}))
        self.assertEqual(r["availability"], "rate_limited")
        self.assertNotIn("last_successful_fetch", r)

    def test_missing_variable_fails(self):
        src = {"source_id": "x", "probe": {"kind": "open_meteo", "url": "https://a.test/v1", "block": "daily", "variables": ["v", "w"]}}
        r = SP.probe(src, fake({"https://a.test": ok({"daily": {"time": ["2026-12-01"], "v": [1.0]}})}))
        self.assertEqual(r["quality"], "fail")
        self.assertTrue(any("w" in x for x in r["findings"]))

    def test_open_meteo_last_valid_time_skips_nulls(self):
        src = {"source_id": "x", "probe": {"kind": "open_meteo", "url": "https://a.test/v1", "block": "daily",
                                           "variables": ["v"], "max_missing": 0.5}}
        body = {"daily": {"time": ["2026-12-01", "2026-12-02", "2026-12-03"], "v": [1.0, 2.0, None]}}
        r = SP.probe(src, fake({"https://a.test": ok(body)}))
        self.assertEqual(r["last_data_timestamp"], "2026-12-02")
        self.assertEqual(r["series"]["v"]["missing_fraction"], 0.333)
        self.assertEqual(r["availability"], "ok")
        self.assertIn("last_successful_fetch", r)

    def test_nasa_power_fill_value_is_nodata(self):
        src = {"source_id": "p", "probe": {"kind": "nasa_power", "url": "https://p.test", "variables": ["T2M_MAX"]}}
        body = {"header": {"fill_value": -999.0},
                "properties": {"parameter": {"T2M_MAX": {"20261201": 18.0, "20261202": -999.0}}}}
        r = SP.probe(src, fake({"https://p.test": ok(body)}))
        self.assertEqual(r["series"]["T2M_MAX"]["nodata_count"], 1)
        self.assertEqual(r["last_data_timestamp"], "20261201")
        self.assertEqual(r["quality"], "warn")

    def test_auth_and_tls_errors_are_recorded_not_raised(self):
        src = {"source_id": "m", "probe": {"kind": "json_keys", "url": "https://m.test/x", "paths": ["id"]}}
        r = SP.probe(src, fake({"https://m.test": SP.Fetch(401, b"", "", 5, "HTTP 401", "auth_required")}))
        self.assertEqual(r["availability"], "auth_required")
        r = SP.probe(src, fake({"https://m.test": SP.Fetch(error="TLS: certificate has expired", availability="tls_error")}))
        self.assertEqual(r["availability"], "tls_error")

    def test_empty_response(self):
        src = {"source_id": "g", "probe": {"kind": "json_keys", "url": "https://g.test", "paths": ["features"]}}
        r = SP.probe(src, fake({"https://g.test": SP.Fetch(204, b"", "", 5, availability="empty")}))
        self.assertEqual((r["availability"], r["quality"]), ("empty", "fail"))
        src["probe"]["empty_note"] = "لا أحداث"
        r = SP.probe(src, fake({"https://g.test": SP.Fetch(204, b"", "", 5, availability="empty")}))
        self.assertEqual(r["quality"], "not_assessed")

    def test_http_only_refused(self):
        self.assertEqual(SP.fetch("http://example.test/").availability, "invalid_response")

    def test_no_probe_means_not_tested(self):
        r = SP.probe({"source_id": "v", "probe": None})
        self.assertEqual(r["availability"], "not_tested")

    def test_wapor_latest_across_pages(self):
        base = "https://w.test/mapsets"
        spec = {"kind": "wapor", "url": base, "expected": ["L2-RSM-D"], "latest_for": ["L2-RSM-D"]}
        pages = {1: [{"code": "WAPOR-3.L2-RSM-D.2025-04-D3", "measureUnit": "%", "scale": "0.001", "noDataValue": "-9999"}],
                 2: [{"code": "WAPOR-3.L2-RSM-D.2026-11-D1"}], 3: []}

        def f(url, params=None):
            if url == base:
                return ok({"response": [{"code": "L2-RSM-D"}]})
            return ok({"response": pages[params["page"]]})
        r = SP.probe({"source_id": "w", "probe": spec}, f)
        self.assertEqual(r["latest"]["L2-RSM-D"]["last"], "2026-11-D1")
        self.assertEqual(r["latest"]["L2-RSM-D"]["n_rasters"], 2)
        self.assertEqual(r["quality"], "pass")

    def test_load_agri_sources_merges_probe(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "config").mkdir()
            (d / "data").mkdir()
            reg = {"sources": [{"source_id": "a", "probe": {"kind": "html", "url": "https://a"}, "last_data_timestamp": None}]}
            (d / "config" / "source_registry.json").write_text(json.dumps(reg), "utf-8")
            (d / "data" / "source_probe.json").write_text(json.dumps({"generated": "g", "results": [
                {"source_id": "a", "availability": "ok", "quality": "pass", "last_data_timestamp": "2026-11"}]}), "utf-8")
            out = SP.load_agri_sources(d)
        s = out["sources"][0]
        self.assertNotIn("probe", s)
        self.assertEqual((s["availability_status"], s["last_data_timestamp"]), ("ok", "2026-11"))


if __name__ == "__main__":
    unittest.main()

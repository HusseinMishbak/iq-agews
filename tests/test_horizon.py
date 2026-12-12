"""التحقق بأفق 1–14 يوماً: تجميع نسخة التوقع إلى أيام محلية، وقراءة المحطات، والفواصل."""
import unittest
from datetime import date

from agews import horizon as H


class RunTest(unittest.TestCase):
    def test_run_becomes_complete_local_days(self):
        # ساعة UTC رقم n من تشغيل 00Z. اليوم المحلي D+1 يبدأ بعد 21 ساعة
        r = H.run_days("2025-07-01", [float(n) for n in range(361)] + [None] * 23)
        self.assertEqual(min(r), 1)
        self.assertEqual(max(r), 14)
        self.assertEqual(r[1], (44.0, 21.0))

    def test_gap_drops_that_day_only(self):
        v = [20.0] * 361
        v[30] = None
        r = H.run_days("2025-07-01", v)
        self.assertNotIn(1, r)
        self.assertIn(2, r)

    def test_issue_dates_are_fixed_in_advance(self):
        self.assertEqual(H.issue_dates(date(2024, 3, 20), start=date(2024, 3, 14), step=3), ["2024-03-14", "2024-03-17", "2024-03-20"])

    def test_fetch_resumes_and_skips_missing_runs(self):
        import tempfile, pathlib
        calls = []

        def get(url, params, retries=1):
            calls.append(params["run"])
            if params["run"].startswith("2024-03-17"):
                raise RuntimeError("HTTP 400: The requested model run is not available")
            return [{"hourly": {"temperature_2m": [1.0] * 384}}, {"hourly": {"temperature_2m": [2.0] * 384}}]
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d, "x.json")
            govs = [{"id": "a", "lat": 1, "lon": 2}, {"id": "b", "lat": 1, "lon": 2}]
            kw = dict(get=get, sleep=lambda s: None, log=lambda *a, **k: None)
            out = H.fetch(govs, ["2024-03-14", "2024-03-17"], p, **kw)
            self.assertEqual(out["2024-03-14"]["b"]["1"], [2.0, 2.0])
            self.assertIsNone(out["2024-03-17"])
            H.fetch(govs, ["2024-03-14", "2024-03-17"], p, **kw)
            self.assertEqual(len(calls), 2)


class SkillTest(unittest.TestCase):
    def test_interval_resamples_blocks_not_rows(self):
        # 60 صفاً في كتلة زمنية واحدة: لا معلومات عن التغير بين الفترات، فلا فاصل
        one = [("2025-07-01", True, True)] * 30 + [("2025-07-01", False, True)] * 30
        self.assertIsNone(H.skill(one)["pod_ci"])
        many = [(f"2025-{m:02d}-01", (m + i) % 2 == 0, True) for m in range(1, 13) for i in range(5)]
        r = H.skill(many)
        self.assertLess(r["pod_ci"][0], r["pod"])
        self.assertGreater(r["pod_ci"][1], r["pod"])
        self.assertEqual(r, H.skill(many))          # بذرة ثابتة

    def test_few_events_hide_the_rate(self):
        r = H.skill([("2025-07-01", True, True)] * 3 + [("2025-08-01", False, False)] * 90)
        self.assertIsNone(r["pod"])
        self.assertEqual(r["hits"], 3)

    def test_window_needs_every_day(self):
        fc = {"2025-07-01": {"a": {str(k): [50, 30] for k in range(1, 8)}}}
        obs = {"a": {f"2025-07-{d:02d}": (50, 30) for d in range(2, 9)}}
        lv = lambda g, days, v: 1 if max(v) >= 50 else 0  # noqa: E731
        self.assertEqual(H.window_rows(fc, obs, (1, 7), lv, lv), [("2025-07-01", "a", 1, 1)])
        del obs["a"]["2025-07-05"]
        self.assertEqual(H.window_rows(fc, obs, (1, 7), lv, lv), [])

    def test_lead_errors_against_climatology(self):
        fc = {"2025-07-01": {"a": {"1": [41, 30]}}, "2025-07-04": {"a": {"1": [43, 30]}}}
        obs = {"a": {"2025-07-02": (40, 30), "2025-07-05": (40, 30)}}
        e = H.lead_errors(fc, obs, 1, 0, {"a": {"07": 38.0}})
        self.assertEqual((e["n"], e["bias"], e["mae"], e["clim_mae"]), (2, 2.0, 2.0, 2.0))

    def test_skill_ends_where_gain_over_climatology_is_not_shown(self):
        e = lambda lo: {"tmax": {"gain_ci": lo}}  # noqa: E731
        self.assertEqual(H.skill_to_day({"1": e([1, 2]), "2": e([0.1, 2]), "3": e([-0.1, 2]), "4": e([1, 2])}), 2)
        self.assertEqual(H.skill_to_day({"1": e(None)}), 0)

    def test_gain_interval_spans_zero_for_useless_forecast(self):
        days = [f"2025-{m:02d}-01" for m in range(1, 13)]
        obs = {"a": {H._target(d, 1): (40, 30) for d in days}}
        clim = {"a": {f"{m:02d}": 38.0 for m in range(1, 13)}}
        good = {d: {"a": {"1": [40.5, 30]}} for d in days}
        poor = {d: {"a": {"1": [40 if i % 2 else 44, 30]}} for i, d in enumerate(days)}
        self.assertEqual(H.lead_errors(good, obs, 1, 0, clim)["gain_ci"], [1.5, 1.5])
        lo, hi = H.lead_errors(poor, obs, 1, 0, clim)["gain_ci"]
        self.assertTrue(lo < 0 < hi)

    def test_published_results_are_honest(self):
        import json
        r = json.loads((H.ROOT / "config/horizon_verification.json").read_text("utf-8"))
        self.assertEqual(set(r["targets"].values()), {"no_target"})       # لا هدف رسمياً بعد
        self.assertFalse(r["bias_trial"]["applied"])
        self.assertEqual(len(r["references"]["gsod"]["leads"]), 14)
        t = json.loads((H.ROOT / "config/verification_protocol.json").read_text("utf-8"))["targets"]
        for x in t.values():
            self.assertTrue(all(x[k] is None for k in ("pod_min", "far_max")) or (x["set_by"] and x["set_on"] and x["reference"]))

    def test_target_counts_only_for_later_data(self):
        t = {"pod_min": 0.6, "far_max": 0.4, "set_by": "x", "set_on": "2026-01-01"}
        m = {"pod_ci": [0.65, 0.8], "far_ci": [0.1, 0.3]}
        self.assertEqual(H.verdict({}, m, "2026-05-01"), "no_target")
        self.assertEqual(H.verdict(t, m, "2025-05-01"), "target_after_data")
        self.assertEqual(H.verdict(t, m, "2026-05-01"), "met")
        self.assertEqual(H.verdict(t, {**m, "pod_ci": [0.5, 0.8]}, "2026-05-01"), "not_shown")
        self.assertEqual(H.verdict(t, {"pod_ci": None, "far_ci": None}, "2026-05-01"), "not_shown")


if __name__ == "__main__":
    unittest.main()

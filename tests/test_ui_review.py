"""توصيات المراجعة النهائية للواجهة: حالة اليوم أولاً، ودرجة التحقق بجانب كل خطر، والنصوص التقنية مطوية."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
APP = (ASSETS / "app.js").read_text("utf-8")
BULLETIN = (ASSETS / "bulletin.js").read_text("utf-8")
CONF = json.loads((ROOT / "config/hazard_confidence.json").read_text("utf-8"))
HAZARDS = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]
# اللغات المفعَّلة فقط: لغة غير مكتملة (الكردية الآن) تعود مفاتيحها الناقصة إلى العربية
LANGS = {f.stem: d for f in (ASSETS / "i18n").glob("*.json") if (d := json.loads(f.read_text("utf-8"))).get("_complete")}


def today_view():
    start = APP.index("V.today = ")
    return APP[start:APP.index("V.governorate = ", start)]


class TodayFirst(unittest.TestCase):
    def test_film_autoplays_muted_with_a_sound_button(self):
        video = re.search(r"<video [^>]*>", APP)[0]
        for attr in ("muted", "playsinline", "controls", "loop"):
            self.assertIn(attr, video)
        # التشغيل التلقائي مشروط: لا مع توفير البيانات أو 2G أو تقليل الحركة
        self.assertIn("heroAuto ? 'autoplay", video)
        for cond in ("saveData", "2g", "prefers-reduced-motion"):
            self.assertIn(cond, APP)
        self.assertIn("let heroMuted = true", APP)
        self.assertIn('id="hero-sound"', APP)
        self.assertIn('aria-pressed', APP)

    def test_film_url_carries_the_file_fingerprint(self):
        video = re.search(r"<video [^>]*>", APP)[0]
        self.assertIn("hero-film.mp4?v=${MEDIA_V}", video)
        self.assertIn('payload["media_v"]', (ROOT / "agews" / "report.py").read_text("utf-8"))

    def test_film_opens_the_page_at_full_width_then_the_status(self):
        # قرار المستخدم (2026-12-13): الفيلم أعلى الصفحة الرئيسية وبعرضها الكامل، وحالة اليوم تليه مباشرة
        v = today_view()
        self.assertLess(v.index("agews-hero-video"), v.index('<section class="hero">'))
        self.assertLess(v.index('<section class="hero">'), v.index("today.action_title"))
        css = (ROOT / "agews" / "assets" / "style.css").read_text("utf-8")
        self.assertIn("main > .hero-film { width: 100%; }", css)


class Confidence(unittest.TestCase):
    def test_every_operational_hazard_has_a_known_grade(self):
        ops = sorted(k for k, h in HAZARDS.items() if h.get("operational"))
        self.assertEqual(sorted(CONF["hazards"]), ops)
        for k, c in CONF["hazards"].items():
            self.assertIn(c["grade"], CONF["grades"], k)
            self.assertTrue(c["note"], k)

    def test_evidence_files_exist(self):
        for k, c in CONF["hazards"].items():
            if c["evidence"]:
                self.assertTrue((ROOT / c["evidence"]).is_file(), k)

    def test_weak_and_context_match_what_was_measured(self):
        g = {k: c["grade"] for k, c in CONF["hazards"].items()}
        self.assertEqual(g["dust"], "weak")
        self.assertEqual(g["flood"], "context")
        self.assertTrue(HAZARDS["flood"].get("context_only"))

    def test_grades_and_notes_have_labels_in_every_language(self):
        for lang, d in LANGS.items():
            for key in ["conf.label", "conf.title"] + [f"conf.{x}" for x in CONF["grades"]]:
                self.assertIn(key, d, (lang, key))
        en = LANGS["en"]["_data"]
        for k, c in CONF["hazards"].items():
            self.assertIn(c["note"], en, k)

    def test_shown_in_dashboard_bulletin_and_payload(self):
        self.assertIn("confTag(k)", APP)
        self.assertIn("confNote(k)", APP)
        self.assertIn("confTag(k)", BULLETIN)
        self.assertIn("conf.title", BULLETIN)
        self.assertIn('"confidence"', (ROOT / "agews/report.py").read_text("utf-8"))


class TechnicalTextFolded(unittest.TestCase):
    def test_file_paths_and_field_names_sit_in_technical_details(self):
        for needle in ("inputs/action_status.csv", "AS.policy_ar"):
            i = APP.index(needle)
            self.assertGreater(i, APP.rindex('<details class="tech">', 0, i), needle)
            self.assertLess(APP.rindex('<details class="tech">', 0, i), i)
            self.assertEqual(APP.count("</details>", APP.rindex('<details class="tech">', 0, i), i), 0, needle)

    def test_sector_codes_are_named(self):
        self.assertIn("agricultural_domain || []).map(domName)", APP)
        self.assertNotIn("agricultural_domain || []).map(esc)", APP)

    def test_reference_intro_has_no_developer_wording(self):
        self.assertNotIn("بلا حذف", LANGS["ar"]["ref.intro"])


class BulletinAndTouch(unittest.TestCase):
    def test_quiet_governorates_are_summarised_only_in_the_all_governorates_report(self):
        self.assertIn("quiet.push(r); return;", BULLETIN)
        cond = BULLETIN[BULLETIN.index("if (govSel === 'all' && !rows.some"):BULLETIN.index("quiet.push(r)")]
        self.assertIn("z.level > 0", cond)
        self.assertIn("z.recovery", cond)
        self.assertIn("log.some", cond)
        self.assertIn("bul.quiet_title", BULLETIN)
        for d in LANGS.values():
            self.assertIn("{n}", d["bul.quiet_title"])

    def test_touch_targets_are_44px_on_touch_screens(self):
        css = (ASSETS / "style.css").read_text("utf-8")
        block = css[css.index("@media (pointer: coarse)"):]
        for sel in ("#lang button", "select", "details:not(.row) > summary", 'main a[href*="bulletin.html"]'):
            self.assertIn(sel, block)


if __name__ == "__main__":
    unittest.main()


class GlossaryLinkTest(unittest.TestCase):
    """روابط #reference:<مدخل> في اللوحة يجب أن تشير إلى مدخل موجود في مسرد المرجع."""

    def test_every_glossary_link_has_an_entry(self):
        import re
        js = (Path(__file__).resolve().parent.parent / "agews" / "assets" / "app.js").read_text("utf-8")
        entries = set(re.findall(r"'([a-z_]+)'", re.search(r"const GLOSSARY = \[([^\]]*)\]", js).group(1)))
        linked = set(re.findall(r"gloLink\('([a-z_]+)'", js))
        research = (Path(__file__).resolve().parent.parent / "agews" / "assets" / "research.js").read_text("utf-8")
        linked |= set(re.findall(r"index\.html#reference:([a-z_]+)", research))
        self.assertTrue(linked)
        self.assertLessEqual(linked, entries)

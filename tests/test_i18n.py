"""اختبارات بنية الترجمة: كل مفتاح مستخدم موجود، والملفات متسقة، والمعرّفات لا تُترجم."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
APP = (ASSETS / "app.js").read_text("utf-8") + (ASSETS / "bulletin.js").read_text("utf-8") + (ASSETS / "research.js").read_text("utf-8")
INDEX = (ASSETS / "index.html").read_text("utf-8")
LANGS = {f.stem: json.loads(f.read_text("utf-8")) for f in (ASSETS / "i18n").glob("*.json")}
VIEWS = ["today", "governorate", "tasks", "reference", "knowledge", "overview", "drought", "climate", "water", "health", "environment", "sources", "indicators", "alerts",
         "performance", "reports"]
REF_VIEWS = ["overview", "drought", "climate", "water", "health", "environment", "sources", "indicators", "alerts", "performance", "reports"]
STATES = ["ok", "stale", "missing", "out_of_season", "no_report", "no_value", "not_computed", "skipped"]


def used_keys():
    keys = set(re.findall(r"\btr?\('([a-z_]+\.[a-z0-9_.]+)'", APP))
    keys |= {f"nav.{v}" for v in VIEWS}          # t('nav.' + id)
    keys |= {f"ref.{v}" for v in REF_VIEWS}      # t('ref.' + id)
    keys |= {f"state.{s}" for s in STATES}       # t('state.' + c.state)
    return keys | set(re.findall(r'data-i18n="([a-z.]+)"', INDEX))


class I18nTest(unittest.TestCase):
    def test_arabic_is_complete_and_rtl(self):
        ar = LANGS["ar"]
        self.assertTrue(ar["_complete"])
        self.assertEqual(ar["_dir"], "rtl")
        missing = sorted(k for k in used_keys() if k not in ar)
        self.assertEqual(missing, [], "مفاتيح مستخدمة بلا ترجمة عربية")

    def test_every_state_returned_by_the_ui_has_a_label(self):
        returned = set(re.findall(r"state: '([a-z_]+)'", APP)) | set(re.findall(r"'(stale|ok|no_report|missing)'", APP))
        self.assertTrue(returned <= set(STATES), returned - set(STATES))

    def test_other_languages_follow_the_same_contract(self):
        for lang, d in LANGS.items():
            self.assertIn(d.get("_dir"), ("rtl", "ltr"), lang)
            if d.get("_complete"):                  # لغة تُفعَّل يجب أن تغطي كل المفاتيح
                self.assertEqual(sorted(k for k in used_keys() if k not in d), [], lang)

    def test_no_interface_text_is_hard_coded(self):
        """كل نص عربي في app.js وbulletin.js مفتاح في ملف الترجمة، عدا رسالة ما قبل تحميله وقيم تُقارَن بالبيانات."""
        allowed = {"ناجح", "فشل", "مفتوح", "جارٍ"}
        code = re.sub(r"/\*.*?\*/", "", APP, flags=re.S)
        bad = []
        for line in code.splitlines():
            line = re.sub(r"(^|\s)//.*$", "", line)
            if "لم يُعثر على data.js" in line or "const CONF_COLOR" in line:   # درجة الثقة قيمة من البيانات
                continue
            for a in allowed:
                line = line.replace(f"=== '{a}'", "").replace(f"!== '{a}'", "")
            if re.search(r"[ء-ي]", line):
                bad.append(line.strip()[:90])
        self.assertEqual(bad, [])

    def test_static_page_text_matches_its_key(self):
        """index.html يعرض النص قبل تحميل الترجمة: يجب أن يطابق ملفها."""
        pairs = re.findall(r'data-i18n="([a-z.]+)">([^<]*)<', INDEX)
        self.assertEqual(len(pairs), 5)
        for key, text in pairs + [("page.title", re.search(r"<title>(.*?)</title>", INDEX)[1])]:
            self.assertEqual(LANGS["ar"][key], text)

    def test_bulletin_has_no_inline_script(self):
        html = (ASSETS / "bulletin.html").read_text("utf-8")
        self.assertIn("script-src 'self';", html)
        self.assertNotRegex(html, r"<script>|onclick=")

    def test_no_unused_text_keys(self):
        self.assertEqual(sorted(k for k in LANGS["ar"] if k.startswith("txt.") and k not in used_keys()), [])

    def test_keys_are_language_neutral(self):
        for k in LANGS["ar"]:
            self.assertRegex(k, r"^[a-z_][a-z0-9_.]*$", k)

    def test_placeholders_match_across_languages(self):
        ar = LANGS["ar"]
        for lang, d in LANGS.items():
            for k, v in d.items():
                if k.startswith("_") or k not in ar:
                    continue
                self.assertEqual(set(re.findall(r"\{(\w+)\}", v)), set(re.findall(r"\{(\w+)\}", ar[k])), f"{lang}:{k}")


if __name__ == "__main__":
    unittest.main()

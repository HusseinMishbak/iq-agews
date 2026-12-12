"""وضوح الواجهة: تباين النص ≥ 4.5 لكل مستوى، ورمز لا يعتمد على اللون، ولوحة المفاتيح."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "agews/assets/style.css").read_text("utf-8")
APP = (ROOT / "agews/assets/app.js").read_text("utf-8")
VAR = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{3,6})", CSS.split("@media print")[0]))   # ألوان الشاشة؛ الطباعة تبدّل بعضها


def lum(h):
    h = h.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class AccessTest(unittest.TestCase):
    def test_level_labels_are_readable(self):
        dark = re.search(r"\.lv1, \.lv2, \.lvn,.*?color: (#\w+)", CSS)[1]
        lv = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["levels"]
        ink = {"0": "#fff", "1": dark, "2": dark, "3": "#fff"}
        for k, v in lv.items():
            self.assertEqual(v["color"].lower(), VAR[f"l{k}"].lower())
            self.assertGreaterEqual(contrast(v["color"], ink[k]), 4.5, v["name"])
        self.assertGreaterEqual(contrast(VAR["na"], dark), 4.5)

    def test_text_colours_are_readable_on_white_and_page(self):
        for name in ("ink", "muted", "navy", "warn-ink", "l0", "l3"):
            for bg in ("#fff", VAR["bg"]):
                self.assertGreaterEqual(contrast(VAR[name], bg), 4.5, (name, bg))

    def test_alert_badges_are_readable_and_marked(self):
        found = re.findall(r"\.badge\.lv(\d) \{ background: var\(--(l\d)\);(?: color: (#\w+);)? \}", CSS)
        self.assertEqual([k for k, *_ in found], ["1", "2", "3"])
        for k, var, ink in found:
            self.assertEqual(var, f"l{k}")
            self.assertGreaterEqual(contrast(VAR[var], ink or "#1b1200"), 4.5, k)
            self.assertIn(f'.badge.lv{k}::before {{ content: "{"!" * int(k)} "', CSS)

    def test_hero_text_and_map_names_are_readable(self):
        self.assertGreaterEqual(contrast(VAR["hero"], "#fff"), 4.5)
        self.assertGreaterEqual(contrast(VAR["foot"], "#fff"), 4.5)
        self.assertIn("MARK = { 1: '!', 2: '!!', 3: '!!!' }", APP)   # الخريطة لا تعتمد على اللون وحده

    def test_pages_fit_a_phone(self):
        for page in ("index.html", "bulletin.html"):
            self.assertIn('name="viewport"', (ROOT / "agews/assets" / page).read_text("utf-8"), page)

    def test_arabic_map_names_are_not_split(self):
        self.assertNotIn("<tspan", APP)   # محرك Safari يقطّع الكلمة العربية عند tspan

    def test_levels_do_not_rely_on_colour_alone(self):
        marks = re.findall(r'\.pill\.lv(\w)::before \{ content: "([^"]+)"', CSS)
        self.assertEqual({k for k, _ in marks}, {"0", "1", "2", "3", "n"})
        self.assertEqual(len({m for _, m in marks}), 5)

    def test_governorate_cells_work_from_the_keyboard(self):
        self.assertIn("el.tabIndex = 0", APP)
        self.assertIn("e.key !== 'Enter'", APP)
        self.assertIn(":focus-visible", CSS)


if __name__ == "__main__":
    unittest.main()

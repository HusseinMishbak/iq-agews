"""بطاقات النماذج وسجل التراخيص: مولَّدة من الإعداد ومطابقة له، ولا تدّعي اعتماداً، وتوسم مصادر Open-Meteo بغير التجاري."""
import json
import unittest
from pathlib import Path

import model_cards as M

ROOT = Path(__file__).resolve().parent.parent


class ModelCardsTest(unittest.TestCase):
    def test_written_documents_match_the_config(self):
        self.assertEqual(M.OUT["cards"].read_text("utf-8"), M.cards())
        self.assertEqual(M.OUT["licences"].read_text("utf-8"), M.licences())

    def test_every_operational_hazard_has_a_card(self):
        H = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]
        text = M.cards()
        for hz in H:
            if hz != "health":
                self.assertIn(f"(`{hz}`)", text)

    def test_approved_counts_follow_the_register(self):
        thr = json.loads((ROOT / "config/threshold_register.json").read_text("utf-8"))["entries"]
        approved = sum(1 for t in thr if t.get("approval"))
        self.assertEqual(M.cards().count("، المعتمد منها 0 |") == len({t["hazard"] for t in thr}), approved == 0)

    def test_open_meteo_sources_are_marked_non_commercial(self):
        S = json.loads((ROOT / "config/source_registry.json").read_text("utf-8"))["sources"]
        n = sum(1 for s in S if s["source_id"].startswith("om_"))
        self.assertEqual(M.licences().count("(عبر Open-Meteo: غير تجاري)"), n)

    def test_unknown_or_unverified_licences_are_not_shown_as_confirmed(self):
        self.assertEqual(M.licence_status("غير محدد"), "غير معروف")
        self.assertEqual(M.licence_status("شروط FAO (يحتاج تحقق من الترخيص الدقيق قبل إعادة النشر)"), "يحتاج تحققاً")
        self.assertEqual(M.licence_status("مقيد"), "مقيد")
        self.assertEqual(M.licence_status("CC-BY 4.0 (ERA5-Land)"), "مذكور في المصدر")


if __name__ == "__main__":
    unittest.main()

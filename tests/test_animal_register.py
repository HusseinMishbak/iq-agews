import json
import unittest
from pathlib import Path

import verify_animal_register as V

HIST = {"SAT 2": "2022–2023", "O": "1957، 2010، 2025", "note": "x"}


def item(d, dis="FMD", src="promed_repost", conf=True, sero=()):
    return {"source_type": src, "date": d, "disease": dis, "confirmed": conf, "serotypes": list(sero)}


class AnimalRegister(unittest.TestCase):
    def test_family_and_wahis_score(self):
        self.assertEqual(V.family("Foot and mouth disease virus (Inf. with) "), "FMD")
        self.assertEqual(V.family("High pathogenicity avian influenza viruses (Inf. with) (poultry)"), "HPAI")
        self.assertIsNone(V.family("Influenza A viruses of high pathogenicity (Inf. with) (non-poultry including wild birds) (2017-)"))
        self.assertEqual(V.wahis_score("Recurrence of an eradicated disease", "HPAI"), 3)
        self.assertEqual(V.wahis_score("Unexpected change or increase", "FMD"), 2)
        self.assertEqual(V.wahis_score("Recurrence", "FMD"), 2)          # حد الأمراض العابرة
        self.assertEqual(V.wahis_score("Recurrence", None), 1)

    def test_register_score_new_serotype(self):
        y = V.first_years(HIST)
        self.assertEqual(y["SAT 2"], [2022, 2023])
        self.assertEqual(V.register_score(item("2022-05-01", sero=["SAT 2"]), y), 3)
        self.assertEqual(V.register_score(item("2023-02-01", sero=["SAT 2"]), y), 2)
        self.assertEqual(V.register_score(item("2023-02-01"), y), 2)
        self.assertIsNone(V.register_score(item("2023-02-01", conf=False), y))

    def test_month_shift(self):
        self.assertEqual(V.month_shift("2023-01", -1), "2022-12")
        self.assertEqual(V.month_shift("2023-12", 1), "2024-01")

    def test_agreement_same_month_and_tolerance(self):
        w = [{"event_id": 1, "start": "2023-01-03", "disease": "Foot and mouth disease virus (Inf. with) ", "reason": "Unexpected change or increase"},
             {"event_id": 2, "start": "2020-05-09", "disease": "High pathogenicity avian influenza viruses (Inf. with) (poultry)", "reason": "Recurrence of an eradicated disease"},
             {"event_id": 3, "start": "2005-01-01", "disease": "Foot and mouth disease virus (Inf. with) ", "reason": "x"}]
        r = [item("2023-02-04", sero=["SAT 2"]), item("2023-01-16", conf=False), item("2020-06-30", dis="HPAI", src="fsm"),
             item("2023-01-27", src="woah_repost")]
        a = V.agreement(w, r, HIST, 0)
        self.assertEqual((a["wahis_events"], a["wahis_found"], a["register_episodes"], a["register_found"]), (2, 1, 3, 1))
        self.assertEqual(a["scored_pairs"], 0)                          # العنصر المطابق غير مؤكد
        b = V.agreement(w, r, HIST, 1)
        self.assertEqual((b["wahis_found"], b["register_found"]), (2, 3))
        self.assertEqual([(p["event_id"], p["wahis_score"], p["register_score"]) for p in b["pairs"]], [(1, 2, 2), (2, 3, 2)])
        self.assertEqual(b["score_equal"], 1)

    def test_register_file_facts_only_with_sources(self):
        r = json.loads((Path(V.__file__).parent / "config" / "animal_disease_register2.json").read_text("utf-8"))
        for i in r["register"]:
            self.assertTrue(i["url"].startswith("https://"), i)
            self.assertIn(i["source_type"], ("wrlfmd_lab", "promed_repost", "woah_repost", "fsm"))


if __name__ == "__main__":
    unittest.main()

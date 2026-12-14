import unittest

import reference_wahis as W


class Wahis(unittest.TestCase):
    def test_country_id(self):
        self.assertEqual(W.country_id([{"areaId": 1, "isoCode": "SYR"}, {"areaId": 113, "isoCode": "IRQ"}]), 113)

    def test_paging(self):
        pages = [{"list": [{"eventId": 1}, {"eventId": 2}], "totalSize": 3}, {"list": [{"eventId": 3}], "totalSize": 3}]
        calls = []

        def fetch(path, body):
            calls.append(body["pageNumber"])
            return pages[body["pageNumber"]]
        self.assertEqual(len(W.events(113, fetch=fetch, page=2)), 3)
        self.assertEqual(calls, [0, 1])

    def test_summarise(self):
        rep = [{"eventId": 7, "eventStartDate": "2025-01-15T00:00", "disease": "FMD", "subType": "SAT1", "reason": "New strain",
                "submissionDate": "2025-05-05T10:00", "eventStatus": "Stable"},
               {"eventId": 8, "eventStartDate": "2024-07-01T00:00", "disease": "Surra", "subType": None, "reason": "Recurrence",
                "submissionDate": "2025-11-24T10:00", "eventStatus": "Stable"}]
        s = W.summarise(rep)
        self.assertEqual([e["event_id"] for e in s["events"]], [8, 7])
        self.assertEqual(s["by_disease"], {"FMD": 1, "Surra": 1})
        self.assertEqual(s["by_start_month"]["01"], 1)
        self.assertEqual(s["events"][1]["latest_report"], "2025-05-05")


if __name__ == "__main__":
    unittest.main()

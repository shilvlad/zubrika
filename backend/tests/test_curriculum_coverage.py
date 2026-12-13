import unittest
from app.modules.content.coverage import BASELINE, fraction, section_report

class CurriculumCoverageTest(unittest.TestCase):
    def test_unknown_not_zero_or_complete(self):
        self.assertIsNone(fraction(None, None)["percent"])
        self.assertIsNone(fraction(0, 0)["percent"])
        self.assertEqual(fraction(0, 5)["percent"], 0)
        self.assertEqual(fraction(3, 5)["percent"], 60)

    def test_reference_is_not_a_complete_knowledge_inventory(self):
        self.assertFalse(BASELINE["knowledge_inventory_complete"])
        self.assertFalse(BASELINE["topic_inventory_complete"])
        expected = [code for s in BASELINE["sections"] for code in s["topics"]]
        self.assertEqual(len(expected), 50)
        self.assertEqual(len(set(expected)), 50)
        self.assertEqual(len(BASELINE["sections"]), 8)

    def test_absence_and_empty_topics_reported_separately(self):
        rows = section_report(BASELINE, {"h7-w-p2"}, set())
        section = next(r for r in rows if r["id"] == "150.5.1.2")
        self.assertEqual(section["state"], "partial")
        self.assertEqual(section["empty_codes"], ["h7-w-p2"])
        self.assertEqual(section["missing_codes"], ["h7-w-p3"])
        self.assertEqual(section["mapped_topics"]["percent"], 50)
        self.assertEqual(section["populated_topics"]["percent"], 0)

    def test_all_mapped_topics_do_not_certify_regional_history(self):
        codes = {c for s in BASELINE["sections"] for c in s["topics"]}
        rows = section_report(BASELINE, codes, codes)
        self.assertEqual(sum(r["state"] == "mapped_nodes_populated" for r in rows), 7)
        regional = next(r for r in rows if r["regional"])
        self.assertEqual(regional["state"], "not_assessed")
        self.assertIsNone(regional["populated_topics"]["percent"])

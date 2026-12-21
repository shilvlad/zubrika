import copy
import json
import unittest

from validate_fop_scope import InvalidScope, SCOPE, report, validate_numbered


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.scope = json.loads((SCOPE / "programs.json").read_text(encoding="utf-8"))

    def example(self, **kwargs):
        return dict(subject="history", grade=7, level="basic", area="content", section="150.5.2",
                    kind="knowledge", verification="independent-check", artifact="history-g7:one", revision=1,
                    **kwargs)

    def test_denominator_is_not_coverage(self):
        result = report(self.scope, [])
        self.assertEqual((result["basic_tracks"], result["advanced_tracks"]), (33, 14))
        self.assertEqual(result["reviewed_links"], 0)

    def test_missing_advanced_track_is_not_complete_inventory(self):
        self.scope["tracks"].pop()
        with self.assertRaisesRegex(InvalidScope, "all 47"):
            report(self.scope, [])

    def test_all_numbered_roots_must_be_present(self):
        numbered = json.loads((SCOPE / "numbered-sections.json").read_text(encoding="utf-8"))
        self.assertGreater(validate_numbered(self.scope, numbered), 300)
        numbered["tracks"][0]["content"].pop(self.scope["tracks"][0]["content"][0]["section"])
        with self.assertRaisesRegex(InvalidScope, "missing official root"):
            validate_numbered(self.scope, numbered)

    def test_local_scope_requires_edition_and_observation(self):
        row = dict(self.example(), area="regional", section="150.5.3",
                   kind="local-study", verification="teacher-observation")
        with self.assertRaisesRegex(InvalidScope, "official local edition"):
            report(self.scope, [row])
        row["regional_edition"] = "https://example.org/program"
        self.assertEqual(report(self.scope, [row])["reviewed_links"], 1)

    def test_lab_cannot_be_marked_verified_by_a_question(self):
        row = dict(self.example(), subject="physics", section="153.3",
                   kind="lab", verification="rubric")
        with self.assertRaisesRegex(InvalidScope, "practical observation"):
            report(self.scope, [row])

    def test_wrong_grade_and_duplicates_rejected(self):
        row = self.example()
        with self.assertRaisesRegex(InvalidScope, "outside track"):
            report(self.scope, [dict(row, grade=8)])
        with self.assertRaisesRegex(InvalidScope, "duplicate evidence"):
            report(self.scope, [row, copy.deepcopy(row)])


if __name__ == "__main__":
    unittest.main()

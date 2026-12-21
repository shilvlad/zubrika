import unittest

from app.modules.content.knowledge import item_grades
from app.modules.content.models import TopicCurriculum
from app.modules.content.scope import BASIC_SCOPE, valid_scope_code


class CurriculumScopeTests(unittest.TestCase):
    def test_scope_is_explicit_and_backward_compatible(self):
        for table, entity in (
            (TopicCurriculum.__table__, "topic_id"),
            (item_grades, "knowledge_item_id"),
        ):
            with self.subTest(table=table.name):
                self.assertEqual(list(table.primary_key.columns.keys()),
                                 [entity, "curriculum_id", "grade_id", "scope_code"])
                self.assertEqual(table.c.scope_code.server_default.arg, BASIC_SCOPE)
                self.assertFalse(table.c.scope_code.nullable)

    def test_validate_only_canonical_scope_codes(self):
        for value in ("basic", "advanced", "shared", "region-ru-mow", "region-ru-77", "region-1"):
            with self.subTest(value=value):
                self.assertTrue(valid_scope_code(value))
        for value in ("", "base", "BASIC", "region-", "Region-ru-mow", "region-ru--mow",
                      "region-ru-mow-", "region-ru_mow", "region-ru/mow", "region-" + "a" * 58,
                      "region-ru-mow\n"):
            with self.subTest(value=value):
                self.assertFalse(valid_scope_code(value))

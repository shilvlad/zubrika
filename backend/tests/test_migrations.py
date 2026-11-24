import unittest
from alembic.config import Config
from alembic.script import ScriptDirectory


class MigrationTests(unittest.TestCase):
    def test_single_head(self):
        script = ScriptDirectory.from_config(Config("alembic.ini"))
        self.assertEqual(len(script.get_heads()), 1)
        self.assertIsNotNone(script.get_revision("0001_domain_schemas"))

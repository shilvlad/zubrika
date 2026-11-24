import unittest
from alembic.config import Config
from alembic.script import ScriptDirectory


class MigrationTests(unittest.TestCase):
    def test_single_head(self):
        self.assertEqual(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head(), "0001_domain_schemas")

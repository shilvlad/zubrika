import unittest
from unittest.mock import patch
from app.db import database_url


class DatabaseConfigTests(unittest.TestCase):
    @patch.dict("os.environ", {"POSTGRES_PASSWORD": "a@b:/#%?", "DB_HOST": "db"})
    def test_special_characters_in_password(self):
        url = database_url()
        self.assertEqual(url.password, "a@b:/#%?")
        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.host, "db")

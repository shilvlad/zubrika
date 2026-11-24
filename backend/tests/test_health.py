import json
import unittest
from unittest.mock import patch

from app.main import health, live


class HealthTests(unittest.TestCase):
    def test_live(self):
        self.assertEqual(live(), {"status": "ok"})

    @patch("app.main.check_database", return_value=True)
    def test_healthy(self, _mock):
        response = health()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.body)["database"], "ok")

    @patch("app.main.check_database", return_value=False)
    def test_unhealthy(self, _mock):
        response = health()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(json.loads(response.body)["status"], "degraded")

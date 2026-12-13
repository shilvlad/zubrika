import unittest
from classify_ci import classify

class RoutingTests(unittest.TestCase):
    def test_editorial(self):
        for p in ("data/history/grade7/world/chapter1/events.csv", "data/mathematics/grade7/items.csv", "data/history/grade7/federal_review_inventory.json"):
            self.assertEqual(classify([p]), "content")
    def test_fail_closed(self):
        for p in ("backend/app/main.py", "frontend/src/main.ts", "deploy/scripts/publish_grade7_dev.py", ".github/workflows/ci.yml", "data/history/grade7/script.py", "data/history/grade7/manifest.json", "compose.yaml"):
            self.assertEqual(classify(["data/history/grade7/world/chapter1/events.csv", p]), "full")
        self.assertEqual(classify([]), "full")

if __name__ == "__main__":
    unittest.main()

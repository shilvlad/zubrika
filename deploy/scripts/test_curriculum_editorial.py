"""Run with python3 -m unittest discover -s deploy/scripts -p test_curriculum_editorial.py."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import validate_curriculum_editorial as validator


class EditorialValidationTest(unittest.TestCase):
    def setUp(self):
        self.batch = {
            "schema_version": 1, "stage": validator.DRAFT_STAGE, "grade": 10,
            "subject": "mathematics", "strand": "algebra", "level": "basic",
            "school_year": "2026/27",
            "source": {"url": "https://example.org/program", "sections": ["111.7.2.2"]},
            "items": [{
                "external_id": "g10-mathematics-sine",
                "card": {"title": "Синус", "definition": "Вертикальная координата."},
                "question": {"prompt": "Чему равен sin(0)?", "options": ["1", "0", "−1", "2"],
                             "correct_index": 1, "explanation": "Начальная точка: (1; 0)."},
            }],
        }

    def reject(self, path, value, message):
        batch = deepcopy(self.batch)
        node = batch
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        with self.assertRaisesRegex(validator.ValidationError, message):
            validator.validate_batch(batch, "fixture.json", {})

    def test_batch(self):
        self.assertEqual(validator.validate_batch(self.batch, "fixture.json", {}), 1)

    def test_metadata(self):
        for field, value in [("stage", "published"), ("schema_version", True), ("grade", 12),
                             ("school_year", "2026/28"), ("level", "mixed"), ("strand", "bad slug")]:
            with self.subTest(field=field):
                self.reject([field], value, f"{field}|draft stage")

    def test_invalid_source(self):
        for url in ("http://example.org", "https://user@example.org", "https://", "https://example.org/a b"):
            self.reject(["source", "url"], url, "source.url")
        self.reject(["source", "sections"], [], "sections")
        self.reject(["source", "sections"], ["bad"], "match")
        self.reject(["source", "sections"], ["111", "111"], "duplicate")

    def test_id_namespace(self):
        self.reject(["items", 0, "external_id"], "g11-mathematics-sine", "namespace")

    def test_duplicate_between_files(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            for name in ("b.json", "a.json"):
                (path / name).write_text(json.dumps(self.batch), encoding="utf-8")
            with self.assertRaisesRegex(validator.ValidationError, r"b\.json.*duplicate.*a\.json"):
                validator.validate_directory(path)

    def test_choices(self):
        q = ["items", 0, "question"]
        for invalid in (False, "1", 1.0, -1, 4):
            self.reject(q + ["correct_index"], invalid, "zero-based integer")
        self.reject(q + ["options"], ["1", "0", "−1"], "four options")
        self.reject(q + ["options"], ["1", "Ａ  b", "a\tB", "2"], "distinct normalized")
        self.reject(q + ["options"], ["1", "0", "−1", "-1"], "distinct normalized")
        self.reject(q + ["explanation"], "x" * 2001, "2000")

    def test_duplicate_json_key(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "batch.json"
            p.write_text('{"grade": 10, "grade": 11}', encoding="utf-8")
            with self.assertRaisesRegex(validator.ValidationError, "duplicate key"):
                validator.read_batch(p)

    def test_empty_directory(self):
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(validator.ValidationError, "at least one"):
                validator.validate_directory(Path(temp))

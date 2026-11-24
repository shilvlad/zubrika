import tempfile
import unittest
from pathlib import Path
from app.modules.content.import_csv import load_bundle, integer, ImportFailure

class CSVTests(unittest.TestCase):
    def test_strict_duplicate_and_header(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            (p/"manifest.json").write_text('{"schema_version":1,"subject":"history","language":"ru","change_reason":"test"}',encoding="utf-8")
            (p/"events.csv").write_text("external_id,title,year,description,difficulty,status\na,A,-44,B,1,draft\n",encoding="utf-8")
            manifest,data=load_bundle(p)
            self.assertEqual(integer(data["events.csv"][0],"year",-9999,9999),-44)
            with (p/"events.csv").open("a",encoding="utf-8") as h:
                h.write("a,C,1517,D,2,draft\n")
            with self.assertRaisesRegex(ImportFailure,"duplicate"):
                load_bundle(p)
    def test_manifest_version(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            (p/"manifest.json").write_text('{"schema_version":true,"subject":"history","language":"ru","change_reason":"x"}')
            with self.assertRaises(ImportFailure):
                load_bundle(p)

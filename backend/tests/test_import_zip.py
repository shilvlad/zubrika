import io,unittest,zipfile
from app.modules.management.import_web import read_zip
from app.modules.content.import_csv import ImportFailure
class ZipTests(unittest.TestCase):
    def archive(self,name,data):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr(name,data)
        return b.getvalue()
    def test_traversal(self):
        with self.assertRaises(ImportFailure):
            read_zip(self.archive("../manifest.json","x"))
    def test_expansion(self):
        with self.assertRaises(ImportFailure):
            read_zip(self.archive("events.csv","x"*(8*1024*1024+1)))
    def test_valid(self):
        m,_=read_zip(self.archive("manifest.json",'{"schema_version":1,"subject":"history","language":"ru","change_reason":"test"}'))
        self.assertEqual(m["subject"],"history")

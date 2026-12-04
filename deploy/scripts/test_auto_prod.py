import unittest
from check_auto_prod import dev_ok, security_status

class AutoProdTests(unittest.TestCase):
    def test_dev(self):
        job = {"name":"deploy","conclusion":"success","steps":[{"name":"Deploy DEV","conclusion":"success"},{"name":"Verify public health endpoint","conclusion":"success"}]}
        self.assertTrue(dev_ok([job]))
        self.assertFalse(dev_ok([]))
        self.assertFalse(dev_ok([dict(job,conclusion="skipped")]))
        self.assertFalse(dev_ok([dict(job,steps=[])]))
    def test_security(self):
        r={"id":1,"head_sha":"abc","head_branch":"main","event":"push","path":".github/workflows/security-check.yml","conclusion":"success"}
        self.assertEqual(security_status([r],"abc"),"success")
        self.assertEqual(security_status([r],"different"),"pending")
        self.assertEqual(security_status([dict(r,event="pull_request")],"abc"),"pending")
        self.assertEqual(security_status([r,dict(r,id=2,conclusion="failure")],"abc"),"failure")
        self.assertEqual(security_status([dict(r,conclusion=None)],"abc"),"pending")

if __name__ == "__main__":
    unittest.main()

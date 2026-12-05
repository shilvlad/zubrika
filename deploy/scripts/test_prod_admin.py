import unittest
import shlex
from prod_admin import validate,remote_command

class ProdAdminTests(unittest.TestCase):
    def setUp(self):
        self.env={"ROLE_CONFIRMATION":"UPDATE-PROD-ADMIN","ROLE_ACTION":"grant","ROLE_EMAIL":"a@example.net","DEV_HOST":"192.0.2.1","ACTUAL_DEV_HOST":"192.0.2.2","PROD_DOMAIN":"example.net"}
    def test_valid(self):
        self.assertEqual(validate(self.env)[:2],("grant","a@example.net"))
    def test_invalid(self):
        for key,value in (("ROLE_CONFIRMATION",""),("ROLE_ACTION","delete"),("ROLE_EMAIL","a@example.net; whoami"),("DEV_HOST","192.0.2.2"),("PROD_DOMAIN","example.net/")):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    validate(dict(self.env,**{key:value}))
    def test_quoted(self):
        args=shlex.split(remote_command("grant","o'neil@example.net"))
        self.assertEqual(args[-2:],["grant","o'neil@example.net"])
        self.assertIn("APP_ENV=prod",args[2])
        self.assertIn("flock",args[2])
        self.assertIn("Administrator role verified",args[2])
if __name__=="__main__":
    unittest.main()

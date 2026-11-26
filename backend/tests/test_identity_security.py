import unittest
from app.modules.identity.security import hash_password, verify_password, new_token, token_hash
from app.modules.identity.api import Registration
from pydantic import ValidationError


class IdentityTests(unittest.TestCase):
    def test_password(self):
        password = "test-password-123"
        encoded = hash_password(password)
        self.assertTrue(encoded.startswith("$argon2id$"))
        self.assertTrue(verify_password(encoded, password))
        self.assertFalse(verify_password(encoded, "wrong-password"))
        self.assertNotEqual(encoded, hash_password(password))

    def test_token(self):
        token = new_token()
        self.assertEqual(len(token), 43)
        self.assertEqual(len(token_hash(token)), 64)
        self.assertNotEqual(token, token_hash(token))

    def test_grade_bounds(self):
        for grade in (4, 12, "7"):
            with self.assertRaises(ValidationError):
                Registration(email="student@example.com", password="test-password-123", display_name="Ученик", current_grade=grade)

    def test_password_minimum(self):
        from app.modules.identity.api import Login, ResetPassword
        for model, extra in ((Registration, {"email":"student@example.com","display_name":"Student","current_grade":7}), (Login, {"email":"student@example.com"}), (ResetPassword, {"token":"a"*43})):
            model(password="12345678", **extra)
            with self.assertRaises(ValidationError):
                model(password="1234567", **extra)

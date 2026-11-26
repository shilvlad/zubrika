import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from starlette.requests import Request
from app.modules.identity.api import local_enabled
from app.modules.identity.mail import send_token, MailUnavailable

def req(headers, method="POST"):
    return Request({"type":"http","method":method,"headers":[(k.encode(),v.encode()) for k,v in headers.items()]})

@patch.dict(os.environ, {"APP_ENV":"prod","AUTH_DEV_TEST":"false","AUTH_PROD_ORIGIN":"https://prod.example.com"})
class ProdGateTests(unittest.TestCase):
    def test_gate(self):
        headers={"host":"prod.example.com","origin":"https://prod.example.com","x-forwarded-proto":"https","x-zubrika-prod-gate":"verified"}
        local_enabled(req(headers))
        for key in headers:
            with self.assertRaises(HTTPException):
                local_enabled(req({k:v for k,v in headers.items() if k!=key}))
    @patch.dict(os.environ, {"SMTP_HOST":"smtp.example.com","SMTP_PORT":"587","SMTP_MODE":"starttls","SMTP_USER":"user","SMTP_PASSWORD":"secret","SMTP_FROM":"noreply@example.com"})
    @patch("app.modules.identity.mail.smtplib.SMTP")
    def test_mail_tls(self, smtp):
        send_token("student@example.com","test-token","reset_password")
        client=smtp.return_value
        client.starttls.assert_called_once()
        client.login.assert_called_once_with("user","secret")
        self.assertIn("https://prod.example.com/#reset=test-token",client.send_message.call_args.args[0].get_content())
    @patch.dict(os.environ, {"SMTP_MODE":"plain"})
    def test_plain_rejected(self):
        with self.assertRaises(MailUnavailable):
            send_token("student@example.com","token","verify_email")

    @patch.dict(os.environ, {"SMTP_HOST":"172.30.251.1","SMTP_PORT":"2525","SMTP_MODE":"local","SMTP_USER":"","SMTP_PASSWORD":"","SMTP_FROM":"noreply@example.com"})
    @patch("app.modules.identity.mail.smtplib.SMTP")
    def test_local_postfix(self, smtp):
        send_token("student@example.com","test-token","verify_email")
        smtp.assert_called_once_with("172.30.251.1",2525,timeout=10)
        smtp.return_value.login.assert_not_called()
        smtp.return_value.starttls.assert_not_called()
        smtp.return_value.send_message.assert_called_once()
        for invalid in ({"SMTP_HOST":"smtp.example.com"},{"SMTP_PORT":"25"},{"SMTP_USER":"unexpected"},{"APP_ENV":"local"}):
            with patch.dict(os.environ,invalid), self.assertRaises(MailUnavailable):
                send_token("student@example.com","token","verify_email")

    def test_password_concurrency_limit(self):
        from app.modules.identity.security import password_slot, PasswordBusy
        from contextlib import ExitStack
        with ExitStack() as stack:
            for _ in range(4):
                stack.enter_context(password_slot())
            with self.assertRaises(PasswordBusy):
                with password_slot():
                    pass
        with password_slot():
            pass

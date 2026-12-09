from email.utils import parsedate_to_datetime
from unittest.mock import patch, MagicMock

from app.modules.identity.mail import send_token


def test_transactional_headers():
    smtp = MagicMock()
    with patch("app.modules.identity.mail.settings", return_value=(
        "172.30.251.1", 2525, "local", "", "",
        "noreply@zubrika.online", "https://zubrika.online"
    )), patch("app.modules.identity.mail.smtplib.SMTP", return_value=smtp):
        client = smtp.__enter__.return_value
        for purpose in ("verify_email", "reset_password", "delete_account"):
            send_token("student@example.org", "synthetic-token", purpose)
        messages = [call.args[0] for call in client.send_message.call_args_list]
    assert len(messages) == 3
    assert len({str(m["Message-ID"]) for m in messages}) == 3
    for message in messages:
        assert str(message["Message-ID"]).endswith("@zubrika.online>")
        assert parsedate_to_datetime(str(message["Date"])).utcoffset() is not None
        assert str(message["From"]) == "noreply@zubrika.online"
        assert str(message["To"]) == "student@example.org"

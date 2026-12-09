"""Transactional mail via authenticated TLS or isolated local Postfix. Never log tokens or credentials."""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

class MailUnavailable(RuntimeError):
    pass

def settings():
    host = os.getenv("SMTP_HOST", "")
    user = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM", "")
    mode = os.getenv("SMTP_MODE", "starttls")
    origin = os.getenv("AUTH_PROD_ORIGIN", "")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        parsed = urlsplit(origin)
        transport_ok = (mode in {"starttls", "ssl"} and host and user and password and 1 <= port <= 65535) or (mode == "local" and host == "172.30.251.1" and port == 2525 and not user and not password and os.getenv("APP_ENV") in {"dev", "prod"})
        if not (transport_ok and sender
                and parsed.scheme == "https" and parsed.hostname and not any((parsed.path, parsed.query, parsed.fragment, parsed.username, parsed.password))):
            raise ValueError("invalid settings")
    except ValueError:
        raise MailUnavailable("Mail configuration unavailable") from None
    return host, port, mode, user, password, sender, origin

def send_token(recipient, token, purpose):
    host, port, mode, user, password, sender, origin = settings()
    action = {"verify_email":"verify","reset_password":"reset","delete_account":"delete"}[purpose]
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Date"] = formatdate(usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
    message["Subject"] = {"verify":"Zubrika: подтверждение email","reset":"Zubrika: восстановление пароля","delete":"Zubrika: подтверждение удаления аккаунта"}[action]
    message.set_content(("Удаление необратимо. Войдите в свой аккаунт и подтвердите удаление. Ссылка действует 15 минут.\n\n" if action == "delete" else "") + f"Для продолжения откройте ссылку:\n{origin}/#{action}={token}\n\nЕсли вы не запрашивали это письмо, проигнорируйте его.")
    context = ssl.create_default_context()
    try:
        if mode == "ssl":
            client = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
        else:
            client = smtplib.SMTP(host, port, timeout=10)
        with client:
            if mode == "starttls":
                client.ehlo()
                client.starttls(context=context)
                client.ehlo()
            if mode != "local":
                client.login(user, password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException):
        logger.warning("SMTP delivery failed")
        raise MailUnavailable("Mail temporarily unavailable") from None

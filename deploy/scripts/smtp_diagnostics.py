"""Read-only DEV SMTP diagnostics; optionally submit one explicitly addressed test message."""
import argparse, json, os, re, smtplib, socket, subprocess, time
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
from urllib.parse import urlsplit

p=argparse.ArgumentParser()
p.add_argument("--recipient",default="")
a=p.parse_args()
if os.environ.get("APP_ENV")!="dev" or os.environ.get("SMTP_MODE")!="local":
    raise SystemExit("Dedicated DEV local SMTP only")
origin=urlsplit(os.environ["AUTH_DEV_ORIGIN"])
domain=origin.hostname
sender=os.environ["SMTP_FROM"]
if not domain or sender!="noreply@"+domain or os.environ.get("SMTP_HOST")!="172.30.251.1":
    raise SystemExit("Unexpected DEV SMTP settings")
report={"domain":domain,"sender":sender}
with smtplib.SMTP("172.30.251.1",2525,timeout=5) as c:
    report["private_ehlo"]=c.ehlo()[0]==250
    if a.recipient:
        if not re.fullmatch(r"[A-Za-z0-9_.+%-]{1,64}@[A-Za-z0-9.-]{3,190}",a.recipient) or a.recipient.endswith(".invalid"):
            raise SystemExit("Explicit valid test recipient required")
        m=EmailMessage()
        m["From"]=sender
        m["To"]=a.recipient
        m["Subject"]="Zubrika DEV SMTP smoke"
        m["Message-ID"]=make_msgid(domain=domain)
        m.set_content("Zubrika DEV SMTP delivery test. No user account or token is involved.")
        if c.send_message(m):
            raise SystemExit("SMTP recipient refused")
        report["queued"]=True
        report["message_id"]=m["Message-ID"]
for host in ["gmail-smtp-in.l.google.com","mx.yandex.ru","mxs.mail.ru"]:
    try:
        with socket.create_connection((host,25),timeout=5) as s:
            report[host]={"tcp25":True}
    except OSError:
        report[host]={"tcp25":False}
print(json.dumps(report,ensure_ascii=False))

"""Explicit, audited administrator management on existing PROD; never bootstrap a host."""
import argparse
import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
from pathlib import Path


def validate(env):
    if env.get("ROLE_CONFIRMATION") != "UPDATE-PROD-ADMIN":
        raise ValueError("Invalid confirmation")
    action = env.get("ROLE_ACTION", "")
    email = env.get("ROLE_EMAIL", "").strip().lower()
    if action not in {"grant", "revoke"}:
        raise ValueError("Invalid role operation")
    if len(email)>254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z0-9]{2,63}", email) or ".." in email:
        raise ValueError("Invalid account email")
    prod = str(ipaddress.IPv4Address(env["DEV_HOST"]))
    dev = str(ipaddress.IPv4Address(env["ACTUAL_DEV_HOST"]))
    if prod == dev:
        raise ValueError("PROD must differ from DEV")
    domain = env["PROD_DOMAIN"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]+[a-z0-9]", domain) or ".." in domain:
        raise ValueError("Invalid production domain")
    return action,email,prod,domain


def remote_command(action,email):
    # All user input is passed as quoted positional arguments to the remote script.
    script = """set -euo pipefail
cd /opt/zubrika
exec 9>releases/deploy.lock
flock -w 120 9
test -f releases/current.env
grep -qx APP_ENV=prod config/.env
compose=(docker compose --env-file config/.env --env-file releases/current.env)
"${compose[@]}" exec -T backend python -c 'import os; assert os.environ["APP_ENV"]=="prod"'
"${compose[@]}" exec -T backend python -m app.modules.identity.roles "$1" "$2"
"${compose[@]}" exec -T backend python -c 'import sys; from sqlalchemy import select; from sqlalchemy.orm import Session; from app.db import make_engine; from app.modules.identity.models import Account; from app.modules.identity.roles import is_admin
with Session(make_engine()) as db:
    account=db.scalar(select(Account).where(Account.email==sys.argv[2]))
    if not account or is_admin(db,account.id)!=(sys.argv[1]=="grant"):
        raise SystemExit("Role verification failed")
print("Administrator role verified")' "$1" "$2"
"""
    return shlex.join(["bash","-c",script,"prod-admin",action,email])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate",action="store_true")
    args=parser.parse_args()
    action,email,prod,domain=validate(os.environ)
    if {r[4][0] for r in socket.getaddrinfo(domain,None)} != {prod}:
        raise SystemExit("PROD DNS mismatch")
    if args.validate:
        print("Operation and PROD target validated")
        return
    host=json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
    if host["ansible_host"]!=prod or host["ansible_user"]!="zubrika-deploy":
        raise SystemExit("Unexpected SSH inventory")
    subprocess.run(["ssh",*shlex.split(host["ansible_ssh_common_args"]),"-i",host["ansible_ssh_private_key_file"],"-p",str(host["ansible_port"]),host["ansible_user"]+"@"+prod,remote_command(action,email)],check=True,timeout=240)


if __name__=="__main__":
    main()

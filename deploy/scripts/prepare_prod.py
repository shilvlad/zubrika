"""Validate release provenance and PROD parameters before SSH access."""
import ipaddress, json, os, re, socket
from pathlib import Path
from urllib.parse import urlsplit

def need(value, message):
    if not value:
        raise SystemExit(message)

env = os.environ
prod = str(ipaddress.IPv4Address(env["PROD_HOST"]))
dev = str(ipaddress.IPv4Address(env["DEV_HOST"]))
need(prod != dev, "PROD must not be the DEV host")
domain = env["PROD_DOMAIN"]
need(re.fullmatch(r"[a-z0-9][a-z0-9.-]+[a-z0-9]",domain) and ".." not in domain and domain != env.get("DEV_DOMAIN"), "Separate valid PROD domain required")
need({x[4][0] for x in socket.getaddrinfo(domain,None)} == {prod}, "PROD DNS must resolve to PROD IPv4 only")
m = json.loads(Path(env["RUNNER_TEMP"],"release-manifest","release-manifest.json").read_text())
need(m["sha"] == env["RELEASE_SHA"] and re.fullmatch(r"[a-f0-9]{40}",m["sha"]), "Release SHA mismatch")
for part in ("backend","frontend"):
    need(re.fullmatch(r"ghcr\.io/shilvlad/zubrika-"+part+r"@sha256:[a-f0-9]{64}",m[part]),"Invalid image digest")
need(re.fullmatch(r"[A-Za-z0-9_]+",m["schema"]), "Invalid schema revision")
smtp = {}
for key in ("HOST","PORT","MODE","USER","PASSWORD","FROM"):
    val = env.get("SMTP_"+key,"")
    need(val and all(32 <= ord(x) < 127 for x in val) and not any(x in val for x in ("'", "\\")), "Invalid SMTP_"+key)
    smtp["SMTP_"+key] = val
need(smtp["SMTP_MODE"] in {"ssl","starttls"} and smtp["SMTP_PORT"].isdigit() and 1 <= int(smtp["SMTP_PORT"]) <= 65535,"SMTP TLS configuration required")
with open(env["GITHUB_ENV"],"a") as out:
    out.write("BACKEND_IMAGE="+m["backend"]+"\nFRONTEND_IMAGE="+m["frontend"]+"\nSCHEMA_REVISION="+m["schema"]+"\n")
    out.write("PROD_SMTP_CONFIG<<ZUBRIKA_SMTP_END\n")
    for k,v in smtp.items():
        out.write(k+"='"+v+"'\n")
    out.write("ZUBRIKA_SMTP_END\n")

"""Manage only the configured DEV VPS through REG Cloud API v1."""
import argparse
import ipaddress
import json
import os
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = "https://api.cloudvps.reg.ru/v1/reglets"


def request(path, payload=None):
    token = os.environ["REGCLOUD_API_TOKEN"]
    if not token:
        raise RuntimeError("REGCLOUD_API_TOKEN is empty")
    req = Request(BASE + path, data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"REG Cloud HTTP {exc.code}") from None
    except URLError:
        raise RuntimeError("REG Cloud connection failed") from None


def target():
    server_id = os.environ.get("REGCLOUD_DEV_SERVER_ID", "")
    if not re.fullmatch(r"[1-9][0-9]*", server_id):
        raise RuntimeError("Set numeric REGCLOUD_DEV_SERVER_ID")
    ip = str(ipaddress.IPv4Address(os.environ["DEV_HOST"]))
    return server_id, ip


def server():
    server_id, ip = target()
    result = request("/" + server_id)["reglet"]
    if str(result["id"]) != server_id or result["ip"] != ip:
        raise RuntimeError("DEV server ID/IP mismatch; refusing operation")
    return result


def status():
    result = server()
    state = result["status"]
    if state not in {"active", "off"} or result.get("locked"):
        raise RuntimeError("DEV server is not in an operable state")
    print(f"DEV server {result['id']}: {state}")
    return state


def power(operation):
    desired = {"start": "active", "stop": "off"}[operation]
    if status() == desired:
        return
    server_id, _ = target()
    request("/" + server_id + "/actions", {"type": operation})
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        result = server()
        if result["status"] == desired and not result.get("locked"):
            print(f"DEV server {server_id}: {desired}")
            return
        if result["status"] in {"archive", "suspended"}:
            raise RuntimeError("Unexpected server state")
        time.sleep(5)
    raise RuntimeError("Power operation not confirmed within 180 seconds")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["status", "start", "stop", "gate"])
    args = parser.parse_args()
    if args.operation in {"start", "stop"}:
        power(args.operation)
    else:
        state = status()
        if args.operation == "gate":
            with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                out.write(f"active={'true' if state == 'active' else 'false'}\n")


if __name__ == "__main__":
    main()

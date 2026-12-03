"""Prepare strict SSH settings and Ansible inventories on the CI runner."""
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess


def main() -> None:
    ip = str(ipaddress.IPv4Address(os.environ["DEV_HOST"]))
    port = int(os.environ.get("DEV_PORT") or "22")
    if not 1 <= port <= 65535:
        raise ValueError("Invalid SSH port")
    root = Path(os.environ["RUNNER_TEMP"]) / "zubrika-ssh"
    root.mkdir(mode=0o700, exist_ok=True)
    key = root / "deploy_key"
    key.write_text(os.environ["DEV_PRIVATE_KEY"].strip() + "\n")
    key.chmod(0o600)
    public = subprocess.check_output(["ssh-keygen", "-y", "-P", "", "-f", str(key)], text=True).strip()
    host_key = os.environ["DEV_HOST_KEY"].strip().split()
    if len(host_key) < 2 or not re.fullmatch(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256|ecdsa-sha2-nistp384|ecdsa-sha2-nistp521)", host_key[0]):
        raise ValueError("DEV_SERVER_SSH_HOST_KEY must be the public host key: type base64")
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", host_key[1]):
        raise ValueError("Invalid host key")
    host = ip if port == 22 else f"[{ip}]:{port}"
    known_hosts = root / "known_hosts"
    known_hosts.write_text(f"{host} {host_key[0]} {host_key[1]}\n")
    known_hosts.chmod(0o600)
    common = f"-o StrictHostKeyChecking=yes -o UserKnownHostsFile={known_hosts} -o ConnectTimeout=10"
    base = {"ansible_host": ip, "ansible_port": port, "ansible_python_interpreter": "/usr/bin/python3"}
    deploy = {**base, "ansible_user": "zubrika-deploy", "ansible_ssh_private_key_file": str(key),
              "ansible_ssh_common_args": common + " -o IdentitiesOnly=yes -o BatchMode=yes"}
    initial = {**base, "ansible_user": "root", "ansible_password": "{{ lookup('ansible.builtin.env', 'DEV_ROOT_PASSWORD') }}",
               "ansible_ssh_common_args": common + " -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no"}
    root_key = {**deploy, "ansible_user": "root"}
    for name, data in (("deploy", deploy), ("root", initial), ("root_key", root_key)):
        path = root / f"{name}.json"
        path.write_text(json.dumps({"all": {"children": {"dev": {"hosts": {"vps": data}}}}}))
        path.chmod(0o600)
    with open(os.environ["GITHUB_ENV"], "a") as env:
        env.write(f"DEPLOY_PUBLIC_KEY={public}\nSSH_WORKDIR={root}\n")


if __name__ == "__main__":
    main()

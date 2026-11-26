"""Upload generated acceptance bundle via verified DEV SSH."""
import json, os, shlex, subprocess, tarfile, tempfile
from pathlib import Path
host = json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
ssh = ["ssh", *shlex.split(host["ansible_ssh_common_args"]), "-i", host["ansible_ssh_private_key_file"], "-p", str(host["ansible_port"]), host["ansible_user"]+"@"+host["ansible_host"]]
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    bundle = temp/"bundle"
    subprocess.run(["python3","deploy/scripts/assemble_grade7.py","--acceptance","--output",str(bundle)],check=True)
    archive = temp/"package.tar"
    with tarfile.open(archive,"w") as tar:
        tar.add(bundle,arcname="bundle")
        tar.add("deploy/scripts/publish_grade7_dev.py",arcname="publish.py")
    remote = r'''set -euo pipefail
umask 077
cd /opt/zubrika
tmp=$(mktemp -d /tmp/zubrika-grade7.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
tar -xf - -C "$tmp"
chmod 0755 "$tmp/bundle"
find "$tmp/bundle" -type f -exec chmod 0644 {} +
exec 9>releases/deploy.lock
flock -w 300 9
test -f releases/current.env
compose=(docker compose --env-file config/.env --env-file releases/current.env)
"${compose[@]}" exec -T backend python -c 'import os; assert os.environ.get("APP_ENV") == "dev"'
./scripts/backup.sh --locked
"${compose[@]}" run --rm --no-deps -T -v "$tmp/bundle:/grade7:ro" backend python - /grade7 < "$tmp/publish.py"
'''
    with archive.open("rb") as stream:
        subprocess.run([*ssh,"bash -c "+shlex.quote(remote)],stdin=stream,check=True)

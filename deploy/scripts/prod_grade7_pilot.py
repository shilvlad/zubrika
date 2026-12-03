"""Transfer trusted repository content to PROD; backup and use the existing backend container."""
import json, os, shlex, subprocess, tarfile, tempfile
from pathlib import Path
host=json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
ssh=["ssh",*shlex.split(host["ansible_ssh_common_args"]),"-i",host["ansible_ssh_private_key_file"],"-p",str(host["ansible_port"]),host["ansible_user"]+"@"+host["ansible_host"]]
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    history=tmp/"history"
    subprocess.run(["python3","deploy/scripts/assemble_grade7.py","--output",str(history)],check=True)
    archive=tmp/"bundle.tar"
    with tarfile.open(archive,"w") as tar:
        tar.add(history,arcname="bundle/history")
        for subject in ("russian","mathematics","physics","geography"):
            tar.add(Path("data")/subject/"grade7",arcname="bundle/"+subject)
        tar.add("deploy/scripts/publish_grade7_pilot.py",arcname="publish.py")
    remote=r'''set -euo pipefail
umask 077
cd /opt/zubrika
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar -xf - -C "$tmp"
exec 9>releases/deploy.lock
flock -w 300 9
test -f releases/current.env
compose=(docker compose --env-file config/.env --env-file releases/current.env)
"${compose[@]}" exec -T backend python -c 'import os; assert os.environ["APP_ENV"]=="prod"'
sudo -n test -s /etc/nginx/zubrika-prod.htpasswd
sudo -n grep -F 'auth_basic "Zubrika private pilot";' /etc/nginx/conf.d/zubrika.conf >/dev/null
./scripts/backup.sh --locked
# Override Compose overlay for one-off DB-only importer to avoid static mail IP collision.
chmod -R a+rX "$tmp/bundle"
docker compose -f compose.yaml --env-file config/.env --env-file releases/current.env run --rm --no-deps -T -v "$tmp/bundle:/grade7:ro" backend python - /grade7 < "$tmp/publish.py"
'''
    with archive.open("rb") as stream:
        subprocess.run([*ssh,"bash -c "+shlex.quote(remote)],stdin=stream,check=True)

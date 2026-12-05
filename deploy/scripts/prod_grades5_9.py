"""Transfer trusted repository content to PROD; backup and use the existing backend container."""
import json, os, shlex, subprocess, tarfile, tempfile
from pathlib import Path
host=json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
ssh=["ssh",*shlex.split(host["ansible_ssh_common_args"]),"-i",host["ansible_ssh_private_key_file"],"-p",str(host["ansible_port"]),host["ansible_user"]+"@"+host["ansible_host"]]
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    archive=tmp/"bundle.tar"
    with tarfile.open(archive,"w") as tar:
        for grade in (5,6,8,9):
            for subject in ("history","russian","mathematics","geography","physics"):
                if grade<7 and subject=="physics":
                    continue
                path=Path("data")/subject/("grade"+str(grade))
                tar.add(path,arcname=str(Path("bundle")/subject/path.name))
        tar.add("deploy/scripts/publish_grades5_9.py",arcname="publish.py")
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
sudo -n grep -F 'auth_basic off;' /etc/nginx/conf.d/zubrika.conf >/dev/null
./scripts/backup.sh --locked
# Override Compose overlay for one-off DB-only importer to avoid static mail IP collision.
chmod -R a+rX "$tmp/bundle"
docker compose -f compose.yaml --env-file config/.env --env-file releases/current.env run --rm --no-deps -T -v "$tmp/bundle:/starter:ro" backend python - /starter < "$tmp/publish.py"
'''
    with archive.open("rb") as stream:
        subprocess.run([*ssh,"bash -c "+shlex.quote(remote)],stdin=stream,check=True)

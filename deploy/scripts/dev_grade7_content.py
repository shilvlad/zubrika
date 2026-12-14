"""Upload the grade 7 acceptance bundle to the current DEV release via verified SSH."""
import json
import os
import shlex
import subprocess
import tarfile
import tempfile
from pathlib import Path

host = json.loads((Path(os.environ["SSH_WORKDIR"]) / "deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
ssh = ["ssh", *shlex.split(host["ansible_ssh_common_args"]), "-i", host["ansible_ssh_private_key_file"], "-p", str(host["ansible_port"]), host["ansible_user"] + "@" + host["ansible_host"]]
# The existing shared importer checks the exact deployed release and APP_ENV,
# holds the deploy lock, backs up the DB and stages the package inside the
# running backend. It never creates a container or claims another static IP.
release = os.environ["GITHUB_SHA"]
remote = "bash -c " + shlex.quote(Path("deploy/scripts/import-prod-content.sh").read_text()) + " -- " + shlex.quote(release) + " dev"

with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    history = temp / "history"
    subprocess.run(["python3", "deploy/scripts/assemble_grade7.py", "--acceptance", "--output", str(history)], check=True)
    archive = temp / "package.tar"
    with tarfile.open(archive, "w") as tar:
        tar.add(history, arcname="history")
        tar.add("deploy/scripts/publish_grade7_dev.py", arcname="publish.py")
    with archive.open("rb") as stream:
        subprocess.run([*ssh, remote], stdin=stream, check=True)

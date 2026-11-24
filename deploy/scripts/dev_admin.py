import json,os,shlex,subprocess
from pathlib import Path
host=json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
command="cd /opt/zubrika && flock -w 120 releases/deploy.lock docker compose --env-file config/.env --env-file releases/current.env exec -T backend python -m app.modules.identity.roles "
command+=shlex.join([os.environ["ROLE_ACTION"],os.environ["ROLE_EMAIL"]])
subprocess.run(["ssh",*shlex.split(host["ansible_ssh_common_args"]),"-i",host["ansible_ssh_private_key_file"],"-p",str(host["ansible_port"]),host["ansible_user"]+"@"+host["ansible_host"],command],check=True)

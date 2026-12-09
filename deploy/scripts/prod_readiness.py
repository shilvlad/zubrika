"""Read-only PROD checks and explicitly authorized isolated restore on the same host."""
import argparse
import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
from pathlib import Path

CHECK = r'''set -euo pipefail
cd /opt/zubrika
grep -qx APP_ENV=prod config/.env
test -f releases/current.env
python3 - <<'PY'
import json, stat, time, shutil
from pathlib import Path
root=Path('/opt/zubrika')
assert stat.S_IMODE((root/'config/.env').stat().st_mode)==0o600, 'Config permissions'
files=[p for p in (root/'backups/postgresql').glob('zubrika-*.dump') if p.is_file() and p.stat().st_size>0]
assert files, 'No backup'
age=time.time()-max(p.stat().st_mtime for p in files)
disk=shutil.disk_usage(root)
snapshot=json.loads(Path('/var/lib/zubrika-monitoring/host.json').read_text())
print(json.dumps(dict(backup_age_hours=round(age/3600,2),disk_used_percent=round(100*disk.used/disk.total,1),memory_used_percent=round(100*(1-snapshot['memory_available']/snapshot['memory_total']),1),snapshot_age_seconds=round(time.time()-snapshot['sampled_at'],1))))
assert 0<=age<=24*3600+1800, 'Backup stale'
assert disk.used/disk.total<.8, 'Disk usage high'
assert -5<=time.time()-snapshot['sampled_at']<=90, 'Metrics stale'
PY
'''
AUDIT = r'''sudo -n ufw status
sudo -n sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication) '
sudo -n ss -lnt
docker compose --env-file config/.env --env-file releases/current.env ps
'''
RESTORE = r'''exec 9>releases/deploy.lock
flock -w 120 9
dump=$(find backups/postgresql -maxdepth 1 -type f -name 'zubrika-*.dump' -size +0c -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-)
test -n "$dump"
test "$(stat -c %s "$dump")" -lt 536870912
test "$(df -Pk /var/lib/docker | awk 'NR==2 {print $4}')" -ge 5242880
test "$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)" -ge 786432
name="zubrika-restore-check-$(date +%s)-$$"
compose=(docker compose --env-file config/.env --env-file releases/current.env)
dbid=$("${compose[@]}" ps -q db)
image=$(docker inspect --format '{{.Image}}' "$dbid")
start=$(date +%s)
trap 'docker rm -fv "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" --network none --memory 512m --cpus .75 --pids-limit 128 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=zubrika -e POSTGRES_DB=zubrika "$image" >/dev/null
for i in $(seq 1 60); do
  if docker exec "$name" pg_isready -U zubrika -d zubrika >/dev/null 2>&1; then break; fi
  sleep 2
done
# No dump, private rows or SQL error details are sent to CI.
docker exec -i "$name" pg_restore -U zubrika -d zubrika --exit-on-error < "$dump" >/dev/null 2>&1 || { echo "Isolated restore failed"; exit 1; }
docker exec "$name" psql -X -U zubrika -d zubrika -At -v ON_ERROR_STOP=1 -c "SELECT version_num FROM alembic_version; SELECT count(*) FROM content.knowledge_items WHERE status='published'; SELECT count(*) FROM information_schema.tables WHERE table_schema IN ('identity','users','content','learning','assessment');"
echo "Isolated restore completed in $(($(date +%s)-start)) seconds"
'''

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["check","audit","restore"],required=True)
    args=parser.parse_args()
    prod=str(ipaddress.IPv4Address(os.environ["DEV_HOST"]))
    dev=str(ipaddress.IPv4Address(os.environ["ACTUAL_DEV_HOST"]))
    domain=os.environ["PROD_DOMAIN"]
    if prod==dev or not re.fullmatch(r"[a-z0-9][a-z0-9.-]+[a-z0-9]",domain) or {r[4][0] for r in socket.getaddrinfo(domain,None)}!={prod}:
        raise SystemExit("Unexpected PROD target")
    host=json.loads((Path(os.environ["SSH_WORKDIR"])/"deploy.json").read_text())["all"]["children"]["dev"]["hosts"]["vps"]
    if host["ansible_host"]!=prod or host["ansible_user"]!="zubrika-deploy":
        raise SystemExit("Unexpected SSH inventory")
    if args.mode=="restore" and os.environ.get("RESTORE_CONFIRMATION")!="VERIFY-PROD-RESTORE":
        raise SystemExit("Explicit restore confirmation required")
    script=CHECK+({"check":"","audit":AUDIT,"restore":RESTORE}[args.mode])
    subprocess.run(["ssh",*shlex.split(host["ansible_ssh_common_args"]),"-i",host["ansible_ssh_private_key_file"],"-p",str(host["ansible_port"]),"zubrika-deploy@"+prod,shlex.join(["bash","-c",script])],check=True,timeout=900)

if __name__=="__main__":
    main()

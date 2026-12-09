#!/usr/bin/env python3
"""Local PROD alerts with sustained failure, reminders and recovery."""
import argparse
import email.message
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

STATE = Path("/var/lib/zubrika-alerts/state.json")
METRICS = Path("/var/lib/zubrika-monitoring/host.json")
BACKUPS = Path("/opt/zubrika/backups/postgresql")
REMINDER = 86400
DELAYS = {"cpu":600,"memory":300,"disk":60,"swap":300,"metrics":120,"backup":60,"health":180}

def notify(subject, detail):
    msg = email.message.EmailMessage()
    msg["From"] = os.environ["ALERT_FROM"]
    msg["To"] = os.environ["ALERT_EMAIL"]
    msg["Subject"] = "Zubrika PROD: " + subject
    msg.set_content(detail)
    subprocess.run(["/usr/sbin/sendmail", "-t", "-oi", "-f", os.environ["ALERT_FROM"]],
                   input=msg.as_bytes(), check=True, timeout=30)

def checks(now):
    results = {}
    try:
        d = json.loads(METRICS.read_text())
        age = now - float(d["sampled_at"])
        if not 0 <= age <= 90:
            raise ValueError("stale snapshot")
        for key, total, free, threshold in [
            ("memory","memory_total","memory_available",85),
            ("disk","disk_total","disk_available",80),
            ("swap","swap_total","swap_free",80)]:
            t, a = float(d[total]), float(d[free])
            if not math.isfinite(t) or not math.isfinite(a) or not 0 <= a <= t or (t == 0 and key != "swap"):
                raise ValueError("invalid " + key)
            pct = 100*(1-a/t) if t else 0
            results[key] = (pct >= threshold, f"{pct:.1f}% used")
        if d["cpu_percent"] is not None:
            cpu = float(d["cpu_percent"])
            if not 0 <= cpu <= 100:
                raise ValueError("invalid CPU")
            results["cpu"] = (cpu >= 90, f"{cpu:.1f}% busy")
        results["metrics"] = (False, "fresh")
    except (OSError, ValueError, TypeError, KeyError):
        results = {"metrics": (True, "missing, stale or invalid metrics")}
    try:
        age = now - max(p.stat().st_mtime for p in BACKUPS.glob("zubrika-*.dump") if p.is_file() and p.stat().st_size > 0)
        results["backup"] = (not 0 <= age <= 26*3600, f"latest backup age {age/3600:.1f}h")
    except (OSError, ValueError):
        results["backup"] = (True, "no readable nonempty backup")
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(os.environ["HEALTH_URL"], timeout=8) as response:
            d = json.loads(response.read(65536))
        ok = isinstance(d, dict) and d.get("status") == "ok" and d.get("database") == "ok"
        results["health"] = (not ok, "application/database health")
    except (OSError, ValueError, TypeError):
        results["health"] = (True, "HTTPS health check failed")
    return results

def transition(state, results, now, send):
    for key, (bad, detail) in results.items():
        old = state.get(key)
        if bad:
            entry = state.setdefault(key, {"since":now})
            if now-entry["since"] >= DELAYS[key] and ("sent" not in entry or now-entry["sent"] >= REMINDER):
                send("ALERT " + key, detail)
                entry["sent"] = now
        elif old:
            if "sent" in old:
                send("RECOVERY " + key, detail)
            del state[key]
    return state

def save(state):
    with tempfile.NamedTemporaryFile(mode="w", dir=STATE.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(state, out)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, STATE)
        finally:
            tmp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if args.test:
        notify("TEST", "Local monitoring mail delivery test.")
        return
    try:
        state = json.loads(STATE.read_text())
    except FileNotFoundError:
        state = {}
    # Reject incompatible legacy state rather than silently dropping alerts.
    if not isinstance(state, dict) or any(not isinstance(v, dict) or "since" not in v for v in state.values()):
        raise ValueError("Incompatible alert state; review before migration")
    now = time.time()
    for key, value in checks(now).items():
        transition(state, {key:value}, now, notify)
        save(state)
        print(key, "FAIL" if value[0] else "OK", value[1])

if __name__ == "__main__":
    main()

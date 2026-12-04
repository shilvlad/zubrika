"""Fail closed unless the exact main push passed DEV and repository security."""
import json
import os
import subprocess
import time

def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True, timeout=30))

def require(condition, message):
    if not condition:
        raise SystemExit(message)

def dev_ok(jobs):
    matches = [j for j in jobs if j.get("name") == "deploy"]
    return len(matches) == 1 and matches[0].get("conclusion") == "success" and all(
        any(s.get("name") == name and s.get("conclusion") == "success" for s in matches[0].get("steps", []))
        for name in ("Deploy DEV", "Verify public health endpoint")
    )

def security_status(runs, sha):
    matches = [r for r in runs if r.get("head_sha") == sha and r.get("head_branch") == "main"
               and r.get("event") == "push" and r.get("path", "").split("@")[0] == ".github/workflows/security-check.yml"]
    if not matches:
        return "pending"
    latest = max(matches, key=lambda r: r["id"])
    return latest.get("conclusion") or "pending"

def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ["RELEASE_SHA"]
    run = os.environ["RELEASE_RUN"]
    jobs = api(f"repos/{repo}/actions/runs/{run}/jobs?filter=latest&per_page=100")["jobs"]
    require(dev_ok(jobs), "Automatic PROD requires successful actual DEV deployment and health smoke")
    deadline = time.monotonic() + 600
    while True:
        require(api(f"repos/{repo}/git/ref/heads/main")["object"]["sha"] == sha, "Release superseded")
        runs = api(f"repos/{repo}/actions/workflows/security-check.yml/runs?head_sha={sha}&branch=main&event=push&per_page=100")["workflow_runs"]
        status = security_status(runs, sha)
        if status == "success":
            print("Exact main commit passed DEV and repository security")
            return
        require(status == "pending", f"Security gate rejected release: {status}")
        require(time.monotonic() < deadline, "Security result unavailable within gate timeout")
        time.sleep(15)

if __name__ == "__main__":
    main()

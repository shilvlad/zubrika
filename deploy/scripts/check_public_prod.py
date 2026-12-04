"""Public edge smoke: no Basic Auth, no anonymous private API access."""
import json
import os
from urllib.request import urlopen
from urllib.error import HTTPError

base = "https://" + os.environ["PROD_DOMAIN"]
def fetch(path):
    try:
        with urlopen(base + path, timeout=15) as res:
            return res.status, res.headers, res.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()
def require(path, status):
    code, headers, body = fetch(path)
    assert code == status, (path, code, status)
    assert "basic" not in headers.get("WWW-Authenticate", "").lower(), path
    return body
assert b'id="app"' in require("/",200)
health = json.loads(require("/health",200))
assert health["status"]=="ok" and health["environment"]=="prod"
if os.getenv("RELEASE_SHA"):
    assert health["version"]==os.environ["RELEASE_SHA"]
assert json.loads(require("/api/v1/health",200))["status"]=="ok"
assert json.loads(require("/api/v1/auth/config",200))=={"enabled":True,"test_email":False}
assert json.loads(require("/api/v1/auth/oauth/vk/config",200))=={"enabled":bool(os.getenv("VK_CLIENT_ID")),"linked":False}
for path in ("/api/v1/profile","/api/v1/catalog/subjects","/api/v1/admin/imports","/api/v1/technical/database"):
    require(path,401)
print("Public HTTPS, VK config, anonymous private API rejection: OK")

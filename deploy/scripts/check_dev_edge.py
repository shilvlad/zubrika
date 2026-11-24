"""Verify public health and protected HTTPS access without creating DEV accounts."""
import base64
import json
import os
import urllib.error
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


client = urllib.request.build_opener(NoRedirect)
domain = os.environ["DEV_DOMAIN"]
base = "https://" + domain
auth = "Basic " + base64.b64encode(("dev:" + os.environ["DEV_EDGE_PASSWORD"]).encode()).decode()


def call(path, expected, credentials=None, url=base, headers=None):
    request = urllib.request.Request(url + path, headers=headers or {})
    if credentials:
        request.add_header("Authorization", credentials)
    try:
        response = client.open(request, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            raise RuntimeError(f"{path}: expected {expected}, got {response.status}")
        return response.read(), response.headers


_, headers = call("/", 308, url="http://" + domain)
assert headers.get("Location") == base + "/"
for path in ("/", "/api/v1/auth/config", "/api/v1/profile", "/api/v1/admin/monitoring"):
    _, headers = call(path, 401)
    assert headers.get("WWW-Authenticate", "").startswith("Basic")
call("/", 401, "Basic " + base64.b64encode(b"dev:incorrect").decode())
body, _ = call("/", 200, auth)
assert b'id="app"' in body
body, _ = call("/api/v1/auth/config", 200, auth)
assert json.loads(body) == {"enabled": True, "test_email": True}
_, headers = call("/api/v1/profile", 401, auth)
assert not headers.get("WWW-Authenticate"), "Application session rejection must not challenge Basic Auth"
call("/api/v1/admin/monitoring", 401, auth)
for path in ("/health", "/api/v1/health"):
    body, _ = call(path, 200)
    assert json.loads(body)["status"] == "ok"
print("HTTPS redirect, private UI/API, test auth config and public health verified.")

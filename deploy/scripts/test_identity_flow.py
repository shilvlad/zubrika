"""Integration smoke test against isolated local CI database; stdlib only."""
import json
import urllib.request
import urllib.error
import http.cookiejar

base = "http://127.0.0.1:18080"
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def call(path, method="GET", data=None, status=200, origin=base):
    req = urllib.request.Request(base + "/api/v1" + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method, headers={"Content-Type": "application/json", "Origin": origin})
    try:
        res = client.open(req, timeout=15)
    except urllib.error.HTTPError as exc:
        res = exc
    with res:
        assert res.status == status, (path, res.status, status)
        return json.load(res)


assert call("/auth/config")["enabled"]
assert call("/auth/register", "POST", {"email": "student@example.com", "password": "test-password-123",
    "display_name": "Ученик", "current_grade": 7}, 403, "http://wrong.example")
registration = {"email": "student@example.com", "password": "test-password-123",
                "display_name": "Ученик", "current_grade": 7}
token = call("/auth/register", "POST", registration, 201)["test_verification_token"]
call("/auth/register", "POST", registration, 409)
credentials = {"email": registration["email"], "password": registration["password"]}
call("/auth/login", "POST", credentials, 401)
call("/auth/verify", "POST", {"token": token})
call("/auth/verify", "POST", {"token": token}, 400)
call("/auth/login", "POST", credentials)
assert call("/profile")["current_grade"] == 7
assert call("/profile", "PUT", {"display_name": "Новый псевдоним", "current_grade": 8, "theme": "dark"})["current_grade"] == 8
assert call("/profile")["theme"] == "dark"
assert [g["id"] for g in call("/catalog/grades")] == list(range(5, 12))
assert [s["code"] for s in call("/catalog/subjects")] == ["history"]
assert call("/catalog/topics?subject=history&grade=5")["topics"] == []
assert call("/catalog/topics?subject=history&grade=11")["topics"] == []
assert [t["code"] for t in call("/catalog/topics?subject=history&grade=7")["topics"]] == ["ci-root","ci-child"]
assert call("/catalog/items?subject=history&grade=7&topic=ci-root")[0]["attributes"]["year"] == 1517
assert call("/catalog/items?subject=history&grade=8") == []
call("/catalog/topics?subject=history&grade=12", status=422)
call("/catalog/topics?subject=unknown&grade=7", status=404)
call("/auth/logout", "POST", {})
call("/catalog/subjects", status=401)
call("/profile", status=401)
print("Identity flow verified: register, verify once, login, update profile, logout, origin rejection")

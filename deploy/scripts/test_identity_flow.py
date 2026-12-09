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
registration = {"email": "student@example.com", "password": "test-password-123"}
token = call("/auth/register", "POST", registration, 201)["test_verification_token"]
call("/auth/register", "POST", registration, 409)
credentials = {"email": registration["email"], "password": registration["password"]}
call("/auth/login", "POST", credentials, 401)
call("/auth/verify", "POST", {"token": token})
call("/auth/verify", "POST", {"token": token}, 400)
call("/auth/login", "POST", credentials)
assert call("/profile")["current_grade"] == 7
assert call("/profile")["display_name"] == "Ученик"
assert call("/profile","PUT",{"display_name":"","current_grade":7,"theme":"system"})["display_name"] == "Ученик"
assert call("/profile", "PUT", {"display_name": "Новый псевдоним", "current_grade": 8, "theme": "dark"})["current_grade"] == 8
assert call("/profile")["theme"] == "dark"
assert call("/profile")["require_card_rating"] is True
prefs={"display_name":"Новый псевдоним","current_grade":8,"theme":"dark"}
assert call("/profile","PUT",{**prefs,"require_card_rating":False})["require_card_rating"] is False
assert call("/profile")["require_card_rating"] is False
assert call("/profile","PUT",prefs)["require_card_rating"] is False
assert call("/profile","PUT",{**prefs,"require_card_rating":True})["require_card_rating"] is True
assert [g["id"] for g in call("/catalog/grades")] == list(range(5, 12))
assert [s["code"] for s in call("/catalog/subjects")] == ["history"]
assert call("/catalog/topics?subject=history&grade=5")["topics"] == []
assert call("/catalog/topics?subject=history&grade=11")["topics"] == []
assert [t["code"] for t in call("/catalog/topics?subject=history&grade=7")["topics"]] == ["ci-root","ci-child"]
assert call("/catalog/items?subject=history&grade=7&topic=ci-root")[0]["attributes"]["year"] == 1517
assert call("/catalog/items?subject=history&grade=8") == []
call("/catalog/topics?subject=history&grade=12", status=422)
call("/catalog/topics?subject=unknown&grade=7", status=404)
call("/technical/database",status=403)
from uuid import uuid4
cards=call("/learning/cards?subject=history&grade=7&mode=due")
assert len(cards)==1 and cards[0]["back"]=="1517 год",cards
card=cards[0]
assert not card["favorite"]
assert call("/learning/today?subject=history&grade=7")["new"]==1
assert call("/learning/cards?subject=history&grade=7&mode=today")[0]["card_id"]==card["card_id"]
fav="/learning/favorites/"+card["knowledge_item_id"]
body={"favorite":True,"subject":"history","grade":7}
assert call(fav,"PUT",body)["favorite"]
assert call(fav,"PUT",body)["favorite"]
assert len(call("/learning/cards?subject=history&grade=7&mode=favorites"))==1
assert call("/learning/today?subject=history&grade=7")["favorites"]==1
call(fav,"PUT",body,403,"http://wrong.example")
review={k:card[k] for k in ("knowledge_item_id","card_id","direction","semantic_revision","version")}
review.update(request_id=str(uuid4()),rating=3,subject="history",grade=7)
r=call("/learning/review","POST",review)
assert r["version"]==1
assert call("/learning/review","POST",review)==r
review["request_id"]=str(uuid4())
call("/learning/review","POST",review,409)
assert call("/learning/cards?subject=history&grade=7&mode=due")==[]
assert call("/learning/cards?subject=history&grade=7&mode=all")[0]["version"]==1
assert call("/learning/today?subject=history&grade=7")["reviewed_today"]==1
assert call("/learning/cards?subject=history&grade=7&mode=favorites")[0]["version"]==1
assert not call(fav,"PUT",{**body,"favorite":False})["favorite"]
assert call("/learning/cards?subject=history&grade=7&mode=favorites")==[]
assert call("/profile","PUT",{"display_name":"Ученик","current_grade":7,"theme":"dark","timezone":"Europe/Helsinki","daily_review_limit":10})["daily_review_limit"]==10
assert call("/learning/today?subject=history&grade=7")["timezone"]=="Europe/Helsinki"
call("/auth/logout", "POST", {})
call(fav,"PUT",body,401)
call("/learning/today?subject=history&grade=7",status=401)
call("/learning/cards?subject=history&grade=7",status=401)
call("/technical/database",status=401)
call("/catalog/subjects", status=401)
call("/profile", status=401)
# Private validation response must not echo caller input.
secret_marker="ci-private-validation-marker"
req=urllib.request.Request(base+"/api/v1/profile",data=json.dumps({"theme":secret_marker}).encode(),method="PUT",headers={"Origin":base,"Content-Type":"application/json"})
try:
    client.open(req,timeout=15)
except urllib.error.HTTPError as exc:
    assert exc.code==422
    assert secret_marker.encode() not in exc.read()
    assert exc.headers.get("Cache-Control")=="no-store"
else:
    raise AssertionError("Expected validation rejection")
print("Identity flow verified: register, verify once, login, update profile, logout, origin rejection")

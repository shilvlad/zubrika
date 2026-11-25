"""Create a dedicated synthetic E2E administrator on isolated local/CI only."""
import json, urllib.request, urllib.error
base="http://127.0.0.1:18080"
def call(path,body):
    req=urllib.request.Request(base+"/api/v1"+path,data=json.dumps(body).encode(),headers={"Origin":base,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=15) as r:
            return r.status,json.load(r)
    except urllib.error.HTTPError as e:
        return e.code,json.load(e)
email="e2e-admin@example.com"
status,data=call("/auth/register",{"email":email,"password":"test-password-123","display_name":"E2E Admin","current_grade":7})
if status==201:
    assert call("/auth/verify",{"token":data["test_verification_token"]})[0]==200
else:
    assert status==409,(status,data)
assert call("/auth/login",{"email":email,"password":"test-password-123"})[0]==200
print("Synthetic E2E account ready")

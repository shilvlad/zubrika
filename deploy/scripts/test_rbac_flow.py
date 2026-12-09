"""Test role configuration, permission isolation and immediate revocation."""
import json,urllib.request,urllib.error,http.cookiejar,io,zipfile
base="http://127.0.0.1:18080"
def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(c,path,method="GET",body=None,status=200):
    binary=isinstance(body,bytes)
    req=urllib.request.Request(base+"/api/v1"+path,data=body if binary else json.dumps(body).encode() if body is not None else None,method=method,headers={"Origin":base,"Content-Type":"application/zip" if binary else "application/json"})
    try:r=c.open(req,timeout=30)
    except urllib.error.HTTPError as e:r=e
    with r:
        assert r.status==status,(path,r.status,status)
        return json.load(r)
a=client();m=client()
call(a,"/auth/login","POST",{"email":"student@example.com","password":"test-password-123"})
email="assessment-other@example.com"
call(m,"/auth/login","POST",{"email":email,"password":"test-password-123"})
assert call(a,"/profile")["is_admin"]
rows=call(a,"/admin/accounts/directory")["rows"]
assert rows and all(row["email"] in (None,"***@***") for row in rows)
assert all(not ({"reviews","answers","completed_exams","last_login_at","live_sessions"} & set(row)) for row in rows)
assert call(a,"/admin/accounts/statistics")["total"]>=2
config=call(a,"/admin/rbac")
assert "moderator" in {r["code"] for r in config["roles"]}
call(m,"/admin/rbac",status=403)
for path in ("/admin/accounts", "/admin/accounts/statistics", "/admin/accounts/directory", "/admin/rbac/audit"):
    call(m,path,status=403)
call(client(),"/admin/accounts/directory",status=401)
call(a,"/admin/rbac/account","PUT",{"email":email,"roles":["moderator"]})
assert "content.publish" in call(m,"/profile")["permissions"]
call(m,"/admin/imports")
for path in ("/admin/accounts", "/admin/accounts/statistics", "/admin/accounts/directory"):
    call(m,path,status=403)
reports=call(m,"/admin/question-reports")
assert reports
call(m,"/admin/question-reports/"+reports[0]["attempt_id"],"PUT",{"status":"resolved","resolution":"CI checked"})
call(m,"/admin/monitoring",status=403)
call(m,"/technical/database",status=403)
call(m,"/admin/rbac/account","PUT",{"email":email,"roles":["admin"]},403)
call(a,"/admin/rbac/account","PUT",{"email":email,"roles":["admin"]},403)
call(a,"/admin/rbac/roles/admin","PUT",{"code":"admin","name":"root","permissions":[]},422)
role={"code":"reviewer","name":"Reviewer","permissions":["reports.view"]}
call(a,"/admin/rbac/roles/reviewer","PUT",role)
call(a,"/admin/rbac/account","PUT",{"email":email,"roles":["reviewer"]})
call(m,"/admin/question-reports")
call(m,"/admin/imports",status=403)
call(m,"/admin/question-reports/"+reports[0]["attempt_id"],"PUT",{"status":"rejected","resolution":"no"},403)
call(a,"/admin/rbac/roles/reviewer","PUT",{**role,"permissions":["content.import"]})
call(m,"/admin/question-reports",status=403)
call(m,"/admin/imports")
b=io.BytesIO()
with zipfile.ZipFile(b,"w") as z:
    z.writestr("manifest.json",'{"schema_version":1,"subject":"history","language":"ru","change_reason":"CI"}')
    z.writestr("terms.csv","external_id,title,definition,difficulty,status\nrbac-ci-draft,Term,Definition,1,draft\n")
call(m,"/admin/imports/dry-run?allow_publish=true","POST",b.getvalue(),403)
assert call(m,"/admin/imports/dry-run","POST",b.getvalue())["status"]=="success"
call(a,"/admin/rbac/account","PUT",{"email":email,"roles":[]})
call(m,"/admin/imports",status=403)
assert len(call(a,"/admin/rbac/audit"))>0
print("RBAC verified: configurable roles, moderation, permission isolation, immediate revocation, protected root and audit")

"""Integration checks for personal content, snapshots, access and moderation."""
import json,urllib.request,urllib.error,http.cookiejar,uuid
base="http://127.0.0.1:18080"
def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(c,path,method="GET",body=None,status=200):
    req=urllib.request.Request(base+"/api/v1"+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers={"Origin":base,"Content-Type":"application/json"})
    try:r=c.open(req,timeout=30)
    except urllib.error.HTTPError as e:r=e
    with r:
        assert r.status==status,(path,r.status,status)
        return json.load(r)
a=client();b=client()
call(a,"/auth/login","POST",{"email":"student@example.com","password":"test-password-123"})
call(b,"/auth/login","POST",{"email":"assessment-other@example.com","password":"test-password-123"})
assert call(a,"/profile")["is_admin"]
assert not call(b,"/profile")["is_admin"]
did=call(b,"/personal/decks","POST",{"name":"CI private deck","subject":"History","grade":7})["id"]
p="/personal/decks/"+did
assert not call(a,"/personal/decks")
call(a,p+"/cards",status=404)
call(a,p+"/publish","POST",{},404)
for i in range(10):
    cid=call(b,p+"/cards","POST",{"front":f"Question {i}","back":f"Answer {i}","options":["Wrong A","Wrong B","Wrong C"]})["id"]
r=call(b,p+"/cards/"+cid+"/review","POST",{"request_id":str(uuid.uuid4()),"rating":3,"revision":1,"version":0})
assert r["version"]==1
s=call(b,p+"/rounds","POST",{"mode":"exam"})
rp=p+"/rounds/"+s["id"]
call(a,rp,status=404)
for i in range(10):
    q=s["question"]
    assert len(set(q["options"]))==4 and "correct_index" not in q
    body={"question_id":q["id"],"selected_index":0,"version":s["version"]}
    s=call(b,rp+"/answer","POST",body)
    assert call(b,rp+"/answer","POST",body)==s
    if i<9:assert s["result"] is None and s["score"] is None and s["feedback"] is None
assert s["status"]=="completed" and len(s["result"])==10
t=call(b,p+"/rounds","POST",{"mode":"training"})
q=t["question"]
t=call(b,p+"/rounds/"+t["id"]+"/answer","POST",{"question_id":q["id"],"selected_index":0,"version":t["version"]})
assert t["feedback"] is not None
sid=call(b,p+"/publish","POST",{})["id"]
sp="/community/decks/"+sid
call(a,sp,status=404)
call(b,"/admin/community",status=403)
row=next(x for x in call(a,"/admin/community") if x["id"]==sid)
call(a,"/admin/community/"+sid,"PUT",{"status":"approved","revision":row["revision"],"note":"CI approved"})
assert len(call(a,sp)["cards"])==10
call(a,sp+"/like?value=true","PUT")
call(a,sp+"/like?value=true","PUT")
assert next(x for x in call(a,"/community/decks") if x["id"]==sid)["likes"]==1
call(a,sp+"/like?value=false","PUT")
assert next(x for x in call(a,"/community/decks") if x["id"]==sid)["likes"]==0
copy=call(a,sp+"/copy","POST",{})["id"]
assert len(call(a,"/personal/decks/"+copy+"/cards"))==10
call(b,p+"/withdraw","POST",{})
call(a,sp,status=404)
assert len(call(a,"/personal/decks/"+copy+"/cards"))==10
official=call(b,"/learning/cards?subject=history&grade=7&mode=all")[0]
call(b,p+"/copy-official","POST",{"knowledge_item_id":official["knowledge_item_id"],"subject":"history","grade":7})
assert len(call(b,p+"/cards"))==11
call(b,"/admin/accounts",status=403)
assert not call(a,"/admin/accounts?search=assessment-other")
accounts=call(a,"/admin/accounts?search=assessment-other%40example.com")
assert len(accounts)==1 and accounts[0]["email"]=="***@***"
uid=accounts[0]["id"]
call(a,"/admin/accounts/"+uid,"PUT",{"action":"block"})
call(b,"/profile",status=401)
call(a,"/admin/accounts/"+uid,"PUT",{"action":"unblock"})
call(b,"/auth/login","POST",{"email":"assessment-other@example.com","password":"test-password-123"})
assert len(call(b,p+"/cards"))==11
call(a,"/personal/decks/"+copy,"DELETE")
call(b,p,"DELETE")
print("Personal content, exams, community and account controls verified")

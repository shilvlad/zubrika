"""P1 regression: plans, ownership, manual questions, collections, reset, catalog."""
import json,urllib.request,urllib.error,http.cookiejar,uuid
from datetime import date,timedelta
base="http://127.0.0.1:18080"
def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(c,path,method="GET",body=None,status=200):
    req=urllib.request.Request(base+"/api/v1"+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers={"Origin":base,"Content-Type":"application/json"})
    try:r=c.open(req,timeout=30)
    except urllib.error.HTTPError as e:r=e
    with r:
        assert r.status==status,(path,r.status,status,r.read().decode())
        return json.load(r)
a=client();b=client()
for c,email in [(a,"student@example.com"),(b,"assessment-other@example.com")]:
    call(c,"/auth/login","POST",{"email":email,"password":"test-password-123"})
assert call(a,"/profile")["is_admin"]
call(b,"/admin/content/subjects",status=403)
subject="/admin/content/subjects/ci-p1"
call(a,subject,"PUT",{"name":"CI P1","status":"published"})
call(a,subject+"/topics/root","PUT",{"name":"Root","grades":[7],"status":"published"})
call(a,subject+"/topics/child","PUT",{"name":"Child","parent_code":"root","grades":[7],"status":"published"})
call(a,subject+"/topics/root","PUT",{"name":"Root","parent_code":"child","grades":[7],"status":"published"},422)
assert len(call(a,subject+"/topics"))==2
rows=call(a,"/learning/cards?subject=history&grade=7&topic=ci-root&mode=all")
assert rows
card=rows[0];iid=card["knowledge_item_id"]
cp=call(b,"/users/collections","POST",{"name":"CI","item_ids":[iid]})["id"]
assert len(call(b,"/learning/cards?subject=history&grade=7&collection="+cp))==1
call(a,"/learning/cards?subject=history&grade=7&collection="+cp,status=404)
call(b,"/users/collections/"+cp+"/member","PUT",{"knowledge_item_id":iid,"included":False})
assert not call(b,"/learning/cards?subject=history&grade=7&collection="+cp)
call(b,"/users/collections/"+cp,"DELETE")
plan={"name":"CI exam","subject":"history","grade":7,"topics":["ci-root"],"exam_date":str(date.today()+timedelta(days=7))}
pid=call(b,"/users/plans","POST",plan)["id"]
pp="/users/plans/"+pid
call(a,pp+"/summary",status=404)
assert call(b,pp+"/summary")["exam_ready"]
active=call(b,"/assessment/active?mode=exam")
if active:call(b,"/assessment/sessions/"+active["id"]+"/abandon","POST",{})
other=call(b,"/assessment/start","POST",{"mode":"exam","subject":"history","grade":7,"topic":"ci-root"})
call(b,pp+"/exam","POST",{},409)
call(b,"/assessment/sessions/"+other["id"]+"/abandon","POST",{})
exam=call(b,pp+"/exam","POST",{})
assert exam["topics"]==["ci-root"] and exam["grade_version"]=="school-10-v1"
call(b,"/assessment/sessions/"+exam["id"]+"/abandon","POST",{})
call(b,pp,"DELETE")
m=call(a,"/admin/content/items/"+iid)
manual={"card":{"front":"CI manual front","back":"CI manual back"},"question":{"prompt":"CI manual question","options":["Correct","B","C","D"],"correct_index":0},"revision":m["revision"],"reason":"CI manual regression"}
call(b,"/admin/content/items/"+iid+"/manual","PUT",manual,403)
call(a,"/admin/content/items/"+iid+"/manual","PUT",manual)
assert any(x["front"]=="CI manual front" or x["back"]=="CI manual front" for x in call(a,"/learning/cards?subject=history&grade=7&topic=ci-root"))
assert call(a,"/admin/content/items/"+iid+"/revisions")[0]["change_reason"]=="CI manual regression"
assert call(a,"/admin/content/coverage?subject=history&grade=7")
before=call(b,"/assessment/statistics?subject=history&grade=7&topic=ci-root")
call(b,"/users/progress/reset","POST",{"subject":"history","grade":7,"topic":"ci-root","confirm":False},422)
assert call(b,"/users/progress/reset","POST",{"subject":"history","grade":7,"topic":"ci-root","confirm":True})["history_preserved"]
after=call(b,"/assessment/statistics?subject=history&grade=7&topic=ci-root")
assert before["modes"]==after["modes"]
print("Final P1 regression checks passed")

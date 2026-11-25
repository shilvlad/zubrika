"""HTTP integration test; no external accounts or production data."""
import json,urllib.request,urllib.error,http.cookiejar
base="http://127.0.0.1:18080"
def client():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(c,path,method="GET",body=None,status=200):
    req=urllib.request.Request(base+"/api/v1"+path,data=json.dumps(body).encode() if body is not None else None,
        method=method,headers={"Content-Type":"application/json","Origin":base})
    try: r=c.open(req,timeout=15)
    except urllib.error.HTTPError as e: r=e
    with r:
        assert r.status==status,(path,r.status,status)
        return json.load(r)
c=client(); other=client()
call(c,"/assessment/active?mode=exam",status=401)
call(c,"/auth/login","POST",{"email":"student@example.com","password":"test-password-123"})
reg={"email":"assessment-other@example.com","password":"test-password-123","display_name":"Other","current_grade":7}
token=call(other,"/auth/register","POST",reg,201)["test_verification_token"]
call(other,"/auth/verify","POST",{"token":token})
call(other,"/auth/login","POST",{"email":reg["email"],"password":reg["password"]})
params={"subject":"history","grade":7,"topic":"ci-root"}
call(c,"/assessment/start","POST",{**params,"grade":5,"mode":"exam"},409)
exam=call(c,"/assessment/start","POST",{**params,"mode":"exam"})
sid=exam["id"]; path="/assessment/sessions/"+sid
assert exam["total"]==10 and exam["score"] is None
assert call(c,"/assessment/start","POST",{**params,"mode":"exam"})["id"]==sid
call(other,path,status=404)
seen=set()
for i in range(10):
    q=exam["question"]
    assert q["id"] not in seen and len(set(q["options"]))==4
    seen.add(q["id"])
    assert "correct_index" not in q and "explanation" not in q
    if i==0:
        call(c,"/assessment/questions/"+q["id"]+"/report","POST",{"reason":"wrong_answer"},404)
        first_exam_question=q["id"]
    body={"question_id":q["id"],"selected_index":0,"version":exam["version"]}
    exam=call(c,path+"/answer","POST",body)
    assert call(c,path+"/answer","POST",body)==exam
    if i<9:
        assert exam["result"] is None and exam["feedback"] is None and exam["score"] is None
        assert call(c,"/assessment/active?mode=exam")==exam
        stats=call(c,"/assessment/statistics?subject=history&grade=7")
        assert stats["modes"]["exam"]["total"]==0
assert exam["status"]=="completed" and len(exam["result"])==10
rp="/assessment/questions/"+first_exam_question+"/report"
assert call(c,rp)["reported"] is False
assert call(c,rp,"POST",{"reason":"wrong_answer","comment":"Check date"})["reported"] is True
assert call(c,rp,"POST",{"reason":"ambiguous"})["status"]=="open"
assert call(c,rp)["reported"] is True
call(other,rp,status=404)
call(other,rp,"POST",{"reason":"wrong_answer"},404)
call(c,"/admin/question-reports",status=403)
assert exam["correct"]==sum(q["correct"] for q in exam["result"])
assert call(c,"/assessment/active?mode=exam") is None
stats=call(c,"/assessment/statistics?subject=history&grade=7")
assert stats["modes"]["exam"]["total"]==10 and len(stats["exams"])==1
training=call(c,"/assessment/start","POST",{**params,"mode":"training"})
path="/assessment/sessions/"+training["id"]
q=training["question"];body={"question_id":q["id"],"selected_index":0,"version":training["version"]}
training=call(c,path+"/answer","POST",body)
assert training["feedback"] is not None and training["score"] is None
rp="/assessment/questions/"+q["id"]+"/report"
assert call(c,rp,"POST",{"reason":"ambiguous","comment":"Check alternatives"})["reported"] is True
assert call(c,path+"/answer","POST",body)==training
body={"version":training["version"]}
nextq=call(c,path+"/next","POST",body)
assert nextq["question"]["id"]!=q["id"] and nextq["feedback"] is None
assert call(c,path+"/next","POST",body)==nextq
assert call(c,path+"/abandon","POST",{})["status"]=="abandoned"
assert call(c,"/assessment/statistics?subject=history&grade=7")["modes"]["training"]["total"]==1
assert call(other,"/assessment/statistics?subject=history&grade=7")["modes"]["exam"]["total"]==0
# Personal exclusions do not change completed exams or another account.
cards=call(c,"/learning/cards?subject=history&grade=7&mode=all")
iid=cards[0]["knowledge_item_id"]
mark="/users/exclusions/"+iid
assert call(c,mark,"PUT",{"excluded":True})["excluded"]
assert call(c,mark,"PUT",{"excluded":True})["excluded"]
assert call(c,"/users/exclusions")["total"]==1
assert call(other,"/users/exclusions")["total"]==0
prefs={"display_name":"Student","current_grade":7,"theme":"system","honor_exclusions":True}
assert call(c,"/profile","PUT",prefs)["honor_exclusions"]
assert iid not in {x["knowledge_item_id"] for x in call(c,"/learning/cards?subject=history&grade=7&mode=all")}
assert iid in {x["knowledge_item_id"] for x in call(other,"/learning/cards?subject=history&grade=7&mode=all")}
assert call(c,"/assessment/sessions/"+sid)["status"]=="completed"
assert call(c,"/profile","PUT",{**prefs,"honor_exclusions":False})["honor_exclusions"] is False
assert iid in {x["knowledge_item_id"] for x in call(c,"/learning/cards?subject=history&grade=7&mode=all")}
assert call(c,"/users/exclusions")["total"]==1
assert call(c,mark,"PUT",{"excluded":False})["excluded"] is False
assert call(c,"/users/exclusions")["total"]==0
print("Assessment verified: four options, 10-question exam, no early answer disclosure, resume, idempotency, training, owner isolation, statistics")

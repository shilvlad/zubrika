"""Bounded HTTP workload; disposable localhost stack only. No production URLs."""
import argparse, concurrent.futures, http.cookiejar, json, math, secrets, statistics, threading, time, urllib.request, urllib.error
from collections import defaultdict
from pathlib import Path
from uuid import uuid4

parser=argparse.ArgumentParser()
parser.add_argument("--users",type=int,choices=[5,20,50,100],default=5)
parser.add_argument("--seconds",type=int,choices=[30,120,300,600],default=30)
parser.add_argument("--output",type=Path,default=Path("load-report.json"))
args=parser.parse_args()
BASE="http://127.0.0.1:18080"
assert json.load(urllib.request.urlopen(BASE+"/health",timeout=5))["environment"]=="local"
lock=threading.Lock()
samples=defaultdict(list)
profiles=defaultdict(list)
errors=defaultdict(int)
runid=secrets.token_hex(6)
password=secrets.token_urlsafe(18)
def call(client,path,method="GET",data=None,expected=200,measure=True):
    start=time.monotonic()
    try:
        req=urllib.request.Request(BASE+"/api/v1"+path,data=json.dumps(data).encode() if data is not None else None,method=method,headers={"Content-Type":"application/json","Origin":BASE})
        with client.open(req,timeout=15) as r:
            if r.status!=expected: raise RuntimeError("unexpected status")
            result=json.load(r)
            if measure:
                for field in r.headers.get("X-Zubrika-Perf","").split(","):
                    if "=" in field:
                        key,value=field.split("=",1)
                        with lock:profiles[(path.split("?")[0],key)].append(float(value))
        if measure:
            with lock:samples[path.split("?")[0] if "/sessions/" not in path else "/assessment/answer"].append((time.monotonic()-start)*1000)
        return result
    except (urllib.error.HTTPError, OSError, ValueError, RuntimeError) as exc:
        with lock:errors[str(getattr(exc,"code",type(exc).__name__))]+=1
        raise
def setup(i):
    client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    email=f"load-{runid}-{i}@example.com"
    reg=call(client,"/auth/register","POST",{"email":email,"password":password,"display_name":"Load test","current_grade":7},201,False)
    call(client,"/auth/verify","POST",{"token":reg["test_verification_token"]},measure=False)
    return client,email
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    users=list(pool.map(setup,range(args.users)))
deadline=time.monotonic()+args.seconds
def work(user):
    c,email=user
    try:
        # Ramp logins to avoid artificial synchronized burst.
        time.sleep(users.index(user)*min(0.25, args.seconds/(4*args.users)))
        call(c,"/auth/login","POST",{"email":email,"password":password})
        while time.monotonic()<deadline:
            call(c,"/profile")
            call(c,"/catalog/topics?subject=history&grade=7")
            cards=call(c,"/learning/cards?subject=history&grade=7&mode=all")
            assert cards
            card=cards[0]
            review={k:card[k] for k in ("knowledge_item_id","card_id","direction","semantic_revision","version")}
            review.update(request_id=str(uuid4()),rating=3,subject="history",grade=7)
            call(c,"/learning/review","POST",review)
            call(c,"/catalog/topics?subject=mathematics&grade=8")
            call(c,"/learning/cards?subject=mathematics&grade=8&mode=all")
            exam=call(c,"/assessment/start","POST",{"subject":"history","grade":7,"mode":"exam","kind":"event"})
            for _ in range(10):
                q=exam["question"]
                exam=call(c,"/assessment/sessions/"+exam["id"]+"/answer","POST",{"question_id":q["id"],"selected_index":0,"version":exam["version"]})
                time.sleep(0.2)
            assert exam["status"]=="completed"
            call(c,"/assessment/statistics?subject=history&grade=7")
            time.sleep(1)
    except Exception as exc:
        with lock:errors["worker_failed"]+=1
        print(type(exc).__name__)
with concurrent.futures.ThreadPoolExecutor(max_workers=args.users) as pool:
    list(pool.map(work,users))
def p95(v):
    return round(sorted(v)[math.ceil(len(v)*.95)-1],1)
summary={k:{"count":len(v),"p95_ms":p95(v),"max_ms":round(max(v),1)} for k,v in samples.items() if v}
report={"users":args.users,"duration_s":args.seconds,"endpoints":summary,"errors":dict(errors),"profile":{p+":"+k:{"p95":p95(v),"count":len(v)} for (p,k),v in profiles.items()}}
args.output.write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if errors or not {"/assessment/start","/assessment/answer","/learning/review"} <= summary.keys():
    raise SystemExit("Load scenario errors or incomplete coverage")
violations=[]
for path,metrics in summary.items():
    limit=2000 if path in {"/assessment/start","/auth/login"} else 500
    if metrics["p95_ms"]>limit:violations.append(f"{path}: {metrics['p95_ms']} ms > {limit} ms")
if violations:raise SystemExit("p95 targets exceeded: "+"; ".join(violations))

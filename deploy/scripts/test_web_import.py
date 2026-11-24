import io,json,zipfile,http.cookiejar,urllib.request,urllib.error,sys
base="http://127.0.0.1:18080"
client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(path,method="GET",data=None,status=200,origin=base):
    binary=isinstance(data,bytes)
    req=urllib.request.Request(base+"/api/v1"+path,data=data if binary else json.dumps(data).encode() if data is not None else None,method=method,
        headers={"Origin":origin,"Content-Type":"application/zip" if binary else "application/json"})
    try:
        res=client.open(req,timeout=60)
    except urllib.error.HTTPError as exc:
        res=exc
    with res:
        assert res.status==status,(path,res.status,status)
        return json.load(res)
b=io.BytesIO()
with zipfile.ZipFile(b,"w") as z:
    z.writestr("manifest.json",'{"schema_version":1,"subject":"history","language":"ru","change_reason":"CI"}')
    z.writestr("terms.csv","external_id,title,definition,difficulty,status\nweb-ci-term,Test term,Test definition,1,draft\n")
payload=b.getvalue()
call("/admin/imports",status=401)
call("/auth/login","POST",{"email":"student@example.com","password":"test-password-123"})
if sys.argv[1]=="student":
    assert not call("/profile")["is_admin"]
    call("/admin/imports",status=403)
    call("/admin/imports/dry-run","POST",payload,403)
else:
    assert call("/profile")["is_admin"]
    call("/admin/imports/dry-run","POST",payload,403,origin="http://wrong.example")
    p=call("/admin/imports/dry-run","POST",payload)
    assert p["status"]=="success" and p["counts"]["inserted"]==1,p
    p2=call("/admin/imports/dry-run","POST",payload)
    assert p2["counts"]["inserted"]==1,p2
    path="/admin/imports/upsert?preview_id="+p["id"]
    call(path,"POST",payload+b"x",409)
    result=call(path,"POST",payload)
    assert result["status"]=="success",result
    assert call(path,"POST",payload)["id"]==result["id"]
    again=call("/admin/imports/dry-run","POST",payload)
    assert again["counts"].get("inserted",0)==0,again
    assert len(call("/admin/imports"))>=4
print("Web import checks passed:",sys.argv[1])

"""Expose only a fresh, bounded allowlisted host snapshot to administrators."""
import json
import math
import time
from pathlib import Path
from fastapi import APIRouter,Depends,Request,Response
from app.modules.identity.api import local_enabled,database
from app.modules.management.import_web import admin

router=APIRouter(prefix="/api/v1/admin",dependencies=[Depends(local_enabled)])
PATH=Path("/run/zubrika-monitoring/host.json")
FIELDS=("sampled_at","cpu_percent","cores","memory_total","memory_available",
        "swap_total","swap_free","disk_total","disk_available","load","uptime_seconds")

def read_snapshot(path=PATH,now=None):
    try:
        with path.open("rb") as stream:
            raw=stream.read(8193)
        if len(raw)>8192:
            raise ValueError()
        data=json.loads(raw)
        result={k:data[k] for k in FIELDS}
        def numeric(v):
            return type(v) in (int,float) and math.isfinite(v) and v>=0
        for k,v in result.items():
            if k=="load":
                if not isinstance(v,list) or len(v)!=3 or not all(numeric(x) for x in v):
                    raise ValueError()
            elif k=="cpu_percent" and v is None:
                continue
            elif not numeric(v):
                raise ValueError()
        age=(time.time() if now is None else now)-result["sampled_at"]
        if not -5<=age<=90:
            return {"status":"stale"}
        if result["cpu_percent"] is not None and result["cpu_percent"]>100:
            raise ValueError()
        for total,available in (("memory_total","memory_available"),("swap_total","swap_free"),("disk_total","disk_available")):
            if result[available]>result[total]:
                raise ValueError()
        if not result["cores"] or not result["memory_total"] or not result["disk_total"]:
            raise ValueError()
        return {"status":"ok",**result}
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        return {"status":"unavailable"}

@router.get("/monitoring")
def monitoring(request:Request,response:Response,db=Depends(database)):
    admin(request,db)
    response.headers["Cache-Control"]="no-store"
    return read_snapshot()

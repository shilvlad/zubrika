#!/usr/bin/env python3
"""Collect an allowlisted host snapshot from loopback Node Exporter."""
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

DEST=Path("/var/lib/zubrika-monitoring/host.json")
LINE=re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(.*)\})?\s+(\S+)$')
LABEL=re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"')
def parse(raw):
    rows={}
    for line in raw.splitlines():
        match=LINE.fullmatch(line)
        if not match:
            continue
        name,labels,value=match.groups()
        if name not in {"node_cpu_seconds_total","node_memory_MemTotal_bytes",
                        "node_memory_MemAvailable_bytes","node_memory_SwapTotal_bytes",
                        "node_memory_SwapFree_bytes","node_filesystem_size_bytes",
                        "node_filesystem_avail_bytes","node_load1","node_load5",
                        "node_load15","node_boot_time_seconds"}:
            continue
        value=float(value)
        if math.isfinite(value) and value>=0:
            rows.setdefault(name,[]).append((dict(LABEL.findall(labels or "")),value))
    return rows

def snapshot(rows,previous,now):
    def one(name,**labels):
        values=[v for l,v in rows.get(name,[]) if all(l.get(k)==x for k,x in labels.items())]
        if len(values)!=1:
            raise ValueError("Missing or ambiguous metric: "+name)
        return values[0]
    cpu=rows["node_cpu_seconds_total"]
    modes={"user","nice","system","idle","iowait","irq","softirq","steal"}
    total=sum(v for l,v in cpu if l.get("mode") in modes)
    idle=sum(v for l,v in cpu if l.get("mode") in {"idle","iowait"})
    cores=len({l["cpu"] for l,v in cpu})
    boot=one("node_boot_time_seconds")
    busy=None
    if previous and previous.get("boot")==boot and previous.get("cores")==cores:
        dt=total-previous["cpu_total"]
        di=idle-previous["cpu_idle"]
        if dt>0 and 0<=di<=dt:
            busy=round(100*(dt-di)/dt,1)
    memory=one("node_memory_MemTotal_bytes")
    available=one("node_memory_MemAvailable_bytes")
    swap=one("node_memory_SwapTotal_bytes")
    swapfree=one("node_memory_SwapFree_bytes")
    disk=one("node_filesystem_size_bytes",mountpoint="/")
    diskfree=one("node_filesystem_avail_bytes",mountpoint="/")
    if not cores or not memory or not disk or available>memory or diskfree>disk or swapfree>swap:
        raise ValueError("Invalid host metrics")
    return dict(sampled_at=now,cpu_percent=busy,cores=cores,memory_total=int(memory),
        memory_available=int(available),swap_total=int(swap),swap_free=int(swapfree),
        disk_total=int(disk),disk_available=int(diskfree),load=[one("node_load"+i) for i in ("1","5","15")],
        uptime_seconds=max(0,int(now-boot)),boot=boot,cpu_total=total,cpu_idle=idle)

def main():
    opener=build_opener(ProxyHandler({}))
    with opener.open("http://127.0.0.1:9100/metrics",timeout=5) as response:
        raw=response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:
        raise ValueError("Exporter output too large")
    try:
        previous=json.loads(DEST.read_text())
    except (OSError,ValueError):
        previous=None
    data=snapshot(parse(raw.decode()),previous,time.time())
    with tempfile.NamedTemporaryFile(mode="w",dir=DEST.parent,delete=False) as stream:
        temp=Path(stream.name)
        try:
            json.dump(data,stream,allow_nan=False)
            stream.flush()
            os.fchmod(stream.fileno(),0o644)
            os.replace(temp,DEST)
        finally:
            temp.unlink(missing_ok=True)

if __name__=="__main__":
    main()

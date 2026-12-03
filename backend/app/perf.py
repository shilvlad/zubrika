"""Opt-in local-only request timings; never record SQL, bind values or user identifiers."""
from contextvars import ContextVar
from contextlib import contextmanager
from time import perf_counter
import os
from sqlalchemy import event

current=ContextVar("request_perf",default=None)
def enabled():
    return os.getenv("APP_ENV")=="local" and os.getenv("PERF_PROFILE")=="true"

@contextmanager
def stage(name):
    m=current.get()
    if m is None:
        yield
        return
    start=perf_counter()
    try:
        yield
    finally:
        m[name]=m.get(name,0)+(perf_counter()-start)*1000

def attach(engine):
    if not enabled(): return
    @event.listens_for(engine,"before_cursor_execute")
    def before(conn,cursor,statement,parameters,context,executemany):
        if current.get() is not None:context._zubrika_start=perf_counter()
    @event.listens_for(engine,"after_cursor_execute")
    def after(conn,cursor,statement,parameters,context,executemany):
        m=current.get()
        start=getattr(context,"_zubrika_start",None)
        if m is not None and start is not None:
            m["sql"]=m.get("sql",0)+(perf_counter()-start)*1000
            m["queries"]=m.get("queries",0)+1

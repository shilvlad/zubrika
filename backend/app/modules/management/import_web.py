"""Bounded ZIP adapter for shared CSV import."""
import csv,hashlib,io,stat,tempfile,zipfile
from datetime import UTC,datetime,timedelta
from pathlib import Path
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from sqlalchemy import Table,Column,Uuid,String,Boolean,Text,DateTime,CheckConstraint,Index,func,text,select,insert
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db import Base
from app.modules.identity.api import local_enabled,require_account,database,session_factory
from app.modules.identity.roles import is_admin,has_permission,log_action
from app.modules.identity.models import Account
from app.modules.content.import_csv import HEADERS,ImportFailure,load_bundle,apply

MAX_ZIP=2*1024*1024
MAX_EXPANDED=8*1024*1024
jobs=Table("import_jobs",Base.metadata,Column("id",Uuid,primary_key=True),Column("initiated_by",Uuid,nullable=False),
    Column("file_checksum",String(64),nullable=False),Column("import_mode",String(16),nullable=False),
    Column("allow_publish",Boolean,nullable=False),Column("status",String(16),nullable=False),
    Column("counts",JSONB,nullable=False),Column("error",Text),Column("preview_id",Uuid),
    Column("created_at",DateTime(timezone=True),nullable=False,server_default=func.now()),
    CheckConstraint("status IN ('success','failed')",name="ck_import_status"),
    CheckConstraint("import_mode IN ('dry-run','upsert')",name="ck_import_mode"),schema="management")
Index("ix_import_jobs_created",jobs.c.created_at)
Index("uq_import_preview",jobs.c.preview_id,unique=True,postgresql_where=text("import_mode='upsert' AND status='success'"))
router=APIRouter(prefix="/api/v1/admin",dependencies=[Depends(local_enabled)])

def admin(request,db):
    account=require_account(request,db)
    if not is_admin(db,account.id):
        raise HTTPException(403,"Administrator access required")
    return account

def content_operator(request,db,publish=False):
    account=require_account(request,db)
    if not has_permission(db,account.id,"content.import") or publish and not has_permission(db,account.id,"content.publish"):
        raise HTTPException(403,"Content permission required")
    return account

def read_zip(payload):
    if not payload or len(payload)>MAX_ZIP:
        raise ImportFailure("ZIP: invalid archive size")
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            allowed={"manifest.json",*HEADERS}
            seen=set()
            size=0
            entries=archive.infolist()
            if len(entries)>len(allowed):
                raise ImportFailure("ZIP: too many entries")
            for entry in entries:
                name=entry.filename
                mode=stat.S_IFMT(entry.external_attr>>16)
                if name not in allowed or name in seen or entry.is_dir() or mode not in {0,stat.S_IFREG} or entry.flag_bits&1:
                    raise ImportFailure("ZIP: unsafe or unsupported entry")
                seen.add(name)
                size+=entry.file_size
                if size>MAX_EXPANDED:
                    raise ImportFailure("ZIP: expanded size limit")
                with archive.open(entry) as stream:
                    data=stream.read(MAX_EXPANDED+1)
                if len(data)!=entry.file_size or len(data)>MAX_EXPANDED:
                    raise ImportFailure("ZIP: invalid entry size")
                (directory/name).write_bytes(data)
        manifest,data=load_bundle(directory)
        if sum(map(len,data.values()))>3000:
            raise ImportFailure("CSV: maximum 3000 rows per archive")
        return manifest,data

def serialize(row):
    return {k:v.isoformat() if isinstance(v,datetime) else str(v) if isinstance(v,UUID) else v for k,v in row.items()}

def process(account_id,payload,publish,mode,preview_id):
    checksum=hashlib.sha256(payload).hexdigest()
    jid=uuid4()
    values=dict(id=jid,initiated_by=account_id,file_checksum=checksum,import_mode=mode,allow_publish=publish,
                preview_id=preview_id,counts={},status="failed")
    with session_factory()() as db:
        db.execute(text("SET LOCAL lock_timeout = '10s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
        account=db.get(Account,account_id)
        if not account or account.status!="active" or not account.email_verified_at or not has_permission(db,account_id,"content.import") or publish and not has_permission(db,account_id,"content.publish"):
            raise HTTPException(403,"Administrator access required")
        prior=None
        if mode=="upsert":
            prior=db.execute(select(jobs).where(jobs.c.id==preview_id)).mappings().one_or_none()
            if not prior or prior["initiated_by"]!=account_id or prior["file_checksum"]!=checksum or prior["allow_publish"]!=publish or prior["import_mode"]!="dry-run" or prior["status"]!="success":
                raise HTTPException(409,"Preview does not match archive")
            consumed=db.execute(select(jobs).where(jobs.c.preview_id==preview_id,jobs.c.status=="success",jobs.c.import_mode=="upsert")).mappings().one_or_none()
            if consumed:
                return serialize(consumed)
            if prior["created_at"]<datetime.now(UTC)-timedelta(minutes=30):
                raise HTTPException(409,"Preview expired")
        try:
            with db.begin_nested() as nested:
                manifest,data=read_zip(payload)
                db.execute(text("SET LOCAL statement_timeout = '20s'"))
                counts=apply(db,manifest,data,publish,restrict_drafts=not has_permission(db,account_id,"content.publish"))
                if mode=="dry-run":
                    nested.rollback()
                elif counts!=prior["counts"]:
                    raise ImportFailure("Catalog changed since preview; run a new preview")
            values.update(status="success",counts=counts)
        except ImportFailure as exc:
            values["error"]=str(exc)[:1000]
        except (zipfile.BadZipFile,NotImplementedError,RuntimeError,UnicodeError,csv.Error,ValueError,OSError):
            values["error"]="Invalid ZIP or CSV format"
        except SQLAlchemyError:
            values["error"]="Database rejected import; content changes rolled back"
        db.execute(insert(jobs).values(**values))
        log_action(db,account_id,"content.import."+mode,jid,{"status":values["status"],"checksum":checksum,"publish":publish,"counts":values["counts"]})
        db.commit()
        return serialize(db.execute(select(jobs).where(jobs.c.id==jid)).mappings().one())

@router.get("/imports")
def history(request:Request,response:Response,db=Depends(database)):
    content_operator(request,db)
    response.headers["Cache-Control"]="no-store"
    return [serialize(row) for row in db.execute(select(jobs).order_by(jobs.c.created_at.desc(),jobs.c.id).limit(50)).mappings()]

@router.post("/imports/{mode}")
async def upload(mode:str,request:Request,response:Response,allow_publish:bool=False,preview_id:UUID|None=None):
    if mode not in {"dry-run","upsert"} or (mode=="upsert")!=(preview_id is not None):
        raise HTTPException(422,"Invalid mode or preview")
    if request.headers.get("content-type","").split(";")[0]!="application/zip":
        raise HTTPException(415,"Expected application/zip")
    def identify():
        with session_factory()() as db:
            return content_operator(request,db,allow_publish).id
    account_id=await run_in_threadpool(identify)
    body=bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk)>MAX_ZIP:
            raise HTTPException(413,"ZIP exceeds 2 MiB")
        body.extend(chunk)
    try:
        result=await run_in_threadpool(process,account_id,bytes(body),allow_publish,mode,preview_id)
    except SQLAlchemyError:
        raise HTTPException(503,"Database busy; check import history before retrying") from None
    response.headers["Cache-Control"]="no-store"
    return result


@router.get("/curriculum-coverage")
def curriculum_coverage(request: Request, response: Response, db=Depends(database)):
    content_operator(request, db)
    from app.modules.content.coverage import coverage_matrix
    response.headers["Cache-Control"] = "no-store"
    return coverage_matrix(db)

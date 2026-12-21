"""Versioned, additive CSV import; validate and dry-run execute then roll back."""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from sqlalchemy import select, insert, update, text, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.models import Subject, Curriculum, Topic, TopicCurriculum, Grade
from app.modules.content.scope import BASIC_SCOPE
from app.modules.content.knowledge import types, items, sources, item_topics, item_grades, item_sources, revisions, manual, TYPE_NAMES

HEADERS = {
    "curriculum.csv": "code,version,name,source_url,status",
    "topics.csv": "code,parent_code,name,description,sort_order,status",
    "topic_grades.csv": "topic_code,curriculum_code,curriculum_version,grade",
    "sources.csv": "external_id,title,author,publisher,url,publication_year,source_type,license",
    "events.csv": "external_id,title,year,description,difficulty,status",
    "terms.csv": "external_id,title,definition,difficulty,status",
    "items.csv": "external_id,type,title,description,difficulty,status",
    "item_grades.csv": "external_id,curriculum_code,curriculum_version,grade",
    "item_topics.csv": "external_id,topic_code",
    "item_sources.csv": "external_id,source_external_id,locator",
}
KEYS = {name: fields.split(",")[:1] for name,fields in HEADERS.items()}
KEYS.update({"curriculum.csv":["code","version"],"topic_grades.csv":HEADERS["topic_grades.csv"].split(","),
             "item_grades.csv":HEADERS["item_grades.csv"].split(","),"item_topics.csv":["external_id","topic_code"],
             "item_sources.csv":["external_id","source_external_id"]})
CODE = re.compile(r"[a-z0-9][a-z0-9_.-]{0,127}")
STATUSES = {"draft","published","archived"}

class ImportFailure(ValueError):
    pass

def fail(row, field, message):
    raise ImportFailure(f"{row['_file']}:{row['_line']} [{field}]: {message}")

def required(row, field, max_length=10000):
    val=row[field]
    if not val or len(val)>max_length or "\x00" in val:
        fail(row,field,f"required, maximum {max_length} characters")
    return val

def code(row, field, limit=128):
    val=required(row,field,limit)
    if not CODE.fullmatch(val):
        fail(row,field,"invalid stable identifier")
    return val

def integer(row, field, low, high, optional=False):
    if optional and not row[field]:
        return None
    try:
        val=int(row[field])
    except ValueError:
        fail(row,field,"expected integer")
    if not low<=val<=high:
        fail(row,field,f"expected {low}..{high}")
    return val

def choice(row,field,allowed):
    if row[field] not in allowed:
        fail(row,field,"unsupported value")
    return row[field]

def url(row,field,optional=False):
    val=row[field]
    if not val and optional:
        return None
    try:
        parsed=urlsplit(val)
        if parsed.scheme not in {"http","https"} or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in val):
            raise ValueError()
    except ValueError:
        fail(row,field,"expected HTTP(S) source URL without credentials")
    return val

def load_bundle(directory):
    try:
        manifest=json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
    except (OSError,ValueError) as e:
        raise ImportFailure("manifest.json: invalid or missing manifest") from e
    if not isinstance(manifest,dict) or set(manifest)!={"schema_version","subject","language","change_reason"} or type(manifest["schema_version"]) is not int or manifest["schema_version"]!=1 or manifest["language"]!="ru" or not isinstance(manifest["subject"],str) or not CODE.fullmatch(manifest["subject"]) or not isinstance(manifest["change_reason"],str) or not manifest["change_reason"].strip():
        raise ImportFailure("manifest.json: expected schema_version=1, subject, language=ru and change_reason")
    data={}
    for path in directory.glob("*.csv"):
        if path.name not in HEADERS:
            raise ImportFailure(f"{path.name}: unsupported CSV")
    for name,header in HEADERS.items():
        data[name]=[]
        path=directory/name
        if not path.exists():
            continue
        seen=set()
        with path.open(encoding="utf-8-sig",newline="") as handle:
            reader=csv.DictReader(handle,strict=True)
            if reader.fieldnames!=header.split(","):
                raise ImportFailure(f"{name}:1: expected header {header}")
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise ImportFailure(f"{name}:{reader.line_num}: wrong column count")
                row={k:v.strip() for k,v in row.items()}
                row.update(_file=name,_line=reader.line_num)
                if any("\x00" in v for k,v in row.items() if not k.startswith("_")):
                    fail(row,"row","NUL character not permitted")
                key=tuple(row[k] for k in KEYS[name])
                if key in seen:
                    fail(row,"key","duplicate row")
                seen.add(key)
                data[name].append(row)
    return manifest,data

def lookup(db, table, row, **keys):
    result=db.execute(select(table).filter_by(**keys)).mappings().one_or_none()
    if result is None:
        fail(row,next(iter(keys)),"referenced record not found")
    return result

def upsert(db, table, keys, values, counts):
    old=db.execute(select(table).filter_by(**keys)).mappings().one_or_none()
    if old is None:
        result={**keys,**values}
        if "id" in table.c:
            result["id"]=uuid4()
        db.execute(insert(table).values(**result))
        counts["inserted"]+=1
        return result
    if any(old[k]!=v for k,v in values.items()):
        db.execute(update(table).filter_by(**keys).values(**values))
        counts["updated"]+=1
    else:
        counts["unchanged"]+=1
    return {**old,**values}

def apply(db, manifest, data, allow_publish=False, restrict_drafts=False, *, draft_manual=None):
    # One importer transaction at a time, including validation and dry-run.
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    if draft_manual is not None and (allow_publish or restrict_drafts):
        raise ImportFailure("manual sidecars require the isolated draft importer")
    counts=Counter()
    subject=db.execute(select(Subject.__table__).filter_by(code=manifest["subject"])).mappings().one_or_none()
    if subject is None:
        raise ImportFailure("manifest.json: subject not found")
    sid=subject["id"]
    def status(row, allowed=STATUSES):
        value=choice(row,"status",allowed)
        if value in {"published","active"} and not allow_publish:
            fail(row,"status","explicit --allow-publish required")
        return value
    def curriculum(row):
        return lookup(db,Curriculum.__table__,row,code=code(row,"curriculum_code",64),version=required(row,"curriculum_version",64))
    def topic(row,field="topic_code"):
        return lookup(db,Topic.__table__,row,subject_id=sid,code=code(row,field,96))
    def item(row):
        return lookup(db,items,row,subject_id=sid,external_id=code(row,"external_id"))
    def grade(row):
        n=integer(row,"grade",5,11)
        lookup(db,Grade.__table__,row,id=n,is_active=True)
        return n
    if restrict_drafts and not allow_publish:
        # A draft-only operator cannot change shared catalog structure or source records.
        # Existing curriculum/topic/source rows can still be referenced by draft items.
        for file in ("curriculum.csv","topics.csv","topic_grades.csv"):
            if data[file]:
                fail(data[file][0],"status","explicit --allow-publish required for curriculum or topic changes")
        for row in data["sources.csv"]:
            source=db.execute(select(sources.c.id).where(sources.c.external_id==code(row,"external_id"))).scalar_one_or_none()
            if source is not None:
                fail(row,"external_id","explicit --allow-publish required to update existing source")
    for row in sorted(data["curriculum.csv"],key=lambda r:r["status"]=="active"):
        st=status(row,{"draft","active","archived"})
        if st=="active" and not row["source_url"]:
            fail(row,"source_url","active curriculum requires a source URL")
        upsert(db,Curriculum.__table__,{"code":code(row,"code",64),"version":required(row,"version",64)},
            {"name":required(row,"name",160),"source_url":url(row,"source_url",True),"status":st},counts)
    # Topological order for new parents; DB trigger guards cycles even for existing nodes.
    pending={code(row,"code",96):row for row in data["topics.csv"]}
    while pending:
        progress=False
        for key,row in list(pending.items()):
            parent=row["parent_code"]
            if parent in pending:
                continue
            pid=topic(row,"parent_code")["id"] if parent else None
            upsert(db,Topic.__table__,{"subject_id":sid,"code":key},{"parent_id":pid,"name":required(row,"name",200),
                "description":row["description"] or None,"sort_order":integer(row,"sort_order",0,1000000),"status":status(row)},counts)
            del pending[key]
            progress=True
        if not progress:
            fail(next(iter(pending.values())),"parent_code","cycle in bundle")
    for row in data["topic_grades.csv"]:
        upsert(db,TopicCurriculum.__table__,{"topic_id":topic(row)["id"],"curriculum_id":curriculum(row)["id"],"grade_id":grade(row),"scope_code":BASIC_SCOPE},{},counts)
    for row in data["sources.csv"]:
        upsert(db,sources,{"external_id":code(row,"external_id")},{"title":required(row,"title",300),
            "author":row["author"] or None,"publisher":row["publisher"] or None,"url":url(row,"url",True),
            "publication_year":integer(row,"publication_year",1,9999,True),"source_type":code(row,"source_type",48),
            "license":row["license"] or None},counts)
    affected={}
    for file in ("events.csv","terms.csv","items.csv"):
        for row in data[file]:
            key=code(row,"external_id")
            if key in affected:
                fail(row,"external_id","duplicate across item files")
            kind={"events.csv":"event","terms.csv":"term"}.get(file,row.get("type"))
            if kind not in TYPE_NAMES or (file=="items.csv" and kind in {"event","term"}):
                fail(row,"type","use dedicated event/term file; unknown type")
            type_id=lookup(db,types,row,code=kind)["id"]
            attrs={}
            if kind=="event":
                year=integer(row,"year",-9999,9999,True)
                if year==0:
                    fail(row,"year","year zero does not exist")
                if year is not None:
                    attrs["year"]=year
            desc=required(row,"definition" if kind=="term" else "description")
            values={"subject_id":sid,"type_id":type_id,"title":required(row,"title",240),"description":desc,
                    "attributes":attrs,"difficulty":integer(row,"difficulty",1,5),"language_code":"ru","status":status(row)}
            old=db.execute(select(items).filter_by(external_id=key)).mappings().one_or_none()
            if draft_manual is not None and (values["status"]!="draft" or old is not None and old["status"]!="draft"):
                fail(row,"status","editorial import targets only new or existing draft items")
            if old and (old["subject_id"]!=sid or old["type_id"]!=type_id):
                fail(row,"external_id","subject/type of stable ID cannot change")
            semantic=old is None or any(old[k]!=values[k] for k in ("title","description","attributes"))
            changed=old is None or any(old[k]!=v for k,v in values.items())
            if old is None:
                iid=uuid4()
                db.execute(insert(items).values(id=iid,external_id=key,revision=1,semantic_revision=1,
                    published_at=func.now() if values["status"]=="published" else None,**values))
                counts["inserted"]+=1
            else:
                iid=old["id"]
            affected[key]={"row":row,"id":iid,"old":old,"values":values,"changed":changed,"semantic":semantic}
    if draft_manual is not None and set(draft_manual)!=set(affected):
        raise ImportFailure("every editorial item must have exactly one sidecar")
    def touch(row):
        key=code(row,"external_id")
        if draft_manual is not None and key not in affected:
            fail(row,"external_id","editorial import cannot link unrelated items")
        found=item(row)
        if key not in affected:
            affected[key]={"row":row,"id":found["id"],"old":found,"values":{},"changed":False,"semantic":False}
        return affected[key]
    for file,table,build in (
        ("item_grades.csv",item_grades,lambda r:({"curriculum_id":curriculum(r)["id"],"grade_id":grade(r),"scope_code":BASIC_SCOPE},{})),
        ("item_topics.csv",item_topics,lambda r:({"topic_id":topic(r)["id"]},{"subject_id":sid})),
        ("item_sources.csv",item_sources,lambda r:({"source_id":lookup(db,sources,r,external_id=code(r,"source_external_id"))["id"]},{"locator":required(r,"locator")}))):
        for row in data[file]:
            target=touch(row)
            keys,values=build(row)
            keys["knowledge_item_id"]=target["id"]
            before=counts["inserted"]+counts["updated"]
            upsert(db,table,keys,values,counts)
            if counts["inserted"]+counts["updated"]!=before:
                target["changed"]=True
    for key,target in affected.items():
        old=target["old"]
        iid=target["id"]
        values=target["values"]
        material=None if draft_manual is None else draft_manual[key]
        if material is not None:
            prior=db.execute(select(manual).where(manual.c.knowledge_item_id==iid)).mappings().one_or_none()
            if (prior is None or any(prior[k]!=material[k] for k in ("card","question"))
                    or old is not None and prior["semantic_revision"]!=old["semantic_revision"]):
                target["changed"]=target["semantic"]=True
        if old is not None and target["changed"]:
            db.execute(update(items).where(items.c.id==iid).values(**values,revision=old["revision"]+1,
                semantic_revision=old["semantic_revision"]+int(target["semantic"]),updated_at=func.now(),
                published_at=func.now() if values.get("status")=="published" and old["published_at"] is None else old["published_at"]))
            counts["updated"]+=1
        elif old is not None:
            counts["unchanged"]+=1
        current=db.execute(select(items).where(items.c.id==iid)).mappings().one()
        if material is not None and target["semantic"]:
            fields=dict(**material,semantic_revision=current["semantic_revision"],updated_at=func.now())
            db.execute(pg_insert(manual).values(knowledge_item_id=iid,**fields)
                .on_conflict_do_update(index_elements=[manual.c.knowledge_item_id],set_=fields))
        links={}
        for name,table in (("topics",item_topics),("grades",item_grades),("sources",item_sources)):
            links[name]=[{k:str(v) if k.endswith("_id") and k!="grade_id" else v for k,v in r.items()}
                for r in db.execute(select(table).where(table.c.knowledge_item_id==iid)).mappings()]
            links[name].sort(key=lambda r:json.dumps(r,sort_keys=True))
        if old is not None and old["status"]=="published" and target["changed"] and not allow_publish:
            fail(target["row"],"status","explicit --allow-publish required to modify or archive published item")
        if current["status"]=="published":
            if not all(links.values()):
                fail(target["row"],"status","published item requires grade, topic and source links")
            if target["changed"] and not allow_publish:
                fail(target["row"],"status","explicit --allow-publish required to modify published item")
        if target["changed"]:
            snapshot={k:current[k] for k in ("external_id","title","description","attributes","difficulty","language_code","status")}
            snapshot.update(subject_id=str(sid),type_id=str(current["type_id"]),links=links)
            if material is not None:
                snapshot.update(manual_card=material["card"],manual_question=material["question"])
            db.execute(insert(revisions).values(knowledge_item_id=iid,revision=current["revision"],
                semantic_revision=current["semantic_revision"],snapshot=snapshot,
                change_type="semantic" if target["semantic"] else "editorial",change_reason=manifest["change_reason"]))
    return dict(counts)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["validate","dry-run","upsert"])
    parser.add_argument("directory",type=Path)
    parser.add_argument("--allow-publish",action="store_true")
    args=parser.parse_args(argv)
    try:
        manifest,data=load_bundle(args.directory)
        engine=make_engine()
        try:
            with Session(engine) as db:
                result=apply(db,manifest,data,args.allow_publish)
                if args.mode=="upsert":
                    db.commit()
                else:
                    db.rollback()
        finally:
            engine.dispose()
        print(json.dumps({"mode":args.mode,"committed":args.mode=="upsert","counts":result},ensure_ascii=False))
        return 0
    except (ImportFailure,OSError,UnicodeError,csv.Error) as exc:
        print(str(exc),file=sys.stderr)
    except SQLAlchemyError as exc:
        print(f"Database rejected import ({type(exc).__name__}); transaction rolled back",file=sys.stderr)
    return 1

if __name__=="__main__":
    raise SystemExit(main())

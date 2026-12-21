"""Promote the reviewed senior MVP candidate in local/DEV only; dry-run by default."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.assessment.generator import generate
from app.modules.content.import_csv import HEADERS, ImportFailure, apply
from app.modules.content.models import Curriculum, Subject
from app.modules.content.service import active_curriculum, catalog_items
from import_curriculum_editorial import SUBJECTS, apply_batch, assert_disposable, require
from validate_curriculum_editorial import ValidationError, read_batch, validate_batch

VERSION = "2026-08-19"
URL = "https://fgosreestr.edsoo.ru/educational-program/34"
NAME = "Федеральная программа среднего общего образования"


def published_ids(db, subject, grade, topic=None):
    return {entry["external_id"] for entry in catalog_items(db, subject, grade, topic, None, 0) or []}


def promote(db, batches):
    require({(b["grade"], b["subject"]) for b in batches} ==
            {(grade, subject) for grade in (10, 11) for subject in SUBJECTS},
            "expected one or more reviewed batches for all ten senior pairs")
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    lower = active_curriculum(db, 7)
    require(lower is not None and (lower.code, lower.version) == ("ru-ooo", VERSION),
            "unexpected lower curriculum; no changes made")
    earlier = {(s, g): published_ids(db, s, g) for s in SUBJECTS for g in range(5, 10)}
    senior = db.execute(select(Curriculum).where(Curriculum.code == "ru-soo", Curriculum.version == VERSION)
                        .with_for_update()).scalar_one_or_none()
    active = active_curriculum(db, 10)
    require(active is None or senior is not None and active.id == senior.id, "different senior curriculum already active")
    if senior is None:
        senior = Curriculum(code="ru-soo", version=VERSION, name=NAME, source_url=URL, status="draft")
        db.add(senior)
        db.flush()
    require(senior.source_url == URL and senior.status in {"active", "draft"}, "unexpected senior curriculum")
    if active is None:
        for subject in sorted(SUBJECTS):
            row = db.execute(select(Subject).where(Subject.code == subject).with_for_update()).scalar_one_or_none()
            require(row is not None and row.status == "published", f"subject unavailable: {subject}")
        for b in batches:
            apply_batch(db, b)
            topic_code = f"g{b['grade']}-{b['subject']}-editorial-{b['strand']}"
            bundle = {file: [] for file in HEADERS}
            bundle["topics.csv"].append(dict(_file="topics.csv", _line=2, code=topic_code,
                parent_code="", name=b.get("topic_title", b["items"][0]["card"]["title"]).strip(),
                description="Базовый курс, 2026/27",
                status="published", sort_order="0"))
            for line, item in enumerate(b["items"], 2):
                bundle["terms.csv"].append(dict(_file="terms.csv", _line=line, external_id=item["external_id"],
                    title=item["card"]["title"].strip(), definition=item["card"]["definition"].strip(),
                    difficulty="2", status="published"))
            apply(db, {"subject": b["subject"], "change_reason": "Publication of reviewed senior MVP"},
                  bundle, allow_publish=True)
        senior.status = "active"
        db.flush()

    for b in batches:
        topic_code = f"g{b['grade']}-{b['subject']}-editorial-{b['strand']}"
        rows = catalog_items(db, b["subject"], b["grade"], topic_code, None, 0, internal=True) or []
        by_id = {row["external_id"]: row for row in rows}
        require(set(by_id) == {i["external_id"] for i in b["items"]}, f"visibility mismatch: {topic_code}")
        for item in b["items"]:
            row = by_id[item["external_id"]]
            require(row["manual_question"] == item["question"] and row["manual_card"]
                    and row["manual_card"]["front"] == item["card"]["title"]
                    and row["manual_card"]["back"] == item["card"]["definition"],
                    f"reviewed question/card mismatch: {item['external_id']}")
        require(len(generate(rows, rows, limit=10, kind="all")) == 10, f"exam too short: {topic_code}")
    require(earlier == {(s, g): published_ids(db, s, g) for s in SUBJECTS for g in range(5, 10)},
            "lower curriculum visibility changed")
    return {"senior_pairs": 10, "senior_items": sum(len(b["items"]) for b in batches), "already_active": active is not None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batches", nargs="+", type=Path)
    parser.add_argument("--commit-dev-candidate", action="store_true", help="otherwise validate and roll back")
    args = parser.parse_args(argv)
    try:
        env = os.getenv("APP_ENV")
        if env == "dev":
            release = os.getenv("EXPECTED_RELEASE_SHA", "")
            require(re.fullmatch(r"[a-f0-9]{40}", release) and os.getenv("APP_VERSION") == release,
                    "DEV requires the exact deployed release SHA")
        else:
            require(env == "local" and os.getenv("DB_HOST") in {"localhost", "127.0.0.1"}
                    and re.fullmatch(r"zubrika_editorial_[a-z0-9_]{1,32}", os.getenv("DB_NAME", "")),
                    "only exact-release DEV or disposable loopback local DB is accepted")
        batches, seen = [], {}
        for path in args.batches:
            batch = read_batch(path)
            validate_batch(batch, str(path), seen)
            require(batch["level"] == "basic" and batch["school_year"] == "2026/27" and batch["source"]["url"] == URL,
                    "candidate scope/version mismatch")
            batches.append(batch)
        engine = make_engine()
        try:
            with Session(engine) as db:
                if env == "local":
                    assert_disposable(db)
                report = promote(db, batches)
                db.commit() if args.commit_dev_candidate else db.rollback()
        finally:
            engine.dispose()
        print(json.dumps({**report, "committed": args.commit_dev_candidate}))
        return 0
    except (ImportFailure, ValidationError, SQLAlchemyError) as exc:
        print(str(exc) if not isinstance(exc, SQLAlchemyError)
              else f"Database rejected promotion: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

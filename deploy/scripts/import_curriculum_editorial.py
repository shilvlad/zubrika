"""Proof-path importer for basic Zubrika drafts, on an isolated local database."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.content.import_csv import HEADERS, ImportFailure, apply
from app.modules.content.knowledge import sources
from app.modules.content.models import Curriculum, Subject, Topic
from validate_curriculum_editorial import ValidationError, read_batch, validate_batch


SUBJECTS = {"history", "geography", "russian", "mathematics", "physics"}
DB_PATTERN = r"zubrika_editorial_[a-z0-9_]{1,32}"


def require(condition, message):
    if not condition:
        raise ImportFailure(message)


def assert_disposable(db):
    name = os.getenv("DB_NAME", "")
    require(os.getenv("APP_ENV") == "local" and os.getenv("DB_HOST") in {"localhost", "127.0.0.1"}
            and re.fullmatch(DB_PATTERN, name), "requires APP_ENV=local and loopback zubrika_editorial_* database")
    require(db.scalar(text("SELECT current_database()")) == name, "database name mismatch")


def apply_batch(db, batch):
    require(batch["level"] == "basic" and batch["subject"] in SUBJECTS and batch["school_year"] == "2026/27",
            "expected basic 2026/27 draft for one of the five MVP subjects")
    grade, subject_code, strand = batch["grade"], batch["subject"], batch["strand"]
    require(not (subject_code == "physics" and grade < 7), "no standalone physics in this grade")
    source_url = "https://fgosreestr.edsoo.ru/educational-program/" + ("34" if grade >= 10 else "33")
    require(batch["source"]["url"] == source_url, "federal source does not match grade band")
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    subject = db.scalar(select(Subject).where(Subject.code == subject_code))
    require(subject is not None, "subject must already exist in the disposable database")
    curriculum_code = "ru-soo" if grade >= 10 else "ru-ooo"
    curriculum_version = "2026-08-19"
    curriculum = db.execute(select(Curriculum).where(Curriculum.code == curriculum_code,
                            Curriculum.version == curriculum_version)).scalar_one_or_none()
    require(curriculum is not None and curriculum.source_url == source_url
            and curriculum.status in ({"draft"} if grade >= 10 else {"draft", "active"}),
            "expected pinned curriculum in the disposable database; no curriculum change attempted")

    manifest = dict(schema_version=1, subject=subject_code, language="ru",
                    change_reason=f"Editorial draft: {batch['school_year']} {strand}")
    data = {filename: [] for filename in HEADERS}

    def add(filename, **row):
        data[filename].append(dict(_file=filename, _line=len(data[filename]) + 2, **row))

    topic_code = f"g{grade}-{subject_code}-editorial-{strand}"
    require(len(topic_code) <= 96, "reserved topic code too long")
    topic_title = batch.get("topic_title", batch["items"][0]["card"]["title"]).strip()
    desc = "Редакторский черновик"
    old_topic = db.execute(select(Topic).where(Topic.subject_id == subject.id,
                          Topic.code == topic_code).with_for_update()).scalar_one_or_none()
    if old_topic is None:
        add("topics.csv", code=topic_code, parent_code="", name=topic_title,
            description=desc, sort_order="0", status="draft")
    else:
        require((old_topic.status, old_topic.name, old_topic.parent_id, old_topic.description) ==
                ("draft", topic_title, None, desc), "reserved draft topic conflicts")

    source_id = "fop-editorial-" + sha256(source_url.encode()).hexdigest()
    source_title = "Федеральная образовательная программа"
    prior = db.execute(select(sources).where(sources.c.external_id == source_id)
                       .with_for_update()).mappings().one_or_none()
    if prior is None:
        add("sources.csv", external_id=source_id, title=source_title, author="", publisher="",
            url=source_url, publication_year="", source_type="official", license="")
    else:
        require((prior["url"], prior["title"], prior["source_type"]) ==
                (source_url, source_title, "official"), "reserved federal source conflicts")

    grade_link = dict(curriculum_code=curriculum_code, curriculum_version=curriculum_version, grade=str(grade))
    add("topic_grades.csv", topic_code=topic_code, **grade_link)
    sidecars = {}
    for item in batch["items"]:
        key, card, question = item["external_id"], item["card"], item["question"]
        title, definition = card["title"].strip(), card["definition"].strip()
        add("terms.csv", external_id=key, title=title, definition=definition, difficulty="2", status="draft")
        add("item_grades.csv", external_id=key, **grade_link)
        add("item_topics.csv", external_id=key, topic_code=topic_code)
        add("item_sources.csv", external_id=key, source_external_id=source_id,
            locator="; ".join(batch["source"]["sections"]))
        sidecars[key] = dict(card=dict(front=title, back=definition, explanation=""),
                            question=dict(prompt=question["prompt"].strip(),
                                          options=[opt.strip() for opt in question["options"]],
                                          correct_index=question["correct_index"],
                                          explanation=question["explanation"].strip()))
    return apply(db, manifest, data, draft_manual=sidecars)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batches", nargs="+", type=Path)
    parser.add_argument("--upsert-drafts", action="store_true", help="commit drafts, default rolls back")
    args = parser.parse_args(argv)
    try:
        # Refuse nonlocal targets before opening a database connection.
        require(os.getenv("APP_ENV") == "local" and os.getenv("DB_HOST") in {"localhost", "127.0.0.1"}
                and re.fullmatch(DB_PATTERN, os.getenv("DB_NAME", "")),
                "requires APP_ENV=local and loopback zubrika_editorial_* database")
        seen, batches = {}, []
        for path in args.batches:
            batch = read_batch(path)
            validate_batch(batch, str(path), seen)
            batches.append(batch)
        engine = make_engine()
        try:
            with Session(engine) as db:
                assert_disposable(db)
                counts = [apply_batch(db, batch) for batch in batches]
                db.commit() if args.upsert_drafts else db.rollback()
        finally:
            engine.dispose()
        print(json.dumps({"committed_drafts": args.upsert_drafts, "published": False, "counts": counts}))
        return 0
    except (ImportFailure, ValidationError, SQLAlchemyError) as exc:
        print(str(exc) if not isinstance(exc, SQLAlchemyError)
              else f"Database rejected draft import: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

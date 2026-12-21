"""Append explicitly approved federal content to an already active disposable local catalog."""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.content.import_csv import ImportFailure
from app.modules.content.knowledge import item_grades, item_sources, item_topics, items, manual, revisions, sources, types
from app.modules.content.models import Curriculum, Grade, Subject, Topic, TopicCurriculum
from app.modules.content.scope import ADVANCED_SCOPE, BASIC_SCOPE
from import_curriculum_editorial import DB_PATTERN, assert_disposable, require
from validate_curriculum_editorial import ValidationError, obj, string, unique_keys, validate_batch
from validate_fop_scope import SCOPE, related

VERSION = "2026-08-19"
YEAR = "2026/27"
DECISION = "approve-additive-publication"
FEDERAL_URL = "https://fgosreestr.edsoo.ru/educational-program/"
HEX_DIGEST = r"[a-f0-9]{64}"
SAFE_FILENAME = r"[a-z0-9]+(?:-[a-z0-9]+)*\.json"


@lru_cache(maxsize=1)
def tracks():
    _, index = read_exact_json(SCOPE / "numbered-sections.json")
    require(index["schema_version"] == 1 and index["school_year"] == YEAR, "unexpected federal source index")
    return {(r["subject"], r["grade"], r["level"]): r for r in index["tracks"]}


def package_topic_code(grade, subject, scope, filename):
    # A stable reservation per package lets later batches share a strand without editing an older topic.
    label = sha256(filename.encode()).hexdigest()[:16]
    return f"g{grade}-{subject}-approved-{scope}-{label}"



def read_exact_json(path):
    try:
        raw = path.read_bytes()
        return sha256(raw).hexdigest(), json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as error:
        raise ValidationError(f"{path}: {error}") from error


def national_scope(batch):
    subject, grade, scope = batch["subject"], batch["grade"], batch["level"]
    upper, advanced = grade >= 10, scope == ADVANCED_SCOPE
    require(scope in {BASIC_SCOPE, ADVANCED_SCOPE}, "only federal basic and advanced scopes are supported")
    require(batch["school_year"] == YEAR and not (grade < 7 and (subject == "physics" or advanced)),
            "wrong school year or non-applicable scope")
    track = tracks().get((subject, grade, scope))
    require(track is not None, "no federal program for this subject, grade and scope")
    number = "34" if upper else "33"
    require(batch["source"]["url"] in {FEDERAL_URL + number, f"https://fgosreestr.edsoo.ru/api/files/foop/{number}"},
            "requires confirmed federal source; local regional packages are not supported")
    for section in batch["source"]["sections"]:
        require(not any(related(section, local) or related(local, section) for local in track["regional"]),
                "local history needs separately confirmed regional sources")
        require(section in track["content"] or section in track["results"],
                f"source section {section} differs from the exact federal scope for {subject}, grade {grade}, {scope}")
    return "ru-soo" if upper else "ru-ooo"


def load_approval(approval_file, package_dir):
    digest, manifest = read_exact_json(approval_file)
    obj(manifest, ("schema_version", "decision", "content_scope", "review_reference", "files"), str(approval_file))
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == 1
            and manifest["decision"] == DECISION and manifest["content_scope"] == "federal-only",
            "invalid approval manifest")
    review_reference = string(manifest["review_reference"], "approval.review_reference", 200).strip()
    require(isinstance(manifest["files"], dict) and manifest["files"], "approval must name exact package files")
    seen, approved = {}, []
    for filename, expected in sorted(manifest["files"].items()):
        require(re.fullmatch(SAFE_FILENAME, filename) is not None and
                isinstance(expected, str) and re.fullmatch(HEX_DIGEST, expected) is not None,
                "invalid approved package filename or digest")
        path = package_dir / filename
        require(path.resolve().parent == package_dir.resolve(), "package path escapes approved directory")
        file_digest, batch = read_exact_json(path)
        require(file_digest == expected, f"approved package digest mismatch: {filename}")
        validate_batch(batch, filename, seen)
        national_scope(batch)
        approved.append((filename, file_digest, batch))
    return digest, review_reference, approved


def get_locked(db, table, **keys):
    return db.execute(select(table).filter_by(**keys).with_for_update()).mappings().one_or_none()


def require_fields(row, values, label):
    require(all(row[k] == v for k, v in values.items()), f"collision: {label}")


def exact_links(db, table, target_id, expected, label):
    keys = list(expected)
    found = db.execute(select(*(table.c[key] for key in keys)).where(table.c.knowledge_item_id == target_id)).all()
    require(len(found) == 1 and tuple(found[0]) == tuple(expected[k] for k in keys),
            f"collision: {label}")


def uuid_snapshot(mapping):
    return {k: str(v) if k.endswith("_id") and k != "grade_id" else v for k, v in mapping.items()}


def _publish(db, approved, digest, review_reference):
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    term_id = db.execute(select(types.c.id).where(types.c.code == "term")).scalar_one()
    inserted = unchanged = 0
    for filename, file_digest, batch in approved:
        curriculum_code = national_scope(batch)
        grade, scope = batch["grade"], batch["level"]
        curriculum = get_locked(db, Curriculum.__table__, code=curriculum_code, version=VERSION)
        url = FEDERAL_URL + ("34" if grade >= 10 else "33")
        require(curriculum is not None and curriculum["status"] == "active" and curriculum["source_url"] == url,
                f"required active curriculum not found: {curriculum_code} {VERSION}")
        subject = get_locked(db, Subject.__table__, code=batch["subject"])
        require(subject is not None and subject["status"] == "published",
                f"required published subject not found: {batch['subject']}")
        grade_row = get_locked(db, Grade.__table__, id=grade)
        require(grade_row is not None and grade_row["is_active"], f"inactive grade: {grade}")
        grade_scope = dict(curriculum_id=curriculum["id"], grade_id=grade, scope_code=scope)
        topic_key = package_topic_code(grade, batch["subject"], scope, filename)
        require(len(topic_key) <= 96, "reserved topic code too long")
        title = batch.get("topic_title", batch["items"][0]["card"]["title"]).strip()
        topic_data = dict(subject_id=subject["id"], code=topic_key, name=title,
                          parent_id=None, sort_order=0, status="published",
                          description=f"{'Базовый' if scope == BASIC_SCOPE else 'Углублённый'} курс, {YEAR}")
        topic = get_locked(db, Topic.__table__, subject_id=subject["id"], code=topic_key)
        if topic is None:
            topic_id = uuid4()
            db.execute(insert(Topic.__table__).values(id=topic_id, **topic_data))
            db.execute(insert(TopicCurriculum.__table__).values(topic_id=topic_id, **grade_scope))
        else:
            require_fields(topic, topic_data, f"topic {topic_key}")
            topic_id = topic["id"]
            links = db.execute(select(TopicCurriculum.curriculum_id, TopicCurriculum.grade_id, TopicCurriculum.scope_code)
                               .where(TopicCurriculum.topic_id == topic_id)).all()
            require(len(links) == 1 and tuple(links[0]) == tuple(grade_scope.values()),
                    f"collision: topic grade or scope {topic_key}")

        source_key = "fop-editorial-" + sha256(url.encode()).hexdigest()
        source_data = dict(external_id=source_key, title="Федеральная образовательная программа", url=url,
                           source_type="official", author=None, publisher=None, publication_year=None, license=None)
        source = get_locked(db, sources, external_id=source_key)
        if source is None:
            source_id = uuid4()
            db.execute(insert(sources).values(id=source_id, **source_data))
        else:
            require_fields(source, source_data, f"federal source {source_key}")
            source_id = source["id"]
        topic_link = dict(topic_id=topic_id, subject_id=subject["id"])
        source_link = dict(source_id=source_id, locator="; ".join(batch["source"]["sections"]))
        for item in batch["items"]:
            key, card, question = item["external_id"], item["card"], item["question"]
            data = dict(external_id=key, subject_id=subject["id"], type_id=term_id, attributes={},
                        title=card["title"].strip(), description=card["definition"].strip(),
                        language_code="ru", difficulty=2, status="published", quarantined=False)
            material = dict(card=dict(front=data["title"], back=data["description"], explanation=""),
                            question=dict(prompt=question["prompt"].strip(), options=[v.strip() for v in question["options"]],
                                          correct_index=question["correct_index"], explanation=question["explanation"].strip()))
            old = get_locked(db, items, external_id=key)
            if old:
                require_fields(old, data, f"item {key}")
                require(old["published_at"] is not None, f"collision: unpublished item {key}")
                iid = old["id"]
                exact_links(db, item_grades, iid, grade_scope, f"item grade or scope {key}")
                exact_links(db, item_topics, iid, topic_link, f"item topic {key}")
                exact_links(db, item_sources, iid, source_link, f"item source {key}")
                prior = get_locked(db, manual, knowledge_item_id=iid)
                require(prior is not None, f"collision: missing authored material {key}")
                require_fields(prior, {**material, "semantic_revision": old["semantic_revision"]},
                               f"authored material {key}")
                unchanged += 1
                continue
            iid = uuid4()
            db.execute(insert(items).values(id=iid, revision=1, semantic_revision=1, published_at=func.now(), **data))
            for table, link in ((item_grades, grade_scope), (item_topics, topic_link), (item_sources, source_link)):
                db.execute(insert(table).values(knowledge_item_id=iid, **link))
            db.execute(insert(manual).values(knowledge_item_id=iid, semantic_revision=1, **material))
            snap = uuid_snapshot(data)
            snap.update(links={name: [uuid_snapshot({"knowledge_item_id": iid, **link})] for name, link in
                               (("grades", grade_scope), ("topics", topic_link), ("sources", source_link))},
                        manual_card=material["card"], manual_question=material["question"],
                        approval=dict(manifest_sha256=digest, package_sha256=file_digest, filename=filename,
                                      review_reference=review_reference, federal_source=batch["source"]))
            db.execute(insert(revisions).values(id=uuid4(), knowledge_item_id=iid, revision=1, semantic_revision=1,
                       snapshot=snap, change_type="semantic", change_reason=f"Approved additive publication: {review_reference}"))
            inserted += 1
    return {"inserted_items": inserted, "unchanged_items": unchanged}


def publish_approved(db, approved, digest, review_reference):
    # Even a caller catching a collision cannot commit the earlier half of a batch.
    with db.begin_nested():
        return _publish(db, approved, digest, review_reference)


def main(argv=None, *, engine_factory=make_engine):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", required=True, type=Path, help="exact reviewed package manifest")
    parser.add_argument("--packages", required=True, type=Path, help="directory containing approved JSON files")
    parser.add_argument("--confirm", metavar="APPROVAL_SHA256", help="explicit commit; default is transactional dry-run")
    args = parser.parse_args(argv)
    try:
        # Never connect to a shared or production target, even for dry-run.
        require(os.getenv("APP_ENV") == "local" and os.getenv("DB_HOST") in {"localhost", "127.0.0.1"}
                and re.fullmatch(DB_PATTERN, os.getenv("DB_NAME", "")), "only a disposable local database is allowed")
        digest, review_reference, approved = load_approval(args.approval, args.packages)
        require(args.confirm is None or args.confirm == digest, "confirmation does not match approval SHA-256")
        engine = engine_factory()
        try:
            with Session(engine) as db:
                assert_disposable(db)
                counts = publish_approved(db, approved, digest, review_reference)
                db.commit() if args.confirm else db.rollback()
        finally:
            engine.dispose()
        print(json.dumps({**counts, "approval_sha256": digest, "committed": args.confirm is not None}))
        return 0
    except (ImportFailure, ValidationError, SQLAlchemyError) as error:
        print(str(error) if not isinstance(error, SQLAlchemyError)
              else f"Database rejected approved publication: {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

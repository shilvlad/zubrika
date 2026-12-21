"""Integration check on a fresh, migrated local zubrika_editorial_* database."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.content.knowledge import items, item_grades, manual, revisions
from app.modules.content.models import Curriculum, Subject
from import_curriculum_editorial import assert_disposable, main
from validate_curriculum_editorial import read_batch

ROOT = Path(__file__).resolve().parents[2]
PATHS = sorted((ROOT / "docs/content/federal-curriculum/editorial").glob("*.json"))


def check():
    batches = [read_batch(p) for p in PATHS]
    expected = {item["external_id"]: item["question"] for batch in batches for item in batch["items"]}
    original_args = [str(p) for p in PATHS]
    engine = make_engine()

    def snapshot():
        with Session(engine) as db:
            return dict(
                content=db.execute(select(items.c.external_id, items.c.id, items.c.status,
                                          items.c.revision, items.c.semantic_revision).order_by(items.c.external_id)).all(),
                questions=dict(db.execute(select(items.c.external_id, manual.c.question)
                                          .join(manual, items.c.id == manual.c.knowledge_item_id)).all()),
                revs=db.execute(select(revisions.c.knowledge_item_id, revisions.c.revision)
                                .order_by(revisions.c.knowledge_item_id, revisions.c.revision)).all(),
                grades=db.execute(select(items.c.external_id, Curriculum.code, item_grades.c.grade_id)
                                  .select_from(items.join(item_grades).join(Curriculum))
                                  .order_by(items.c.external_id)).all(),
                curricula=db.execute(select(Curriculum.code, Curriculum.status).order_by(Curriculum.code)).all(),
            )

    with Session(engine) as db, db.begin():
        assert_disposable(db)
        assert not db.scalar(select(Curriculum.id).limit(1)), "Smoke check requires a fresh DB"
        assert not db.scalar(select(items.c.id).limit(1)), "Smoke check requires a fresh DB"
        for code, name, order in [("history", "История", 10), ("mathematics", "Математика", 20),
                                  ("physics", "Физика", 30), ("geography", "География", 40),
                                  ("russian", "Русский язык", 50)]:
            if not db.scalar(select(Subject.id).where(Subject.code == code)):
                db.execute(insert(Subject).values(code=code, name=name, status="published", sort_order=order))
        for code, name, status, ref in [("ru-ooo", "Основное общее образование", "active", "33"),
                                        ("ru-soo", "Среднее общее образование", "draft", "34")]:
            db.execute(insert(Curriculum).values(code=code, name=name, status=status, version="2026-08-19",
                       source_url=f"https://fgosreestr.edsoo.ru/educational-program/{ref}"))
    fresh = snapshot()
    assert main(original_args) == 0 and snapshot() == fresh
    assert main(["--upsert-drafts", *original_args]) == 0
    imported = snapshot()
    assert imported["questions"] == expected
    assert len(imported["revs"]) == len(expected)
    assert all(status == "draft" and rev == sem == 1 for _, _, status, rev, sem in imported["content"])
    assert imported["curricula"] == fresh["curricula"]
    assert {key: (code, grade) for key, code, grade in imported["grades"]} == {
        item["external_id"]: ("ru-soo" if b["grade"] >= 10 else "ru-ooo", b["grade"])
        for b in batches for item in b["items"]
    }
    assert main(["--upsert-drafts", *original_args]) == 0 and snapshot() == imported

    # A conflict in the second file must roll back a valid question edit in the first.
    first, second = deepcopy(batches[:2])
    first["items"][0]["question"]["explanation"] += " Проверочное изменение."
    with Session(engine) as db, db.begin():
        db.execute(update(items).where(items.c.external_id == second["items"][0]["external_id"])
                   .values(status="published"))
    before_conflict = snapshot()
    with TemporaryDirectory() as tmp:
        files = [Path(tmp) / f"{i}.json" for i in range(2)]
        for file, batch in zip(files, [first, second]):
            file.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
        assert main(["--upsert-drafts", *map(str, files)]) == 1
        assert snapshot() == before_conflict
        assert main(["--upsert-drafts", str(files[0])]) == 0
        changed = snapshot()
        revised_id = next(item[1] for item in changed["content"]
                          if item[0] == first["items"][0]["external_id"])
        assert (revised_id, 2) in changed["revs"]
    with Session(engine) as db, db.begin():
        db.execute(update(items).where(items.c.external_id == second["items"][0]["external_id"])
                   .values(status="draft"))
    assert main(["--upsert-drafts", *original_args]) == 0
    engine.dispose()
    print(f"PostgreSQL import smoke passed: {len(batches)} drafts, {len(expected)} items.")


if __name__ == "__main__":
    check()

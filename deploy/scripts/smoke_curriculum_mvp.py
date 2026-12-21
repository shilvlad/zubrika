"""Exercise all supported grade/subject combinations over HTTP, only on a disposable DB."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.content.import_csv import apply, load_bundle
from app.modules.content.knowledge import items, item_grades
from app.modules.content.models import Curriculum, Topic
from app.modules.content.service import catalog_items
from app.modules.learning.models import progress
from import_curriculum_editorial import assert_disposable, main as import_drafts
from smoke_curriculum_editorial_db import PATHS, ROOT

ORIGIN = "http://127.0.0.1:18080"
SUBJECTS = ("history", "russian", "mathematics", "physics", "geography")
ANSWER = {i["question"]["prompt"]: i["question"]["options"][i["question"]["correct_index"]]
          for path in PATHS for i in json.loads(path.read_text(encoding="utf-8"))["items"]}


def seed_existing(engine):
    with TemporaryDirectory() as tmp:
        bundle_dir = Path(tmp) / "grade7"
        subprocess.run([sys.executable, str(ROOT / "deploy/scripts/assemble_grade7.py"), "--acceptance",
                        "--output", str(bundle_dir)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        with Session(engine) as db, db.begin():
            assert_disposable(db)
            lower = db.execute(select(Curriculum).where(Curriculum.code == "ru-ooo")).scalar_one()
            for grade in range(5, 10):
                for subject in SUBJECTS:
                    if grade < 7 and subject == "physics":
                        continue
                    path = bundle_dir if (subject, grade) == ("history", 7) else ROOT / "data" / subject / f"grade{grade}"
                    manifest, bundle = load_bundle(path)
                    bundle["curriculum.csv"] = []
                    for key in ("topics.csv", "events.csv", "terms.csv", "items.csv"):
                        for row in bundle[key]:
                            if row["status"] == "draft":
                                row["status"] = "published"
                    apply(db, manifest, bundle, True)
            assert lower.status == "active"


def exercise():
    engine = make_engine()
    seed_existing(engine)
    os.environ["AUTH_LOCAL_ORIGIN"] = ORIGIN
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "18080",
                               "--log-level", "warning"], cwd=Path(os.environ.get("MVP_RUNTIME_DIR", ROOT / "backend")))
    client = build_opener(HTTPCookieProcessor())

    def call(path, body=None, prefix="/api/v1"):
        data = json.dumps(body).encode() if body is not None else None
        with client.open(Request(ORIGIN + prefix + path, data=data,
                                 headers={"Origin": ORIGIN, "Content-Type": "application/json"}), timeout=12) as res:
            return json.load(res)

    def cards(subject, grade):
        return call("/learning/cards?" + urlencode({"subject": subject, "grade": grade, "kind": "all"}))

    def memory():
        with Session(engine) as db:
            return db.execute(select(progress)).mappings().one()

    try:
        for i in range(80):
            if server.poll() is not None:
                raise RuntimeError("Local API stopped during startup")
            try:
                call("/live", prefix="")
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Local API was not ready")
        credentials = {"email": "curriculum-mvp@example.com", "password": "Local-Smoke-User-2026"}
        token = call("/auth/register", credentials)["test_verification_token"]
        assert call("/auth/verify", {"token": token})["verified"]
        assert call("/auth/login", credentials)["authenticated"]
        card = cards("history", 7)[0]
        result = call("/learning/review", {
            **{key: card[key] for key in ("knowledge_item_id", "card_id", "direction", "semantic_revision", "version")},
            "request_id": str(uuid4()), "rating": 3, "subject": "history", "grade": 7,
        })
        assert result["version"] == 1
        grade7_before = {s: [x["external_id"] for x in catalog_items_for(engine, s, 7)] for s in SUBJECTS}
        before = dict(memory())
        assert not cards("history", 11), "Draft content or grade-band fallback leaked"
        with Session(engine) as db, db.begin():
            # Deliberately attach a senior item to a lower curriculum's grade 10.
            # It must not be visible under ru-soo even if linked to a senior topic.
            senior = db.execute(select(Curriculum).where(Curriculum.code == "ru-soo")).scalar_one()
            lower = db.execute(select(Curriculum).where(Curriculum.code == "ru-ooo")).scalar_one()
            assert senior.status == "draft"
            db.execute(update(item_grades).where(item_grades.c.curriculum_id == senior.id,
                       item_grades.c.knowledge_item_id == select(items.c.id)
                       .where(items.c.external_id == "g10-history-february-causes").scalar_subquery())
                       .values(curriculum_id=lower.id))
        # Replay repairs the missing correct link without editing previous records.
        assert import_drafts(["--upsert-drafts", *map(str, PATHS)]) == 0
        with Session(engine) as db, db.begin():
            senior = db.execute(select(Curriculum).where(Curriculum.code == "ru-soo")).scalar_one()
            assert senior.status == "draft"
            senior.status = "active"
            topic_ids = select(Topic.id).where(Topic.code.like("g10-%-editorial-%") |
                                               Topic.code.like("g11-%-editorial-%"))
            db.execute(update(Topic).where(Topic.id.in_(topic_ids)).values(status="published"))
            senior_items = select(item_grades.c.knowledge_item_id).where(item_grades.c.curriculum_id == senior.id)
            db.execute(update(items).where(items.c.id.in_(senior_items)).values(status="published"))
            db.execute(item_grades.delete().where(item_grades.c.curriculum_id == senior.id,
                       item_grades.c.knowledge_item_id == select(items.c.id)
                       .where(items.c.external_id == "g10-history-february-causes").scalar_subquery()))
        assert dict(memory()) == before
        assert {s: [x["external_id"] for x in catalog_items_for(engine, s, 7)] for s in SUBJECTS} == grade7_before
        assert "g10-history-february-causes" not in {x["external_id"] for x in catalog_items_for(engine, "history", 10)}
        coverage = Counter()
        for grade in range(5, 12):
            for subject in SUBJECTS:
                if grade < 7 and subject == "physics":
                    assert not cards(subject, grade)
                    continue
                params = {"subject": subject, "grade": grade}
                catalog = call("/catalog/topics?" + urlencode(params))
                assert catalog["curriculum"]["code"] == ("ru-soo" if grade >= 10 else "ru-ooo"), params
                assert catalog["topics"] and cards(subject, grade), params
                training = call("/assessment/start", {**params, "mode": "training", "kind": "all"})
                q = training["question"]
                idx = q["options"].index(ANSWER[q["prompt"]]) if grade >= 10 else 0
                state = call(f"/assessment/sessions/{training['id']}/answer",
                             {"question_id": q["id"], "selected_index": idx, "version": training["version"]})
                assert state["feedback"] and (grade < 10 or state["feedback"]["correct"]), params
                call(f"/assessment/sessions/{training['id']}/abandon", {})
                exam = call("/assessment/start", {**params, "mode": "exam", "kind": "all"})
                assert exam["total"] == 10, params
                seen = set()
                for _ in range(10):
                    q = exam["question"]
                    assert q["id"] not in seen and "correct_index" not in q
                    seen.add(q["id"])
                    idx = q["options"].index(ANSWER[q["prompt"]]) if grade >= 10 else 0
                    exam = call(f"/assessment/sessions/{exam['id']}/answer",
                                {"question_id": q["id"], "selected_index": idx, "version": exam["version"]})
                assert exam["status"] == "completed" and (grade < 10 or exam["correct"] == 10), params
                coverage[grade] += 1
        assert sum(coverage.values()) == 33 and dict(memory()) == before
        print("HTTP acceptance passed: 33 subject/grade pairs; grade 7 progress retained.")
    finally:
        server.terminate()
        server.wait(timeout=15)
        engine.dispose()


def catalog_items_for(engine, subject, grade):
    with Session(engine) as db:
        return catalog_items(db, subject, grade, None, None, 0)


if __name__ == "__main__":
    exercise()

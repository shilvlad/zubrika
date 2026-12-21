"""Exercise all supported grade/subject combinations over HTTP, only on a disposable DB."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.db import make_engine
from app.modules.content.import_csv import apply, load_bundle
from app.modules.content.knowledge import items, item_grades, item_sources, item_topics, sources, types
from app.modules.content.models import Curriculum, Subject, Topic, TopicCurriculum
from app.modules.content.service import catalog_items
from app.modules.learning.models import progress
from import_curriculum_editorial import assert_disposable
from publish_curriculum_mvp import main as publish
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
        original_args = list(map(str, PATHS))
        assert publish(original_args) == 0
        assert not cards("history", 11), "Dry run leaked through"
        assert publish(["--commit-dev-candidate", *original_args]) == 0
        assert publish(["--commit-dev-candidate", *original_args]) == 0
        with Session(engine) as db, db.begin():
            # A stray lower-curriculum grade-10 link must never qualify a senior topic.
            senior = db.execute(select(Curriculum).where(Curriculum.code == "ru-soo")).scalar_one()
            lower = db.execute(select(Curriculum).where(Curriculum.code == "ru-ooo")).scalar_one()
            db.execute(update(item_grades).where(item_grades.c.curriculum_id == senior.id,
                       item_grades.c.knowledge_item_id == select(items.c.id)
                       .where(items.c.external_id == "g10-history-february-causes").scalar_subquery())
                       .values(curriculum_id=lower.id))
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
        assert call("/catalog/scopes?subject=history&grade=10") == [{"code": "basic", "name": "Базовая программа"}]
        exercise_scopes(engine, call)
        assert dict(memory()) == before
        print("HTTP acceptance passed: 33 subject/grade pairs; grade 7 progress retained.")
    finally:
        server.terminate()
        server.wait(timeout=15)
        engine.dispose()



def exercise_scopes(engine, call):
    """Add synthetic rows only after legacy acceptance, in the disposable test DB."""
    grade = 10
    scopes = {"advanced": 10, "shared": 2, "region-test-east": 4, "region-test-west": 4}
    known = {}
    with Session(engine) as db, db.begin():
        assert_disposable(db)
        subject = db.scalar(select(Subject.id).where(Subject.code == "history"))
        curriculum = db.scalar(select(Curriculum.id).where(Curriculum.code == "ru-soo"))
        term = db.scalar(select(types.c.id).where(types.c.code == "term"))
        ref = uuid4()
        db.execute(insert(sources).values(id=ref, external_id="scope-smoke-ref", title="Fixture",
                                         source_type="reference"))
        for scope, count in scopes.items():
            tid = uuid4()
            code = "scope-smoke-" + scope
            db.add(Topic(id=tid, subject_id=subject, code=code, name=code, status="published"))
            db.flush()
            db.add(TopicCurriculum(topic_id=tid, curriculum_id=curriculum, grade_id=grade, scope_code=scope))
            known[scope] = set()
            for n in range(count):
                iid = uuid4()
                title = f"{code} {n}"
                known[scope].add(title)
                db.execute(insert(items).values(id=iid, external_id=f"{code}-{n}", subject_id=subject,
                           type_id=term, title=title, description=f"Fixture definition {title}", attributes={},
                           difficulty=1, language_code="ru", status="published", revision=1, semantic_revision=1))
                db.execute(insert(item_topics).values(knowledge_item_id=iid, topic_id=tid, subject_id=subject))
                db.execute(insert(item_sources).values(knowledge_item_id=iid, source_id=ref, locator="fixture"))
                db.execute(insert(item_grades).values(knowledge_item_id=iid, curriculum_id=curriculum,
                                                    grade_id=grade, scope_code=scope))
            if scope == "advanced":
                # A misplaced basic child must not disclose an explicitly advanced-only parent.
                child_id = uuid4()
                db.add(Topic(id=child_id, subject_id=subject, parent_id=tid, code="scope-smoke-misplaced",
                             name="Fixture", status="published"))
                db.flush()
                db.add(TopicCurriculum(topic_id=child_id, curriculum_id=curriculum, grade_id=grade))
    params = {"subject": "history", "grade": grade}

    def query(path, scope=None):
        return call(path + "?" + urlencode({**params, **({"scope": scope} if scope else {})}))

    def error(code, path, body=None):
        try:
            call(path, body)
        except HTTPError as exc:
            assert exc.code == code, (path, exc.code, exc.read())
        else:
            raise AssertionError(f"Expected HTTP {code} at {path}")

    assert {x["code"] for x in query("/catalog/scopes")} == {"basic", *scopes.keys()} - {"shared"}
    basic = query("/catalog/topics")
    assert {t["code"] for t in basic["topics"] if t["code"].startswith("scope-smoke-")} == {"scope-smoke-shared"}
    assert {x["title"] for x in query("/catalog/items", "advanced")} == known["advanced"] | known["shared"]
    assert {x["title"] for x in query("/catalog/items", "region-test-east")} == known["region-test-east"]
    assert {x["title"] for x in query("/catalog/items", "region-test-west")} == known["region-test-west"]
    assert {x["front"] for x in query("/learning/cards", "advanced")} == known["advanced"] | known["shared"]
    assert {x["front"] for x in query("/learning/cards", "region-test-east")} == known["region-test-east"]
    error(422, "/catalog/topics?subject=russian&grade=10&scope=advanced")
    error(422, "/catalog/topics?subject=history&grade=10&scope=shared")
    state = call("/assessment/start", {**params, "mode": "training", "kind": "term", "scope": "advanced",
                                     "topic": "scope-smoke-advanced"})
    assert state["scope"] == "advanced"
    assert set(state["question"]["options"]) <= known["advanced"] | known["shared"]
    error(409, "/assessment/start", {**params, "mode": "training", "kind": "term"})
    sid = state["id"]
    state = call(f"/assessment/sessions/{sid}/answer", {"question_id": state["question"]["id"],
                                                        "selected_index": 0, "version": state["version"]})
    state = call(f"/assessment/sessions/{sid}/next", {"version": state["version"]})
    assert state["scope"] == "advanced" and set(state["question"]["options"]) <= known["advanced"] | known["shared"]
    call(f"/assessment/sessions/{sid}/abandon", {})
    assert query("/assessment/statistics", "advanced")["modes"]["training"]["total"] == 1
    assert query("/assessment/statistics", "region-test-east")["modes"]["training"]["total"] == 0
    state = call("/assessment/start", {**params, "mode": "exam", "kind": "term", "scope": "advanced",
                                      "topic": "scope-smoke-advanced"})
    for _ in range(10):
        assert state["scope"] == "advanced" and set(state["question"]["options"]) <= known["advanced"] | known["shared"]
        state = call(f"/assessment/sessions/{state['id']}/answer", {"question_id": state["question"]["id"],
                     "selected_index": 0, "version": state["version"]})
    assert state["status"] == "completed"
    assert len(query("/assessment/statistics", "advanced")["exams"]) == 1
    assert len(query("/assessment/statistics", "region-test-east")["exams"]) == 0
    print("Scoped HTTP acceptance passed: separate catalog, cards, training, distractors, exam and history.")

def catalog_items_for(engine, subject, grade):
    with Session(engine) as db:
        return catalog_items(db, subject, grade, None, None, 0)


if __name__ == "__main__":
    exercise()

"""Verify the published physics catalogue and exam generation on a disposable DB."""
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.service import catalog_items, catalog_topics
from app.modules.assessment.generator import generate, normalized

engine = make_engine()
try:
    with Session(engine) as db:
        catalogue = catalog_topics(db, "physics", 7)
        topics = catalogue["topics"]
        assert len(topics) == 26, len(topics)
        all_rows = catalog_items(db, "physics", 7, None, None, 0, internal=True, catalog=catalogue)
        assert len(all_rows) == 272, len(all_rows)
        assert len({normalized(r["title"]) for r in all_rows}) == len(all_rows)
        assert len({normalized(r["description"]) for r in all_rows}) == len(all_rows)
        for topic in topics:
            rows = catalog_items(db, "physics", 7, topic["code"], None, 0, internal=True, catalog=catalogue)
            questions = generate(rows, rows, limit=10, kind="term")
            assert len(questions) == 10, (topic["code"], len(rows), len(questions))
            assert len({q["knowledge_item_id"] for q in questions}) == 10
            for q in questions:
                assert len(q["options"]) == len(set(map(normalized, q["options"]))) == 4
                assert q["options"][q["correct_index"]] == q["title"]
        db.rollback()
    print("Physics: 272 materials, 26 exam-ready topics, 10 unique questions per topic")
finally:
    engine.dispose()

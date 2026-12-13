"""Run only against a freshly migrated disposable PostgreSQL instance."""
from pathlib import Path
from copy import deepcopy
import sys
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.knowledge import items, revisions
from app.modules.assessment.generator import generate
from random import Random

manifest, data = load_bundle(Path(sys.argv[1]))
engine = make_engine()
with Session(engine) as db:
    assert db.scalar(select(func.count()).select_from(items)) == 0, "Requires empty content database"
    apply(db, manifest, data, True)
    db.rollback()
    assert db.scalar(select(func.count()).select_from(items)) == 0
    apply(db, manifest, data, True)
    db.commit()
    first = {r["external_id"]: (r["id"], r["revision"]) for r in db.execute(select(items)).mappings()}
    expected = sum(len(data[n]) for n in ("events.csv", "terms.csv", "items.csv"))
    assert len(first) == expected
    revision_count = db.scalar(select(func.count()).select_from(revisions))
    apply(db, manifest, data, True)
    db.commit()
    assert first == {r["external_id"]: (r["id"], r["revision"]) for r in db.execute(select(items)).mappings()}
    assert revision_count == db.scalar(select(func.count()).select_from(revisions))
    # Reproduce a live catalogue where the now-retired IDs already existed.
    archived = {r["external_id"] for n in ("events.csv", "terms.csv", "items.csv")
                for r in data[n] if r["status"] == "archived"}
    if archived:
        previously_published = deepcopy(data)
        for n in ("events.csv", "terms.csv", "items.csv"):
            for r in previously_published[n]:
                if r["external_id"] in archived:
                    r["status"] = "published"
        apply(db, manifest, previously_published, True)
        db.commit()
        before = {r["external_id"]: (r["id"], r["semantic_revision"]) for r in db.execute(select(items)).mappings()}
        apply(db, manifest, data, True)
        db.commit()
        after = {r["external_id"]: r for r in db.execute(select(items)).mappings()}
        assert before == {k: (v["id"], v["semantic_revision"]) for k, v in after.items()}
        assert {k for k, v in after.items() if v["status"] == "archived"} == archived
        from app.modules.content.service import catalog_items
        visible = {r["external_id"] for r in catalog_items(db, "history", 7, None, None, 0)}
        assert archived.isdisjoint(visible)
        assert visible == set(after) - archived
        print("Duplicate retirement preserves stable IDs and semantic revisions; archived items hidden")
    pool = []
    for name, typ in (("events.csv", "event"), ("terms.csv", "term"), ("items.csv", None)):
        for r in data[name]:
            if r["status"] != "published":
                continue
            attrs = {"year": int(r["year"])} if typ == "event" and r["year"] else {}
            pool.append(dict(id=first[r["external_id"]][0], external_id=r["external_id"], type=typ or r["type"],
                title=r["title"], description=r.get("definition", r.get("description")), attributes=attrs, semantic_revision=1))
    for topic in sorted({r["topic_code"] for r in data["item_topics.csv"]}):
        ids = {r["external_id"] for r in data["item_topics.csv"] if r["topic_code"] == topic}
        target = [r for r in pool if r["external_id"] in ids]
        qs = generate(target, pool, limit=10, rng=Random(42), kind="all")
        assert len({q["knowledge_item_id"] for q in qs}) == len(qs)
        assert all(len(set(q["options"])) == 4 and 0 <= q["correct_index"] < 4 for q in qs)
        print(topic, len(qs), "of 10 questions")
        # Shortages must be visible in logs; not all types support 10 questions.
    # Full chapters must support a ten-question exam; small paragraphs need not.
    for chapter in (r for r in data["topics.csv"] if r["parent_code"] in {"h7-russia", "h7-world"}):
        codes = {chapter["code"]}
        while True:
            expanded = codes | {r["code"] for r in data["topics.csv"] if r["parent_code"] in codes}
            if expanded == codes:
                break
            codes = expanded
        ids = {r["external_id"] for r in data["item_topics.csv"] if r["topic_code"] in codes}
        target = [r for r in pool if r["external_id"] in ids]
        for seed in range(10):
            qs = generate(target, target, limit=10, rng=Random(seed), kind="all")
            assert len(qs) == 10, f"{chapter['code']}: insufficient chapter questions (seed {seed})"
            assert len({q["knowledge_item_id"] for q in qs}) == 10
            assert all(len(set(q["options"])) == 4 and 0 <= q["correct_index"] < 4 for q in qs)
        print(chapter["code"], "10 of 10 questions across 10 seeds")
    print(f"Imported {expected} items; stable IDs and revisions on repeat import")
engine.dispose()

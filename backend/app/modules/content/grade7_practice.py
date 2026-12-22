"""Install reviewed practice options within the grade 7 publication transaction."""
import json

from sqlalchemy import select

from app.modules.content.knowledge import items, manual


def install_practice(db, directory, subject, rows):
    expected = {"mathematics": 521, "russian": 329}.get(subject)
    if expected is None:
        return
    options = json.loads((directory / "practice.json").read_text(encoding="utf-8"))
    prompts = {r["external_id"]: r for r in rows if "-ex-" in r["external_id"]}
    if len(prompts) != expected or set(options) != set(prompts):
        raise ValueError("Incomplete grade 7 practice package")
    query = select(
        items.c.id, items.c.external_id, items.c.semantic_revision,
        items.c.title, items.c.description, manual.c.knowledge_item_id,
        manual.c.question, manual.c.card, manual.c.semantic_revision.label("version"),
    ).outerjoin(manual, manual.c.knowledge_item_id == items.c.id).where(
        items.c.external_id.in_(list(prompts))
    )
    records = db.execute(query).mappings().all()
    if len(records) != expected:
        raise ValueError("Missing practice items")
    pending = []
    for row in records:
        key = row["external_id"]
        choices = options[key]
        if (not isinstance(choices, list) or len(choices) != 4
                or not all(isinstance(v, str) and v.strip() for v in choices)
                or len({v.strip().casefold() for v in choices}) != 4
                or row["title"] != prompts[key]["title"]
                or row["description"] != prompts[key]["definition"]
                or not row["description"].startswith(choices[0] + ". ")):
            raise ValueError(f"Invalid grade 7 practice item {key}")
        card = dict(front=row["title"], back=row["description"], explanation="")
        question = dict(prompt=row["title"], options=choices, correct_index=0,
                        explanation=row["description"])
        if row["knowledge_item_id"] is not None:
            if (row["version"] != row["semantic_revision"]
                    or row["question"] != question or row["card"] != card):
                raise ValueError(f"Manual material conflict for {key}")
            continue
        pending.append(dict(knowledge_item_id=row["id"], card=card, question=question,
                            semantic_revision=row["semantic_revision"]))
    if pending:
        db.execute(manual.insert(), pending)

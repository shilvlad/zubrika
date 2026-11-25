from random import Random
from app.modules.assessment.generator import generate, normalized


def test_exam_capacity_with_repeated_years_is_not_random():
    rows = [dict(id=str(i), type="event", title=f"Event {i}", description=f"Explanation {i}", attributes={"year":1600+i//2}, semantic_revision=1) for i in range(13)]
    for seed in range(200):
        questions = generate(rows, rows, limit=10, rng=Random(seed), kind="all")
        assert len(questions)==10, seed
        assert len({normalized(q["prompt"]) for q in questions})==10
        assert len({q["knowledge_item_id"] for q in questions})==10
        assert all(len(set(q["options"]))==4 for q in questions)

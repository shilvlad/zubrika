"""Pinned FSRS adapter, with deterministic scheduling and persisted configuration."""
import json
from fsrs import Scheduler,Card,Rating
VERSION="6.3.3"
scheduler=Scheduler(desired_retention=0.9,enable_fuzzing=False)

def review(state,rating,now):
    card=Card.from_json(json.dumps(state)) if state else Card(due=now)
    before=json.loads(card.to_json())
    updated,_=scheduler.review_card(card,Rating(rating),review_datetime=now)
    return before,json.loads(updated.to_json()),updated.due

def configuration():
    return json.loads(scheduler.to_json())

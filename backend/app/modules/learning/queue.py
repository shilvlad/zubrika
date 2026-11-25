"""Local-day queue policy; FSRS timestamps remain UTC."""
from datetime import UTC,datetime,time,timedelta
from zoneinfo import ZoneInfo

DEFAULT_LIMIT=20

def day_window(now,timezone):
    zone=ZoneInfo(timezone)
    local=now.astimezone(zone)
    start=datetime.combine(local.date(),time.min,zone).astimezone(UTC)
    end=datetime.combine(local.date()+timedelta(days=1),time.min,zone).astimezone(UTC)
    return start,end,local.date().isoformat()

def classify(state,semantic_revision,now,end,start=None):
    if state is None:
        return "new"
    if state["semantic_revision"]!=semantic_revision:
        return "changed"
    due=state["next_review_at"]
    if start is not None and due<start:
        return "overdue"
    if due<=now:
        return "due"
    if due<end:
        return "later_today"
    return "future"

def daily_selection(cards,reviewed,limit):
    # Due reviews and changed facts never blocked by the new-material quota.
    # Reviewed is distinct items today, globally across filters.
    remaining=max(0,limit-len(reviewed))
    result=[]
    for card in cards:
        if card["category"] in {"changed","error","overdue","due"}:
            result.append(card)
        elif card["category"]=="new" and remaining:
            result.append(card)
            remaining-=1
    return result

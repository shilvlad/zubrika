"""Generate four unambiguous options from published history event facts."""
from random import SystemRandom
from uuid import uuid4
RNG=SystemRandom()

def year_label(year):
    return f"{abs(year)} год"+(" до н. э." if year<0 else "")

def normalized(value):
    return " ".join(value.casefold().split())

def generate_dates(targets,pool,exclude=(),limit=10,rng=RNG):
    events=[r for r in pool if r["type"]=="event" and type(r["attributes"].get("year")) is int and r["attributes"]["year"]!=0]
    years=sorted({r["attributes"]["year"] for r in events})
    # Ambiguous duplicate titles with different years cannot be used as prompts/options.
    title_years={}
    for r in events:
        title_years.setdefault(normalized(r["title"]),set()).add(r["attributes"]["year"])
    usable=[r for r in events if len(title_years[normalized(r["title"])])==1]
    target_ids={r["id"] for r in targets}-set(exclude)
    candidates=[r for r in usable if r["id"] in target_ids]
    rng.shuffle(candidates)
    result=[]
    used_titles=set()
    for row in candidates:
        title=row["title"]
        key=normalized(title)
        if key in used_titles:
            continue
        year=row["attributes"]["year"]
        other_years=sorted((y for y in years if y!=year),key=lambda y:abs(y-year))
        alternatives={}
        for other in usable:
            if other["attributes"]["year"]!=year:
                alternatives.setdefault(normalized(other["title"]),other["title"])
        directions=[]
        if len(other_years)>=3:
            directions.append("event_to_year")
        if len(alternatives)>=3:
            directions.append("year_to_event")
        if not directions:
            continue
        direction=rng.choice(directions)
        if direction=="event_to_year":
            prompt="В каком году произошло событие: "+title+"?"
            correct=year_label(year)
            wrong=[year_label(y) for y in rng.sample(other_years[:8],3)]
        else:
            prompt="Какое из перечисленных событий произошло в "+year_label(year)+"?"
            correct=title
            wrong=rng.sample(list(alternatives.values()),3)
        options=[correct,*wrong]
        rng.shuffle(options)
        result.append(dict(id=str(uuid4()),knowledge_item_id=str(row["id"]),semantic_revision=row["semantic_revision"],
            direction=direction,prompt=prompt,options=options,correct_index=options.index(correct),
            explanation=row["description"],title=title))
        used_titles.add(key)
        if len(result)>=limit:
            break
    return result

def grade(correct):
    return 5 if correct>=9 else 4 if correct>=7 else 3 if correct>=5 else 2

def public_question(question):
    return {k:question[k] for k in ("id","direction","prompt","options")}

KNOWLEDGE_TYPES=("all","event","term","person","phenomenon","period","document","organization","cause_consequence","geography")

def matches_type(row,kind):
    return kind=="all" or row["type"]==kind

def generate(targets,pool,exclude=(),limit=10,rng=RNG,kind="event"):
    """Dates retain their established generator; other types use same-type published descriptions."""
    if kind=="event":
        return generate_dates(targets,pool,exclude,limit,rng)
    result=generate_dates(targets,pool,exclude,len(targets),rng) if kind=="all" else []
    candidates=[r for r in targets if r["type"]!="event" and matches_type(r,kind) and r["id"] not in set(exclude)]
    rng.shuffle(candidates)
    used=set()
    for row in candidates:
        typ=row["type"]
        title=normalized(row["title"])
        description=normalized(row["description"])
        if not title or not description or (typ,title) in used:
            continue
        # Exclude identical descriptions, titles and conflicting descriptions for a title.
        peers=[r for r in pool if r["type"]==typ]
        if len({normalized(r["description"]) for r in peers if normalized(r["title"])==title})!=1:
            continue
        if len({normalized(r["title"]) for r in peers if normalized(r["description"])==description})!=1:
            continue
        wrong={}
        for other in peers:
            ot,od=normalized(other["title"]),normalized(other["description"])
            if ot and od and ot!=title and od!=description:
                wrong.setdefault(ot,other["title"])
        if len(wrong)<3:
            continue
        options=[row["title"],*rng.sample(list(wrong.values()),3)]
        rng.shuffle(options)
        result.append(dict(id=str(uuid4()),knowledge_item_id=str(row["id"]),semantic_revision=row["semantic_revision"],
            direction="description_to_title",prompt="Какому понятию, объекту или личности соответствует описание? "+row["description"],
            options=options,correct_index=options.index(row["title"]),explanation=row["description"],title=row["title"]))
        used.add((typ,title))
    rng.shuffle(result)
    return result[:limit]

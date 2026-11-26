"""Generate four unambiguous options from published history event facts."""
from random import SystemRandom
from uuid import uuid4
RNG=SystemRandom()

def year_label(year):
    return f"{abs(year)} год"+(" до н. э." if year<0 else "")

def normalized(value):
    return " ".join(value.casefold().split())

def generate_dates(targets,pool,exclude=(),limit=10,rng=RNG):
    if limit<=0:return []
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
    peer_titles=[(r["attributes"]["year"],normalized(r["title"]),r["title"]) for r in usable]
    result=[]
    used_titles=set()
    used_prompts=set()
    for row in candidates:
        title=row["title"]
        key=normalized(title)
        if key in used_titles:
            continue
        year=row["attributes"]["year"]
        other_years=sorted((y for y in years if y!=year),key=lambda y:abs(y-year))
        alternatives={}
        for other_year,other_key,other_title in peer_titles:
            if other_year!=year:
                alternatives.setdefault(other_key,other_title)
        directions=[]
        if len(other_years)>=3 and normalized("В каком году произошло событие: "+title+"?") not in used_prompts:
            directions.append("event_to_year")
        if len(alternatives)>=3 and normalized("Какое из перечисленных событий произошло в "+year_label(year)+"?") not in used_prompts:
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
        used_prompts.add(normalized(prompt))
        if len(result)>=limit:
            break
    return result

def grade(correct,version="school-10-v1"):
    if version!="school-10-v1":raise ValueError("Unknown grading policy")
    return 5 if correct>=9 else 4 if correct>=7 else 3 if correct>=5 else 2

def public_question(question):
    return {k:question[k] for k in ("id","direction","prompt","options")}

KNOWLEDGE_TYPES=("all","event","term","person","phenomenon","period","document","organization","cause_consequence","geography")

def matches_type(row,kind):
    return kind=="all" or row["type"]==kind

def generate_auto(targets,pool,exclude=(),limit=10,rng=RNG,kind="event"):
    """Dates retain their established generator; other types use same-type published descriptions."""
    if limit<=0:return []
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

def generate(targets,pool,exclude=(),limit=10,rng=RNG,kind="event"):
    # A manual question replaces automatic generation for its knowledge item.
    if limit<=0:return []
    blocked=set(exclude)
    result=[]
    used=set()
    for row in targets:
        q=row.get("manual_question")
        if not q or row["id"] in blocked or not matches_type(row,kind):continue
        key=normalized(q["prompt"])
        if key in used:continue
        options=list(q["options"]);correct=options[q["correct_index"]];rng.shuffle(options)
        result.append(dict(id=str(uuid4()),knowledge_item_id=str(row["id"]),semantic_revision=row["semantic_revision"],direction="manual",prompt=q["prompt"],options=options,correct_index=options.index(correct),explanation=q["explanation"],title=row["title"]))
        used.add(key)
    auto_targets=[r for r in targets if not r.get("manual_question")]
    # Date generation already shuffles candidates; avoid constructing hundreds of unused questions.
    auto_limit=min(len(auto_targets),limit+len(result)) if kind=="event" else len(auto_targets)
    result.extend(generate_auto(auto_targets,pool,exclude,auto_limit,rng,kind))
    rng.shuffle(result)
    final=[];seen=set();prompts=set()
    for q in result:
        key=normalized(q["prompt"])
        if q["knowledge_item_id"] in seen or key in prompts:continue
        seen.add(q["knowledge_item_id"]);prompts.add(key);final.append(q)
        if len(final)>=limit:break
    return final
GRADE_VERSION="school-10-v1"

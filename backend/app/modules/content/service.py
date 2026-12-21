from sqlalchemy import and_, or_, select
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.modules.content.models import Subject, Grade, Curriculum, Topic, TopicCurriculum
from app.modules.content.scope import ADVANCED_SCOPE, BASIC_SCOPE, SHARED_SCOPE, audience_codes


def selected_audiences(subject, grade, scope):
    try:
        return audience_codes(subject, grade, scope)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def list_subjects(db: Session):
    return [{"code": s.code, "name": s.name, "description": s.description}
            for s in db.scalars(select(Subject).where(Subject.status == "published").order_by(Subject.sort_order, Subject.code))]


def list_grades(db: Session):
    return [{"id": g.id, "name": g.name} for g in db.scalars(
        select(Grade).where(Grade.is_active.is_(True)).order_by(Grade.id))]


def active_curriculum(db: Session, grade: int):
    if not 5 <= grade <= 11:
        return None
    senior = Curriculum.code == "ru-soo"
    return db.execute(select(Curriculum).where(Curriculum.status == "active",
                                             senior if grade >= 10 else ~senior)).scalar_one_or_none()


def active_grade_link(grade_column):
    return and_(Curriculum.status == "active",
                or_(and_(grade_column.between(5, 9), Curriculum.code != "ru-soo"),
                    and_(grade_column.between(10, 11), Curriculum.code == "ru-soo")))


def catalog_topics(db: Session, subject_code: str, grade: int, *, scope=BASIC_SCOPE):
    subject = db.scalar(select(Subject).where(Subject.code == subject_code, Subject.status == "published"))
    if not subject:
        return None
    allowed = selected_audiences(subject_code, grade, scope)
    curriculum = active_curriculum(db, grade)
    if not curriculum:
        return {"curriculum": None, "topics": []}
    rows = list(db.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.sort_order, Topic.code)))
    by_id = {t.id: t for t in rows}
    links = list(db.execute(select(TopicCurriculum.topic_id, TopicCurriculum.scope_code).where(
        TopicCurriculum.curriculum_id == curriculum.id, TopicCurriculum.grade_id == grade)))
    with_explicit_links = {topic_id for topic_id, _ in links}
    linked = {topic_id for topic_id, code in links if code in allowed}
    visible = set()
    for topic_id in linked.intersection(by_id):
        chain = set()
        current = by_id[topic_id]
        while current:
            if (current.status != "published" or current.id in chain
                    or (current.id in with_explicit_links and current.id not in linked)):
                break
            chain.add(current.id)
            if current.parent_id is None:
                visible.update(chain)
                break
            current = by_id.get(current.parent_id)
    return {"curriculum": {"code": curriculum.code, "version": curriculum.version, "name": curriculum.name},
            "topics": [{"id": str(t.id), "parent_id": str(t.parent_id) if t.parent_id else None,
                        "code": t.code, "name": t.name, "description": t.description,
                        "directly_linked": t.id in linked} for t in rows if t.id in visible]}


def catalog_items(db: Session, subject_code: str, grade: int, topic_code: str | None, limit: int | None, offset: int, internal=False, ids_only=False, catalog=None, learning_only=False, *, scope=BASIC_SCOPE, require_scope=False, item_id=None):
    from app.modules.content.knowledge import items, types, item_grades, item_topics, item_sources, manual
    if catalog is None:
        catalog = catalog_topics(db, subject_code, grade, scope=scope)
    if catalog is None:
        return None
    if not catalog["curriculum"]:
        return []
    allowed = selected_audiences(subject_code, grade, scope)
    if require_scope:
        allowed = (scope,)
    visible = catalog["topics"]
    if topic_code:
        root = next((t for t in visible if t["code"] == topic_code), None)
        if root is None:
            return []
        ids = {root["id"]}
        while True:
            more = {t["id"] for t in visible if t["parent_id"] in ids} - ids
            if not more:
                break
            ids.update(more)
    else:
        ids = {t["id"] for t in visible}
    if not ids:
        return []
    from uuid import UUID
    query = (select(items.c.external_id, items.c.title, items.c.description, items.c.attributes,
                    items.c.difficulty, types.c.code.label("type"))
        .join(types, items.c.type_id == types.c.id)
        .join(Subject, items.c.subject_id == Subject.id)
        .where(Subject.code == subject_code, items.c.status == "published",items.c.quarantined.is_(False),
               select(item_sources.c.source_id).where(item_sources.c.knowledge_item_id == items.c.id).exists(),
               select(item_topics.c.topic_id).where(item_topics.c.knowledge_item_id == items.c.id,
                   item_topics.c.topic_id.in_([UUID(i) for i in ids])).exists(),
               select(item_grades.c.grade_id).join(Curriculum, item_grades.c.curriculum_id == Curriculum.id)
                   .where(item_grades.c.knowledge_item_id == items.c.id, item_grades.c.grade_id == grade,
                          item_grades.c.scope_code.in_(allowed), Curriculum.status == "active",
                          Curriculum.code == catalog["curriculum"]["code"],
                          Curriculum.version == catalog["curriculum"]["version"]).exists())
        .order_by(items.c.title, items.c.external_id).limit(limit).offset(offset))
    if item_id is not None:
        query=query.where(items.c.id == item_id)
    if ids_only:
        return list(db.scalars(query.with_only_columns(items.c.id).order_by(None)))
    if internal:
        query=query.outerjoin(manual,(manual.c.knowledge_item_id==items.c.id)&(manual.c.semantic_revision==items.c.semantic_revision)).add_columns(items.c.id,items.c.semantic_revision,manual.c.card.label('manual_card'))
        if not learning_only:
            query=query.add_columns(manual.c.question.label('manual_question'))
    return [dict(r) for r in db.execute(query).mappings()]

def available_program_scopes(db: Session, subject_code: str, grade: int):
    """Advertise an optional scope only when it has its own visible published material."""
    from app.modules.content.knowledge import items, item_grades

    subject = db.scalar(select(Subject).where(Subject.code == subject_code, Subject.status == "published"))
    if subject is None:
        return None
    choices = [{"code": BASIC_SCOPE, "name": "Базовая программа"}]
    curriculum = active_curriculum(db, grade)
    if curriculum is None:
        return choices
    candidates = db.scalars(select(item_grades.c.scope_code).join(items,
        items.c.id == item_grades.c.knowledge_item_id).where(
            items.c.subject_id == subject.id, items.c.status == "published", items.c.quarantined.is_(False),
            item_grades.c.curriculum_id == curriculum.id, item_grades.c.grade_id == grade,
            item_grades.c.scope_code.not_in((BASIC_SCOPE, SHARED_SCOPE)))
        .distinct().order_by(item_grades.c.scope_code))
    for scope in list(candidates):
        try:
            audience_codes(subject_code, grade, scope)
        except ValueError:
            continue
        if catalog_items(db, subject_code, grade, None, 1, 0, ids_only=True, scope=scope, require_scope=True):
            name = "Углублённая программа" if scope == ADVANCED_SCOPE else f"Региональный курс ({scope[7:].upper()})"
            choices.append({"code": scope, "name": name})
    return choices

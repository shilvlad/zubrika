from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session
from app.modules.content.models import Subject, Grade, Curriculum, Topic, TopicCurriculum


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


def catalog_topics(db: Session, subject_code: str, grade: int):
    subject = db.scalar(select(Subject).where(Subject.code == subject_code, Subject.status == "published"))
    if not subject:
        return None
    curriculum = active_curriculum(db, grade)
    if not curriculum:
        return {"curriculum": None, "topics": []}
    rows = list(db.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.sort_order, Topic.code)))
    by_id = {t.id: t for t in rows}
    linked = set(db.scalars(select(TopicCurriculum.topic_id).where(
        TopicCurriculum.curriculum_id == curriculum.id, TopicCurriculum.grade_id == grade)))
    visible = set()
    for topic_id in linked.intersection(by_id):
        chain = set()
        current = by_id[topic_id]
        while current:
            if current.status != "published" or current.id in chain:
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


def catalog_items(db: Session, subject_code: str, grade: int, topic_code: str | None, limit: int | None, offset: int, internal=False, ids_only=False, catalog=None, learning_only=False):
    from app.modules.content.knowledge import items, types, item_grades, item_topics, item_sources, manual
    if catalog is None:
        catalog = catalog_topics(db, subject_code, grade)
    if catalog is None:
        return None
    if not catalog["curriculum"]:
        return []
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
                          Curriculum.status == "active", Curriculum.code == catalog["curriculum"]["code"],
                          Curriculum.version == catalog["curriculum"]["version"]).exists())
        .order_by(items.c.title, items.c.external_id).limit(limit).offset(offset))
    if ids_only:
        return list(db.scalars(query.with_only_columns(items.c.id).order_by(None)))
    if internal:
        query=query.outerjoin(manual,(manual.c.knowledge_item_id==items.c.id)&(manual.c.semantic_revision==items.c.semantic_revision)).add_columns(items.c.id,items.c.semantic_revision,manual.c.card.label('manual_card'))
        if not learning_only:
            query=query.add_columns(manual.c.question.label('manual_question'))
    return [dict(r) for r in db.execute(query).mappings()]

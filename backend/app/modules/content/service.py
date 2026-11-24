from sqlalchemy import select
from sqlalchemy.orm import Session
from app.modules.content.models import Subject, Grade, Curriculum, Topic, TopicCurriculum


def list_subjects(db: Session):
    return [{"code": s.code, "name": s.name, "description": s.description}
            for s in db.scalars(select(Subject).where(Subject.status == "published").order_by(Subject.sort_order, Subject.code))]


def list_grades(db: Session):
    return [{"id": g.id, "name": g.name} for g in db.scalars(
        select(Grade).where(Grade.is_active.is_(True)).order_by(Grade.id))]


def catalog_topics(db: Session, subject_code: str, grade: int):
    subject = db.scalar(select(Subject).where(Subject.code == subject_code, Subject.status == "published"))
    if not subject:
        return None
    curriculum = db.scalar(select(Curriculum).where(Curriculum.status == "active"))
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

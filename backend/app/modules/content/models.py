from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, SmallInteger, String, Text, UniqueConstraint, func, text, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base
from app.modules.content.scope import BASIC_SCOPE, SCOPE_CHECK_SQL, SCOPE_LENGTH


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (CheckConstraint("status IN ('draft','published','archived')", name="ck_subject_status"), {"schema": "content"})
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Grade(Base):
    __tablename__ = "grades"
    __table_args__ = (CheckConstraint("id BETWEEN 5 AND 11", name="ck_grade_range"), {"schema": "content"})
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Curriculum(Base):
    __tablename__ = "curricula"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_curriculum_code_version"),
        CheckConstraint("status IN ('draft','active','archived')", name="ck_curriculum_status"),
        Index("uq_curriculum_active_lower", "status", unique=True,
              postgresql_where=text("status = 'active' AND code <> 'ru-soo'")),
        Index("uq_curriculum_active_upper", "status", unique=True,
              postgresql_where=text("status = 'active' AND code = 'ru-soo'")),
        {"schema": "content"},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft")


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("subject_id", "code", name="uq_topic_subject_code"),
        UniqueConstraint("subject_id", "id", name="uq_topic_subject_id"),
        ForeignKeyConstraint(["subject_id", "parent_id"], ["content.topics.subject_id", "content.topics.id"], name="fk_topic_same_subject"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_topic_not_self"),
        CheckConstraint("status IN ('draft','published','archived')", name="ck_topic_status"),
        Index("ix_topic_parent", "subject_id", "parent_id"),
        {"schema": "content"},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(ForeignKey("content.subjects.id"))
    parent_id: Mapped[UUID | None] = mapped_column()
    code: Mapped[str] = mapped_column(String(96))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TopicCurriculum(Base):
    __tablename__ = "topic_curricula"
    __table_args__ = (
        CheckConstraint(SCOPE_CHECK_SQL, name="ck_topic_curricula_scope_code"),
        Index("ix_topic_curriculum_grade", "curriculum_id", "grade_id"),
        {"schema": "content"},
    )
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("content.topics.id", ondelete="CASCADE"), primary_key=True)
    curriculum_id: Mapped[UUID] = mapped_column(ForeignKey("content.curricula.id"), primary_key=True)
    grade_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("content.grades.id"), primary_key=True)
    scope_code: Mapped[str] = mapped_column(String(SCOPE_LENGTH), primary_key=True, server_default=BASIC_SCOPE)

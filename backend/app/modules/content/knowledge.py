"""Knowledge storage. Import service is the only write interface in MVP."""
from uuid import uuid4
from sqlalchemy import (Table, Column, Uuid, String, Text, SmallInteger, Integer, Boolean, false,
    DateTime, ForeignKey, ForeignKeyConstraint, UniqueConstraint, CheckConstraint, Index, func)
from sqlalchemy.dialects.postgresql import JSONB
from app.db import Base
from app.modules.content.scope import BASIC_SCOPE, SCOPE_CHECK_SQL, SCOPE_LENGTH

m = Base.metadata
schema = "content"

def table(name, *columns):
    return Table(name, m, *columns, schema=schema)

def id_col():
    return Column("id", Uuid, primary_key=True, default=uuid4)

def fk(name, target, pk=False):
    return Column(name, Uuid, ForeignKey("content."+target), primary_key=pk, nullable=False)

def stamp(name, nullable=False):
    return Column(name, DateTime(timezone=True), nullable=nullable,
                  server_default=None if nullable else func.now())

types = table("knowledge_types", id_col(), Column("code", String(48), nullable=False, unique=True),
              Column("name", String(100), nullable=False))
items = table("knowledge_items", id_col(), Column("external_id", String(128), nullable=False, unique=True),
    fk("subject_id","subjects.id"), fk("type_id","knowledge_types.id"),
    Column("title", String(240), nullable=False), Column("description", Text, nullable=False),
    Column("attributes", JSONB, nullable=False), Column("difficulty", SmallInteger, nullable=False),
    Column("language_code", String(12), nullable=False), Column("status", String(16), nullable=False),
    Column("quarantined",Boolean,nullable=False,server_default=false()),
    Column("revision", Integer, nullable=False), Column("semantic_revision", Integer, nullable=False),
    stamp("created_at"), stamp("updated_at"), stamp("published_at", True),
    UniqueConstraint("subject_id","id",name="uq_item_subject_id"),
    CheckConstraint("difficulty BETWEEN 1 AND 5",name="ck_item_difficulty"),
    CheckConstraint("status IN ('draft','published','archived')",name="ck_item_status"),
    CheckConstraint("revision >= semantic_revision AND semantic_revision >= 1",name="ck_item_revision"),
    CheckConstraint("jsonb_typeof(attributes) = 'object'",name="ck_item_attributes"),
    CheckConstraint("""NOT (attributes ? 'year') OR
      (jsonb_typeof(attributes->'year') = 'number' AND
       (attributes->>'year') ~ '^-?[1-9][0-9]*$')""",name="ck_item_year"))
Index("ix_items_subject_type_status",items.c.subject_id,items.c.type_id,items.c.status)
sources = table("sources", id_col(), Column("external_id", String(128), nullable=False, unique=True),
    Column("title", String(300), nullable=False), Column("author", Text), Column("publisher", Text),
    Column("url", Text), Column("publication_year", Integer), Column("source_type", String(48), nullable=False),
    Column("license", Text), stamp("accessed_at", True),
    CheckConstraint("url IS NULL OR url ~ '^https?://'",name="ck_source_url"))
item_topics = table("knowledge_item_topics",
    fk("knowledge_item_id","knowledge_items.id",True), fk("topic_id","topics.id",True),
    Column("subject_id", Uuid, nullable=False),
    ForeignKeyConstraint(["subject_id","knowledge_item_id"],["content.knowledge_items.subject_id","content.knowledge_items.id"],name="fk_item_topic_subject_item"),
    ForeignKeyConstraint(["subject_id","topic_id"],["content.topics.subject_id","content.topics.id"],name="fk_item_topic_subject_topic"))
Index("ix_item_topics_topic",item_topics.c.topic_id)
item_grades = table("knowledge_item_grades",fk("knowledge_item_id","knowledge_items.id",True),
    fk("curriculum_id","curricula.id",True),
    Column("grade_id",SmallInteger,ForeignKey("content.grades.id"),primary_key=True),
    Column("scope_code",String(SCOPE_LENGTH),primary_key=True,server_default=BASIC_SCOPE),
    CheckConstraint(SCOPE_CHECK_SQL,name="ck_item_grades_scope_code"))
Index("ix_item_grades_curriculum_grade",item_grades.c.curriculum_id,item_grades.c.grade_id)
item_sources = table("knowledge_item_sources",fk("knowledge_item_id","knowledge_items.id",True),
    fk("source_id","sources.id",True),Column("locator",Text,nullable=False))
revisions = table("knowledge_item_revisions",id_col(),fk("knowledge_item_id","knowledge_items.id"),
    Column("revision",Integer,nullable=False),Column("semantic_revision",Integer,nullable=False),
    Column("snapshot",JSONB,nullable=False),Column("change_type",String(24),nullable=False),
    Column("change_reason",Text,nullable=False),stamp("created_at"),
    UniqueConstraint("knowledge_item_id","revision",name="uq_knowledge_revision"))

TYPE_NAMES = {"event":"Событие","term":"Термин","person":"Личность","phenomenon":"Явление",
    "period":"Период","document":"Документ","organization":"Организация",
    "cause_consequence":"Причина и следствие","geography":"Географический объект"}

manual=table("manual_materials",Column("knowledge_item_id",Uuid,ForeignKey("content.knowledge_items.id",ondelete="CASCADE"),primary_key=True),Column("card",JSONB),Column("question",JSONB),Column("semantic_revision",Integer,nullable=False),stamp("updated_at"))

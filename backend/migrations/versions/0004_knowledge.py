"""Knowledge items, sources, links and immutable revision history."""
from uuid import UUID
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_knowledge"
down_revision = "0003_catalog"
branch_labels = None
depends_on = None

def id_col():
    return sa.Column("id",sa.Uuid(),primary_key=True)

def fk(name,target,pk=False):
    return sa.Column(name,sa.Uuid(),sa.ForeignKey("content."+target),primary_key=pk,nullable=False)

def stamp(name,nullable=False):
    return sa.Column(name,sa.DateTime(timezone=True),nullable=nullable,server_default=None if nullable else sa.func.now())

def upgrade():
    op.create_table("knowledge_types",id_col(),sa.Column("code",sa.String(48),nullable=False,unique=True),
        sa.Column("name",sa.String(100),nullable=False),schema="content")
    op.create_table("knowledge_items",id_col(),sa.Column("external_id",sa.String(128),nullable=False,unique=True),
        fk("subject_id","subjects.id"),fk("type_id","knowledge_types.id"),
        sa.Column("title",sa.String(240),nullable=False),sa.Column("description",sa.Text(),nullable=False),
        sa.Column("attributes",JSONB(),nullable=False),sa.Column("difficulty",sa.SmallInteger(),nullable=False),
        sa.Column("language_code",sa.String(12),nullable=False),sa.Column("status",sa.String(16),nullable=False),
        sa.Column("revision",sa.Integer(),nullable=False),sa.Column("semantic_revision",sa.Integer(),nullable=False),
        stamp("created_at"),stamp("updated_at"),stamp("published_at",True),
        sa.UniqueConstraint("subject_id","id",name="uq_item_subject_id"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5",name="ck_item_difficulty"),
        sa.CheckConstraint("status IN ('draft','published','archived')",name="ck_item_status"),
        sa.CheckConstraint("revision >= semantic_revision AND semantic_revision >= 1",name="ck_item_revision"),
        sa.CheckConstraint("jsonb_typeof(attributes) = 'object'",name="ck_item_attributes"),
        sa.CheckConstraint("""NOT (attributes ? 'year') OR
          (jsonb_typeof(attributes->'year') = 'number' AND
           (attributes->>'year') ~ '^-?[1-9][0-9]*$')""",name="ck_item_year"),schema="content")
    op.create_index("ix_items_subject_type_status","knowledge_items",["subject_id","type_id","status"],schema="content")
    op.create_table("sources",id_col(),sa.Column("external_id",sa.String(128),nullable=False,unique=True),
        sa.Column("title",sa.String(300),nullable=False),sa.Column("author",sa.Text()),sa.Column("publisher",sa.Text()),
        sa.Column("url",sa.Text()),sa.Column("publication_year",sa.Integer()),sa.Column("source_type",sa.String(48),nullable=False),
        sa.Column("license",sa.Text()),stamp("accessed_at",True),
        sa.CheckConstraint("url IS NULL OR url ~ '^https?://'",name="ck_source_url"),schema="content")
    op.create_table("knowledge_item_topics",fk("knowledge_item_id","knowledge_items.id",True),
        fk("topic_id","topics.id",True),sa.Column("subject_id",sa.Uuid(),nullable=False),
        sa.ForeignKeyConstraint(["subject_id","knowledge_item_id"],["content.knowledge_items.subject_id","content.knowledge_items.id"],name="fk_item_topic_subject_item"),
        sa.ForeignKeyConstraint(["subject_id","topic_id"],["content.topics.subject_id","content.topics.id"],name="fk_item_topic_subject_topic"),schema="content")
    op.create_index("ix_item_topics_topic","knowledge_item_topics",["topic_id"],schema="content")
    op.create_table("knowledge_item_grades",fk("knowledge_item_id","knowledge_items.id",True),
        fk("curriculum_id","curricula.id",True),sa.Column("grade_id",sa.SmallInteger(),sa.ForeignKey("content.grades.id"),primary_key=True),schema="content")
    op.create_index("ix_item_grades_curriculum_grade","knowledge_item_grades",["curriculum_id","grade_id"],schema="content")
    op.create_table("knowledge_item_sources",fk("knowledge_item_id","knowledge_items.id",True),
        fk("source_id","sources.id",True),sa.Column("locator",sa.Text(),nullable=False),schema="content")
    op.create_table("knowledge_item_revisions",id_col(),fk("knowledge_item_id","knowledge_items.id"),
        sa.Column("revision",sa.Integer(),nullable=False),sa.Column("semantic_revision",sa.Integer(),nullable=False),
        sa.Column("snapshot",JSONB(),nullable=False),sa.Column("change_type",sa.String(24),nullable=False),
        sa.Column("change_reason",sa.Text(),nullable=False),stamp("created_at"),
        sa.UniqueConstraint("knowledge_item_id","revision",name="uq_knowledge_revision"),schema="content")
    t=sa.table("knowledge_types",sa.column("id",sa.Uuid()),sa.column("code",sa.String()),sa.column("name",sa.String()),schema="content")
    names=[("event","Событие"),("term","Термин"),("person","Личность"),("phenomenon","Явление"),("period","Период"),
           ("document","Документ"),("organization","Организация"),("cause_consequence","Причина и следствие"),("geography","Географический объект")]
    op.bulk_insert(t,[{"id":UUID(int=0x40008000000000000000+i),"code":c,"name":n} for i,(c,n) in enumerate(names,1)])

def downgrade():
    raise RuntimeError("Destructive downgrade is disabled; use a verified database restore")

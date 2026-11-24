"""Create catalog reference tables; seed only structural reference data."""

from uuid import UUID
from alembic import op
import sqlalchemy as sa

revision = "0003_catalog"
down_revision = "0002_identity_users"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("subjects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), unique=True, nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('draft','published','archived')", name="ck_subject_status"), schema="content")
    op.create_table("grades",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("id BETWEEN 5 AND 11", name="ck_grade_range"), schema="content")
    op.create_table("curricula",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.UniqueConstraint("code", "version", name="uq_curriculum_code_version"),
        sa.CheckConstraint("status IN ('draft','active','archived')", name="ck_curriculum_status"), schema="content")
    op.create_index("uq_curriculum_single_active", "curricula", ["status"], unique=True, postgresql_where=sa.text("status = 'active'"), schema="content")
    op.create_table("topics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("subject_id", sa.Uuid(), sa.ForeignKey("content.subjects.id"), nullable=False),
        sa.Column("parent_id", sa.Uuid()),
        sa.Column("code", sa.String(96), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("subject_id", "code", name="uq_topic_subject_code"),
        sa.UniqueConstraint("subject_id", "id", name="uq_topic_subject_id"),
        sa.ForeignKeyConstraint(["subject_id", "parent_id"], ["content.topics.subject_id", "content.topics.id"], name="fk_topic_same_subject"),
        sa.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_topic_not_self"),
        sa.CheckConstraint("status IN ('draft','published','archived')", name="ck_topic_status"), schema="content")
    op.create_index("ix_topic_parent", "topics", ["subject_id", "parent_id"], schema="content")
    op.create_table("topic_curricula",
        sa.Column("topic_id", sa.Uuid(), sa.ForeignKey("content.topics.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("curriculum_id", sa.Uuid(), sa.ForeignKey("content.curricula.id"), primary_key=True),
        sa.Column("grade_id", sa.SmallInteger(), sa.ForeignKey("content.grades.id"), primary_key=True), schema="content")
    op.create_index("ix_topic_curriculum_grade", "topic_curricula", ["curriculum_id", "grade_id"], schema="content")
    # Serialize parent-changing writes; enforce acyclicity, including multi-row INSERT/UPDATE.
    op.execute("""
    CREATE FUNCTION content.check_topic_cycles() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF EXISTS (
        WITH RECURSIVE ancestry(id, parent_id, path, cycle) AS (
          SELECT t.id, t.parent_id, ARRAY[t.id], false FROM content.topics t
          UNION ALL
          SELECT p.id, p.parent_id, a.path || p.id, p.id = ANY(a.path)
          FROM ancestry a JOIN content.topics p ON p.id = a.parent_id
          WHERE NOT a.cycle
        ) SELECT 1 FROM ancestry WHERE cycle
      ) THEN RAISE EXCEPTION 'Topic hierarchy cycle' USING ERRCODE = '23514'; END IF;
      RETURN NULL;
    END $$;
    """)
    op.execute("""
    CREATE FUNCTION content.lock_topic_writes() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Topic writes require read committed isolation';
      END IF;
      PERFORM pg_advisory_xact_lock(73501, 1);
      RETURN NULL;
    END $$;
    """)
    op.execute("CREATE TRIGGER topic_write_lock BEFORE INSERT OR UPDATE OR DELETE ON content.topics FOR EACH STATEMENT EXECUTE FUNCTION content.lock_topic_writes()")
    op.execute("CREATE TRIGGER topic_cycle_check AFTER INSERT OR UPDATE ON content.topics FOR EACH STATEMENT EXECUTE FUNCTION content.check_topic_cycles()")
    grades = sa.table("grades", sa.column("id", sa.SmallInteger()), sa.column("name", sa.String()), sa.column("is_active", sa.Boolean()), schema="content")
    op.bulk_insert(grades, [{"id": n, "name": f"{n} класс", "is_active": True} for n in range(5, 12)])
    subjects = sa.table("subjects", sa.column("id", sa.Uuid()), sa.column("code", sa.String()), sa.column("name", sa.String()), sa.column("description", sa.Text()), sa.column("status", sa.String()), sa.column("sort_order", sa.Integer()), schema="content")
    op.bulk_insert(subjects, [{"id": UUID("00000000-0000-4000-8000-000000000701"), "code": "history", "name": "История", "description": "История России и всеобщая история", "status": "published", "sort_order": 10}])


def downgrade():
    raise RuntimeError("Destructive downgrade is disabled; use a verified database restore")

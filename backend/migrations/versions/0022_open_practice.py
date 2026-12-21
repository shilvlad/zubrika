"""Append-only reviewed practice catalog. No draft or learner data is seeded."""
from alembic import op
from sqlalchemy import (CheckConstraint, Column, DateTime, ForeignKey, Integer, SmallInteger,
                        String, Text, Uuid, func)
from sqlalchemy.dialects.postgresql import JSONB

revision = "0022_open_practice"
down_revision = "0021_curriculum_scopes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "open_practice_revisions",
        Column("external_id", String(128), primary_key=True),
        Column("version", Integer(), primary_key=True),
        Column("subject_id", Uuid(), ForeignKey("content.subjects.id"), nullable=False),
        Column("grade_id", SmallInteger(), ForeignKey("content.grades.id"), nullable=False),
        Column("curriculum_id", Uuid(), ForeignKey("content.curricula.id"), nullable=False),
        Column("scope_code", String(64), nullable=False),
        Column("state", String(16), nullable=False),
        Column("kind", String(16), nullable=False),
        Column("verification", String(20), nullable=False),
        Column("prompt", Text(), nullable=False),
        Column("rubric", JSONB(), nullable=False),
        Column("source_url", Text(), nullable=False),
        Column("source_section", String(64), nullable=False),
        Column("review_ref", String(200), nullable=False),
        Column("decision_by", Uuid(), ForeignKey("identity.accounts.id", ondelete="SET NULL")),
        Column("decided_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        CheckConstraint("version >= 1", name="ck_open_practice_version"),
        CheckConstraint("scope_code IN ('basic', 'advanced')", name="ck_open_practice_scope"),
        CheckConstraint("state IN ('approved', 'withdrawn')", name="ck_open_practice_state"),
        CheckConstraint("kind IN ('written', 'proof', 'map', 'field', 'lab', 'oral')", name="ck_open_practice_kind"),
        CheckConstraint("verification IN ('rubric', 'teacher-observation') AND "
                        "(kind NOT IN ('field', 'lab', 'oral') OR verification = 'teacher-observation')",
                        name="ck_open_practice_verification"),
        CheckConstraint("jsonb_typeof(rubric) = 'array'", name="ck_open_practice_rubric"),
        schema="content",
    )
    op.create_index("ix_open_practice_scope", "open_practice_revisions",
                    ["subject_id", "grade_id", "curriculum_id", "scope_code"], schema="content")


def downgrade():
    # Allow rolling back the empty feature, but never silently discard review history.
    op.execute("LOCK TABLE content.open_practice_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM content.open_practice_revisions LIMIT 1) THEN
                RAISE EXCEPTION 'Cannot remove open practice with existing review history';
            END IF;
        END $$""")
    op.drop_table("open_practice_revisions", schema="content")

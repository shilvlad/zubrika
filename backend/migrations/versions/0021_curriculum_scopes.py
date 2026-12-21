"""Distinguish audiences on grade links without changing catalog or progress IDs."""
from alembic import op
from sqlalchemy import Column, String

revision = "0021_curriculum_scopes"
down_revision = "0020_curriculum_bands"
branch_labels = None
depends_on = None

LINK_TABLES = (
    ("topic_curricula", "topic_id", "ck_topic_curricula_scope_code"),
    ("knowledge_item_grades", "knowledge_item_id", "ck_item_grades_scope_code"),
)
SCOPE_CHECK = (
    "scope_code IN ('basic', 'advanced', 'shared') "
    "OR scope_code ~ '^region-[a-z0-9]+(-[a-z0-9]+)*$'"
)


def upgrade():
    for table, entity, check in LINK_TABLES:
        # The constant default marks existing links as basic without rewriting IDs.
        op.add_column(table, Column("scope_code", String(64), nullable=False, server_default="basic"),
                      schema="content")
        op.create_check_constraint(check, table, SCOPE_CHECK, schema="content")
        pk = f"{table}_pkey"
        op.drop_constraint(pk, table, type_="primary", schema="content")
        op.create_primary_key(pk, table, [entity, "curriculum_id", "grade_id", "scope_code"], schema="content")


def downgrade():
    # Check before changing either table. Refuse to drop non-basic audience data.
    op.execute("LOCK TABLE content.topic_curricula, content.knowledge_item_grades IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM content.topic_curricula WHERE scope_code <> 'basic')
        OR EXISTS (SELECT 1 FROM content.knowledge_item_grades WHERE scope_code <> 'basic') THEN
            RAISE EXCEPTION 'Cannot downgrade curriculum scopes while non-basic grade links exist';
        END IF;
    END
    $$""")
    for table, entity, check in reversed(LINK_TABLES):
        pk = f"{table}_pkey"
        op.drop_constraint(pk, table, type_="primary", schema="content")
        op.drop_constraint(check, table, type_="check", schema="content")
        op.drop_column(table, "scope_code", schema="content")
        op.create_primary_key(pk, table, [entity, "curriculum_id", "grade_id"], schema="content")

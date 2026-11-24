"""Create domain schemas; no user data or business tables yet."""

from alembic import op
import sqlalchemy as sa

revision = "0001_domain_schemas"
down_revision = None
branch_labels = None
depends_on = None

SCHEMAS = ("identity", "users", "content", "learning", "assessment", "analytics", "management")


def upgrade():
    for schema in SCHEMAS:
        op.execute(sa.schema.CreateSchema(schema))


def downgrade():
    # No CASCADE: fail safely if a schema contains objects.
    for schema in reversed(SCHEMAS):
        op.execute(sa.schema.DropSchema(schema))

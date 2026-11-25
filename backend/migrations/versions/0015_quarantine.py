"""Temporary exclusion of disputed official material."""
from alembic import op
import sqlalchemy as sa
revision="0015_quarantine"
down_revision="0014_personal_rounds"
branch_labels=None
depends_on=None
def upgrade():
    op.add_column("knowledge_items",sa.Column("quarantined",sa.Boolean(),nullable=False,server_default=sa.false()),schema="content")
def downgrade():
    op.drop_column("knowledge_items","quarantined",schema="content")

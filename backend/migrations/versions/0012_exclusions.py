"""Personal exclusions of official learning materials."""
from alembic import op
import sqlalchemy as sa
revision="0012_exclusions"
down_revision="0011_rbac"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("settings",sa.Column("honor_exclusions",sa.Boolean(),nullable=False,server_default=sa.false()),schema="users")
    op.create_table("excluded_items",sa.Column("account_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),sa.Column("knowledge_item_id",sa.Uuid(),sa.ForeignKey("content.knowledge_items.id",ondelete="CASCADE"),primary_key=True),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),schema="users")

def downgrade():
    op.drop_table("excluded_items",schema="users")
    op.drop_column("settings","honor_exclusions",schema="users")

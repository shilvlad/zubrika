"""Manual official learning material, collections and preparation plans."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0016_manual_materials"
down_revision="0015_quarantine"
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("manual_materials",sa.Column("knowledge_item_id",sa.Uuid(),sa.ForeignKey("content.knowledge_items.id",ondelete="CASCADE"),primary_key=True),sa.Column("card",JSONB),sa.Column("question",JSONB),sa.Column("semantic_revision",sa.Integer(),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),schema="content")
    op.create_table("collections",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("owner_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),sa.Column("name",sa.String(120),nullable=False),sa.Column("item_ids",JSONB,nullable=False),schema="users")
    op.create_table("preparation_plans",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("owner_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),sa.Column("name",sa.String(120),nullable=False),sa.Column("subject",sa.String(64),nullable=False),sa.Column("grade",sa.SmallInteger(),nullable=False),sa.Column("topics",JSONB,nullable=False),sa.Column("exam_date",sa.Date(),nullable=False),schema="users")
def downgrade():
    op.drop_table("preparation_plans",schema="users")
    op.drop_table("collections",schema="users")
    op.drop_table("manual_materials",schema="content")

"""Personal favorites and daily review lookup."""
from alembic import op
import sqlalchemy as sa
revision="0007_favorites"
down_revision="0006_learning"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("favorites",
        sa.Column("user_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("knowledge_item_id",sa.Uuid(),sa.ForeignKey("content.knowledge_items.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        schema="learning")
    op.create_index("ix_review_user_time","review_history",["user_id","reviewed_at"],schema="learning")

def downgrade():
    op.drop_index("ix_review_user_time",table_name="review_history",schema="learning")
    op.drop_table("favorites",schema="learning")

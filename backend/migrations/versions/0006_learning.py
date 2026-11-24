"""Learning state and review history."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0006_learning"
down_revision="0005_admin_import"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("user_knowledge_progress",
        sa.Column("user_id",sa.Uuid(),primary_key=True),
        sa.Column("knowledge_item_id",sa.Uuid(),primary_key=True),
        sa.Column("semantic_revision",sa.Integer(),nullable=False),
        sa.Column("version",sa.Integer(),nullable=False),
        sa.Column("scheduler_state",JSONB(),nullable=False),
        sa.Column("scheduler_version",sa.String(32),nullable=False),
        sa.Column("next_review_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),
        schema="learning")
    op.create_index("ix_learning_due","user_knowledge_progress",["user_id","next_review_at"],schema="learning")
    op.create_table("review_history",
        sa.Column("user_id",sa.Uuid(),primary_key=True),
        sa.Column("request_id",sa.Uuid(),primary_key=True),
        sa.Column("knowledge_item_id",sa.Uuid(),nullable=False),
        sa.Column("card_id",sa.Uuid(),nullable=False),
        sa.Column("semantic_revision",sa.Integer(),nullable=False),
        sa.Column("rating",sa.SmallInteger(),nullable=False),
        sa.Column("reviewed_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("scheduler_version",sa.String(32),nullable=False),
        sa.Column("scheduler_config",JSONB(),nullable=False),
        sa.Column("state_before",JSONB(),nullable=False),
        sa.Column("state_after",JSONB(),nullable=False),
        sa.Column("card_snapshot",JSONB(),nullable=False),
        sa.Column("result",JSONB(),nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 4",name="ck_review_rating"),schema="learning")
    op.create_index("ix_review_item","review_history",["user_id","knowledge_item_id","reviewed_at"],schema="learning")

def downgrade():
    raise RuntimeError("Use verified database restore")

"""Assessment sessions and immutable answer history."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0008_assessment"
down_revision="0007_favorites"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("sessions",sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("user_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),
        sa.Column("mode",sa.String(16),nullable=False),sa.Column("status",sa.String(16),nullable=False),
        sa.Column("subject",sa.String(64),nullable=False),sa.Column("grade",sa.SmallInteger,nullable=False),
        sa.Column("topic",sa.String(96)),sa.Column("questions",JSONB(),nullable=False),
        sa.Column("answers",JSONB(),nullable=False),sa.Column("version",sa.Integer(),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("finished_at",sa.DateTime(timezone=True)),sa.Column("score",sa.SmallInteger),
        sa.CheckConstraint("mode IN ('training','exam')",name="ck_assessment_mode"),
        sa.CheckConstraint("status IN ('active','completed','abandoned')",name="ck_assessment_status"),
        sa.CheckConstraint("grade BETWEEN 5 AND 11",name="ck_assessment_grade"),schema="assessment")
    op.create_index("uq_assessment_active","sessions",["user_id","mode"],unique=True,postgresql_where=sa.text("status='active'"),schema="assessment")
    op.create_index("ix_assessment_user_time","sessions",["user_id","created_at"],schema="assessment")
    op.create_table("attempts",sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("session_id",sa.Uuid(),sa.ForeignKey("assessment.sessions.id",ondelete="CASCADE"),nullable=False),
        sa.Column("user_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),
        sa.Column("knowledge_item_id",sa.Uuid(),sa.ForeignKey("content.knowledge_items.id"),nullable=False),
        sa.Column("semantic_revision",sa.Integer(),nullable=False),sa.Column("mode",sa.String(16),nullable=False),
        sa.Column("subject",sa.String(64),nullable=False),sa.Column("grade",sa.SmallInteger,nullable=False),
        sa.Column("topic",sa.String(96)),sa.Column("question",JSONB(),nullable=False),
        sa.Column("selected_index",sa.SmallInteger(),nullable=False),sa.Column("correct",sa.Boolean(),nullable=False),
        sa.Column("answered_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("selected_index BETWEEN 0 AND 3",name="ck_attempt_selected"),schema="assessment")
    op.create_index("ix_attempt_user_item_time","attempts",["user_id","knowledge_item_id","answered_at"],schema="assessment")
    op.create_index("ix_attempt_user_time","attempts",["user_id","answered_at"],schema="assessment")

def downgrade():
    raise RuntimeError("Use verified database restore")

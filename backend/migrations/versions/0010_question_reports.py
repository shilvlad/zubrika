"""Store question quality reports linked to immutable answer attempts."""
from alembic import op
import sqlalchemy as sa
revision="0010_question_reports"
down_revision="0009_card_rating"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("question_reports",
        sa.Column("attempt_id",sa.Uuid(),sa.ForeignKey("assessment.attempts.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("reason",sa.String(32),nullable=False),
        sa.Column("comment",sa.Text(),nullable=False),
        sa.Column("status",sa.String(16),nullable=False,server_default="open"),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("resolved_at",sa.DateTime(timezone=True)),
        sa.Column("resolved_by",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="SET NULL")),
        sa.Column("resolution",sa.Text()),
        sa.CheckConstraint("reason IN ('wrong_answer','ambiguous','other')",name="ck_question_report_reason"),
        sa.CheckConstraint("status IN ('open','resolved','rejected')",name="ck_question_report_status"),
        sa.CheckConstraint("length(comment)<=1000",name="ck_question_report_comment"),schema="assessment")
    op.create_index("ix_question_reports_status_time","question_reports",["status","created_at"],schema="assessment")

def downgrade():
    op.drop_table("question_reports",schema="assessment")

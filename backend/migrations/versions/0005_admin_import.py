"""Admin roles and import journal."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0005_admin_import"
down_revision="0004_knowledge"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("account_roles",sa.Column("account_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("role",sa.String(32),primary_key=True),sa.CheckConstraint("role = 'admin'",name="ck_admin_role"),schema="identity")
    op.create_table("import_jobs",sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("initiated_by",sa.Uuid(),nullable=False),sa.Column("file_checksum",sa.String(64),nullable=False),
        sa.Column("import_mode",sa.String(16),nullable=False),sa.Column("allow_publish",sa.Boolean(),nullable=False),
        sa.Column("status",sa.String(16),nullable=False),sa.Column("counts",JSONB(),nullable=False),
        sa.Column("error",sa.Text()),sa.Column("preview_id",sa.Uuid()),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('success','failed')",name="ck_import_status"),
        sa.CheckConstraint("import_mode IN ('dry-run','upsert')",name="ck_import_mode"),schema="management")
    op.create_index("ix_import_jobs_created","import_jobs",["created_at"],schema="management")
    op.create_index("uq_import_preview","import_jobs",["preview_id"],unique=True,postgresql_where=sa.text("import_mode='upsert' AND status='success'"),schema="management")

def downgrade():
    raise RuntimeError("Use verified database restore")

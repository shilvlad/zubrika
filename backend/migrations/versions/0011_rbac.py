"""Configurable role definitions and audit."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0011_rbac"
down_revision="0010_question_reports"
branch_labels=None
depends_on=None

def upgrade():
    t=op.create_table("role_definitions",sa.Column("code",sa.String(32),primary_key=True),
        sa.Column("name",sa.String(100),nullable=False),sa.Column("permissions",JSONB,nullable=False),
        sa.Column("system",sa.Boolean(),nullable=False),schema="identity")
    op.bulk_insert(t,[
        {"code":"admin","name":"Администратор","permissions":[],"system":True},
        {"code":"moderator","name":"Модератор","permissions":["content.import","content.publish","reports.view","reports.resolve"],"system":True}])
    op.drop_constraint("ck_admin_role","account_roles",schema="identity",type_="check")
    op.create_foreign_key("fk_account_role_definition","account_roles","role_definitions",["role"],["code"],source_schema="identity",referent_schema="identity")
    op.create_table("role_audit",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("actor_id",sa.Uuid()),
        sa.Column("action",sa.String(64),nullable=False),sa.Column("target",sa.String(254),nullable=False),
        sa.Column("details",JSONB,nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),schema="identity")
    op.create_index("ix_role_audit_time","role_audit",["created_at"],schema="identity")

def downgrade():
    op.execute("DELETE FROM identity.account_roles WHERE role <> 'admin'")
    op.drop_constraint("fk_account_role_definition","account_roles",schema="identity",type_="foreignkey")
    op.create_check_constraint("ck_admin_role","account_roles","role = 'admin'",schema="identity")
    op.drop_table("role_audit",schema="identity")
    op.drop_table("role_definitions",schema="identity")

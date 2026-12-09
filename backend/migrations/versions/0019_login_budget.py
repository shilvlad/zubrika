"""Bound failed password attempts per existing account."""
from alembic import op
import sqlalchemy as sa

revision = "0019_login_budget"
down_revision = "0018_oauth_enrollment"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("accounts", sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0"), schema="identity")
    op.add_column("accounts", sa.Column("login_window_at", sa.DateTime(timezone=True)), schema="identity")
    op.create_check_constraint("ck_accounts_failed_logins", "accounts", "failed_logins BETWEEN 0 AND 10", schema="identity")

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; use verified restore")

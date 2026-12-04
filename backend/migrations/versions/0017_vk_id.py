"""Add external identity bindings and short-lived OAuth attempts."""
from alembic import op
import sqlalchemy as sa
revision = "0017_vk_id"
down_revision = "0016_manual_materials"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("external_identities",
        sa.Column("provider", sa.String(24), primary_key=True),
        sa.Column("subject", sa.String(128), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity.accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("provider", "account_id", name="uq_external_account"), schema="identity")
    op.create_table("oauth_attempts",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("verifier", sa.String(128), nullable=False),
        sa.Column("session_hash", sa.String(64)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False), schema="identity")
    op.create_index("ix_identity_oauth_attempts_expires_at", "oauth_attempts", ["expires_at"], schema="identity")

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; use verified restore")

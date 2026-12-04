"""Short-lived verified provider identity for registration without email."""
from alembic import op
import sqlalchemy as sa

revision = "0018_oauth_enrollment"
down_revision = "0017_vk_id"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("oauth_enrollments",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("subject", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        schema="identity")
    op.create_index("ix_identity_oauth_enrollments_expires_at", "oauth_enrollments", ["expires_at"], schema="identity")

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; use verified restore")

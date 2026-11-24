"""Initial identity and user profile storage."""

from alembic import op
import sqlalchemy as sa

revision = "0002_identity_users"
down_revision = "0001_domain_schemas"
branch_labels = None
depends_on = None


def timestamp(name, nullable=False, default=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable,
                     server_default=sa.func.now() if default else None)


def upgrade():
    op.create_table("accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), unique=True),
        timestamp("email_verified_at", True),
        sa.Column("status", sa.String(16), nullable=False),
        timestamp("created_at", default=True), timestamp("updated_at", default=True),
        timestamp("last_login_at", True), timestamp("deleted_at", True),
        sa.CheckConstraint("status IN ('pending','active','blocked','deleted')", name="ck_accounts_status"),
        schema="identity")
    op.create_table("password_credentials",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity.accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        timestamp("password_changed_at", default=True), schema="identity")
    op.create_table("sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity.accounts.id", ondelete="CASCADE"), nullable=False),
        timestamp("created_at", default=True), timestamp("expires_at"), timestamp("revoked_at", True), schema="identity")
    op.create_table("one_time_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity.accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        timestamp("expires_at"), timestamp("used_at", True),
        sa.CheckConstraint("purpose IN ('verify_email','reset_password')", name="ck_token_purpose"), schema="identity")
    for table in ("sessions", "one_time_tokens"):
        for column in ("account_id", "expires_at"):
            op.create_index(f"ix_identity_{table}_{column}", table, [column], schema="identity")
    op.create_table("profiles",
        sa.Column("account_id", sa.Uuid(), primary_key=True),
        sa.Column("display_name", sa.String(60), nullable=False),
        sa.Column("current_grade", sa.SmallInteger(), nullable=False),
        timestamp("created_at", default=True), timestamp("updated_at", default=True),
        sa.CheckConstraint("current_grade BETWEEN 5 AND 11", name="ck_profile_grade"), schema="users")
    op.create_table("settings",
        sa.Column("account_id", sa.Uuid(), primary_key=True),
        sa.Column("locale", sa.String(12), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("theme", sa.String(8), nullable=False),
        sa.Column("daily_review_limit", sa.SmallInteger()),
        timestamp("updated_at", default=True),
        sa.CheckConstraint("theme IN ('light','dark','system')", name="ck_settings_theme"), schema="users")


def downgrade():
    raise RuntimeError("Destructive downgrade is disabled; use a verified database restore")

"""Allow separate active curricula for lower and upper secondary grades."""
from alembic import op
from sqlalchemy import text

revision = "0020_curriculum_bands"
down_revision = "0019_account_erasure"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("uq_curriculum_single_active", table_name="curricula", schema="content")
    for band, condition in (("lower", "code <> 'ru-soo'"), ("upper", "code = 'ru-soo'")):
        op.create_index(f"uq_curriculum_active_{band}", "curricula", ["status"], unique=True,
                        schema="content", postgresql_where=text(f"status = 'active' AND {condition}"))


def downgrade():
    # If both bands are active, this fails transactionally. Select the sole active
    # curriculum explicitly before downgrading, rather than hiding one implicitly.
    op.create_index("uq_curriculum_single_active", "curricula", ["status"], unique=True,
                    schema="content", postgresql_where=text("status = 'active'"))
    for band in ("lower", "upper"):
        op.drop_index(f"uq_curriculum_active_{band}", table_name="curricula", schema="content")

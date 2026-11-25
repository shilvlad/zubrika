"""Persist personal preference for flashcard self-rating."""
from alembic import op
import sqlalchemy as sa

revision = "0009_card_rating"
down_revision = "0008_assessment"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("settings", sa.Column("require_card_rating", sa.Boolean(), nullable=False, server_default=sa.true()), schema="users")

def downgrade():
    op.drop_column("settings", "require_card_rating", schema="users")

"""Personal assessment snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0014_personal_rounds"
down_revision="0013_personal_decks"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("personal_rounds",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("owner_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),sa.Column("deck_id",sa.Uuid(),sa.ForeignKey("users.personal_decks.id",ondelete="CASCADE"),nullable=False),sa.Column("mode",sa.String(16),nullable=False),sa.Column("status",sa.String(16),nullable=False),sa.Column("questions",JSONB,nullable=False),sa.Column("answers",JSONB,nullable=False),sa.Column("version",sa.Integer(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),schema="users")
    op.create_index("ix_personal_rounds_owner","personal_rounds",["owner_id","deck_id","created_at"],schema="users")
    op.create_index("uq_personal_round_active","personal_rounds",["owner_id","deck_id","mode"],unique=True,postgresql_where=sa.text("status='active'"),schema="users")
def downgrade():
    op.drop_table("personal_rounds",schema="users")

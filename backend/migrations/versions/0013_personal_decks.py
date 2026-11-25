"""Private decks and moderated snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="0013_personal_decks"
down_revision="0012_exclusions"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("personal_decks",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("owner_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),sa.Column("name",sa.String(120),nullable=False),sa.Column("subject",sa.String(120),nullable=False),sa.Column("grade",sa.SmallInteger(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),schema="users")
    op.create_index("ix_personal_deck_owner","personal_decks",["owner_id"],schema="users")
    op.create_table("personal_cards",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("deck_id",sa.Uuid(),sa.ForeignKey("users.personal_decks.id",ondelete="CASCADE"),nullable=False),sa.Column("front",sa.Text(),nullable=False),sa.Column("back",sa.Text(),nullable=False),sa.Column("explanation",sa.Text(),nullable=False),sa.Column("revision",sa.Integer(),nullable=False),sa.Column("options",JSONB,nullable=False),schema="users")
    op.create_index("ix_personal_card_deck","personal_cards",["deck_id"],schema="users")
    op.create_table("shared_decks",sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("deck_id",sa.Uuid(),sa.ForeignKey("users.personal_decks.id",ondelete="CASCADE"),unique=True,nullable=False),sa.Column("snapshot",JSONB,nullable=False),sa.Column("status",sa.String(16),nullable=False),sa.Column("revision",sa.Integer(),nullable=False),sa.Column("note",sa.Text(),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),schema="users")
    op.create_table("shared_deck_likes",sa.Column("shared_id",sa.Uuid(),sa.ForeignKey("users.shared_decks.id",ondelete="CASCADE"),primary_key=True),sa.Column("account_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),schema="users")
    op.create_table("shared_deck_flags",sa.Column("shared_id",sa.Uuid(),sa.ForeignKey("users.shared_decks.id",ondelete="CASCADE"),primary_key=True),sa.Column("account_id",sa.Uuid(),sa.ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),sa.Column("comment",sa.String(500),nullable=False),schema="users")
    op.execute("""UPDATE identity.role_definitions SET permissions=permissions || '["community.moderate"]'::jsonb WHERE code='moderator' AND NOT permissions ? 'community.moderate'""")

def downgrade():
    op.execute("UPDATE identity.role_definitions SET permissions=permissions - 'community.moderate'")
    for name in ("shared_deck_flags","shared_deck_likes","shared_decks","personal_cards","personal_decks"):
        op.drop_table(name,schema="users")

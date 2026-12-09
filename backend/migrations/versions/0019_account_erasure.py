"""Add erasure tokens and enforce ownership of legacy learning/profile rows."""
from alembic import op
revision = "0019_account_erasure"
down_revision = "0018_oauth_enrollment"
branch_labels = None
depends_on = None

def upgrade():
    op.drop_constraint("ck_token_purpose", "one_time_tokens", schema="identity", type_="check")
    op.create_check_constraint("ck_token_purpose", "one_time_tokens", "purpose IN ('verify_email','reset_password','delete_account')", schema="identity")
    for schema, table, column in [("users","profiles","account_id"),("users","settings","account_id"),
                                  ("learning","user_knowledge_progress","user_id"),("learning","review_history","user_id")]:
        op.create_foreign_key("fk_"+table+"_account_erasure", table, "accounts", [column], ["id"],
                              source_schema=schema, referent_schema="identity", ondelete="CASCADE")

def downgrade():
    op.execute("DELETE FROM identity.one_time_tokens WHERE purpose='delete_account'")
    op.drop_constraint("ck_token_purpose", "one_time_tokens", schema="identity", type_="check")
    op.create_check_constraint("ck_token_purpose", "one_time_tokens", "purpose IN ('verify_email','reset_password')", schema="identity")
    for schema, table in [("users","profiles"),("users","settings"),("learning","user_knowledge_progress"),("learning","review_history")]:
        op.drop_constraint("fk_"+table+"_account_erasure", table, schema=schema, type_="foreignkey")

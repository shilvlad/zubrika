"""Run inside backend container; assert initial migration and domain schemas exist."""
from sqlalchemy import text
from app.db import make_engine
from app.main import expected_schema_revision

expected = {"identity", "users", "content", "learning", "assessment", "analytics", "management"}
engine = make_engine()
with engine.connect() as conn:
    revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    schemas = set(conn.execute(text("SELECT schema_name FROM information_schema.schemata")).scalars())
    assert revision == expected_schema_revision(), revision
    assert expected <= schemas, expected - schemas
    print(f"Schema verified: {revision}; {len(expected)} domains")
engine.dispose()

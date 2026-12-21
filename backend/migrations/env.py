from alembic import context
from sqlalchemy import create_engine, pool
from app.db import Base, database_url

from app.modules.identity import models as identity_models
from app.modules.users import models as user_models

from app.modules.content import models as content_models

from app.modules.content import knowledge
from app.modules.content import open_practice

from app.modules.identity import roles
from app.modules.management import import_web
from app.modules.learning import models as learning_models
from app.modules.assessment import models as assessment_models
from app.modules.users import decks as personal_decks
from app.modules.users import study_tools
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(database_url(), poolclass=pool.NullPool, connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_schemas=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

import os
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def database_url() -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("DB_USER", "zubrika"),
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("DB_HOST", "db"),
        port=5432,
        database=os.getenv("DB_NAME", "zubrika"),
    )


def make_engine():
    engine = create_engine(database_url(), pool_pre_ping=True, hide_parameters=True, pool_timeout=5, connect_args={"connect_timeout": 3, "options": "-c lock_timeout=5000 -c statement_timeout=30000 -c idle_in_transaction_session_timeout=60000"})
    from app.perf import attach
    attach(engine)
    return engine


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)

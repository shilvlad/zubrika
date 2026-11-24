import logging
import os

from functools import lru_cache
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.db import make_engine
from fastapi import FastAPI
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
app = FastAPI(title="Zubrika", docs_url=None, redoc_url=None, openapi_url=None)


@lru_cache(maxsize=1)
def get_engine():
    return make_engine()


def check_database() -> bool:
    try:
        with get_engine().connect() as conn:
            return conn.execute(text("SELECT 1")).scalar_one() == 1
    except (SQLAlchemyError, KeyError):
        logger.warning("Database health check failed")
        return False


def schema_revision() -> str | None:
    try:
        with get_engine().connect() as conn:
            return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    except (SQLAlchemyError, KeyError):
        return None


@app.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health")
@app.get("/api/v1/health")
def health() -> JSONResponse:
    database_ok = check_database()
    revision = schema_revision() if database_ok else None
    ok = database_ok and revision == "0001_domain_schemas"
    return JSONResponse(
        status_code=200 if ok else 503,
        content={
            "status": "ok" if ok else "degraded",
            "database": "ok" if database_ok else "unavailable",
            "schema_revision": revision,
            "environment": os.getenv("APP_ENV", "dev"),
            "version": os.getenv("APP_VERSION", "local"),
        },
        headers={"Cache-Control": "no-store"},
    )

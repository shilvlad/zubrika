import logging
import os

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
app = FastAPI(title="Zubrika", docs_url=None, redoc_url=None, openapi_url=None)


def check_database() -> bool:
    try:
        with psycopg.connect(
            host=os.getenv("DB_HOST", "db"),
            port=5432,
            dbname=os.getenv("DB_NAME", "zubrika"),
            user=os.getenv("DB_USER", "zubrika"),
            password=os.environ["POSTGRES_PASSWORD"],
            connect_timeout=3,
        ) as conn:
            return conn.execute("SELECT 1").fetchone() == (1,)
    except (psycopg.Error, KeyError):
        logger.warning("Database health check failed")
        return False


@app.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health")
@app.get("/api/v1/health")
def health() -> JSONResponse:
    ok = check_database()
    return JSONResponse(
        status_code=200 if ok else 503,
        content={
            "status": "ok" if ok else "degraded",
            "database": "ok" if ok else "unavailable",
            "environment": os.getenv("APP_ENV", "dev"),
            "version": os.getenv("APP_VERSION", "local"),
        },
        headers={"Cache-Control": "no-store"},
    )

import logging
import os

from functools import lru_cache
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.db import make_engine
from fastapi import FastAPI
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
from app.modules.identity.api import router as identity_router

app = FastAPI(title="Zubrika", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(identity_router)
from app.modules.identity.erasure import router as erasure_router
app.include_router(erasure_router)
from app.modules.identity.erasure_ledger import LedgerUnavailable
from app.modules.identity.erasure import replay_erasures

@app.exception_handler(LedgerUnavailable)
async def ledger_unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail":"Identity temporarily unavailable"}, headers={"Cache-Control":"no-store"})

@app.on_event("startup")
def reconcile_deletion_ledger():
    if os.getenv("APP_ENV") == "prod":
        from app.modules.identity.api import session_factory
        with session_factory()() as db:
            replay_erasures(db)
            db.commit()

from app.modules.identity.vk import router as vk_router
app.include_router(vk_router)
from app import perf
from time import perf_counter

@app.middleware("http")
async def local_profile(request,call_next):
    if not perf.enabled() or request.url.path not in {"/api/v1/learning/cards","/api/v1/assessment/statistics","/api/v1/assessment/start"}:
        return await call_next(request)
    metrics={}
    token=perf.current.set(metrics)
    start=perf_counter()
    try:
        response=await call_next(request)
        metrics["app"]=(perf_counter()-start)*1000
        response.headers["X-Zubrika-Perf"]=",".join(f"{k}={v:.3f}" for k,v in sorted(metrics.items()))
        return response
    finally:
        perf.current.reset(token)
from app.modules.identity.security import PasswordBusy

@app.exception_handler(PasswordBusy)
async def password_busy(request, exc):
    return JSONResponse(status_code=503, content={"detail":"Authentication temporarily busy"}, headers={"Cache-Control":"no-store", "Retry-After":"2"})
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

@app.exception_handler(RequestValidationError)
async def redact_auth_validation(request, exc):
    if request.url.path.startswith("/api/v1/auth/"):
        return JSONResponse(status_code=422, content={"detail":"Invalid authentication input"}, headers={"Cache-Control":"no-store"})
    if request.url.path.startswith("/api/"):
        # Pydantic error input and context can contain private text or credentials.
        return JSONResponse(status_code=422, content={"detail":"Invalid request input"}, headers={"Cache-Control":"no-store"})
    return await request_validation_exception_handler(request, exc)

@app.middleware("http")
async def private_api_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

from app.modules.content.api import router as catalog_router
app.include_router(catalog_router)
from app.modules.content.open_practice import catalog_router as open_practice_router, editor_router as practice_editor_router
app.include_router(open_practice_router)
app.include_router(practice_editor_router)
from app.modules.management.import_web import router as admin_router
app.include_router(admin_router)
from app.modules.management.monitoring import router as monitoring_router
app.include_router(monitoring_router)
from app.modules.learning.api import router as learning_router
app.include_router(learning_router)
from app.modules.assessment.api import router as assessment_router
app.include_router(assessment_router)
from app.modules.assessment.reports import router as reports_router
app.include_router(reports_router)
from app.modules.identity.rbac_api import router as rbac_router
app.include_router(rbac_router)
from app.modules.users.exclusions import router as exclusions_router
app.include_router(exclusions_router)
from app.modules.users.decks import router as decks_router
app.include_router(decks_router)
from app.modules.content.editor import router as editor_router
app.include_router(editor_router)
from app.modules.users.study_tools import router as study_tools_router
app.include_router(study_tools_router)

from fastapi import Depends, Request, Response
from app.modules.identity.api import database, local_enabled, require_account

@app.get('/api/v1/technical/database', dependencies=[Depends(local_enabled)])
def database_size(request: Request, response: Response, db=Depends(database)):
    actor=require_account(request, db)
    from app.modules.identity.roles import has_permission
    from fastapi import HTTPException
    if not has_permission(db,actor.id,"system.monitor"):raise HTTPException(403,"Monitoring permission required")
    response.headers['Cache-Control']='no-store'
    return {'database_size_bytes': db.execute(text('SELECT pg_database_size(current_database())')).scalar_one()}



@lru_cache(maxsize=1)
def get_engine():
    return make_engine()


@lru_cache(maxsize=1)
def expected_schema_revision() -> str:
    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    if not head:
        raise RuntimeError("No Alembic revision found")
    return head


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
    ok = database_ok and revision == expected_schema_revision()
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

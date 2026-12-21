from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from app.modules.identity.api import database, local_enabled, require_account
from app.modules.content import service
from app.modules.content.scope import ADVANCED_SCOPE, BASIC_SCOPE, SCOPE_LENGTH

router = APIRouter(prefix="/api/v1/catalog", dependencies=[Depends(local_enabled)])


@router.get("/subjects")
def subjects(request: Request, response: Response, db=Depends(database)):
    require_account(request, db)
    response.headers["Cache-Control"] = "no-store"
    return service.list_subjects(db)


@router.get("/grades")
def grades(request: Request, response: Response, db=Depends(database)):
    require_account(request, db)
    response.headers["Cache-Control"] = "no-store"
    return service.list_grades(db)


@router.get("/scopes")
def scopes(request: Request, response: Response, subject: Annotated[str, Query(min_length=1, max_length=64)],
           grade: Annotated[int, Query(ge=5, le=11)],
           include_open_practice: bool = False, db=Depends(database)):
    require_account(request, db)
    result = service.available_program_scopes(db, subject, grade)
    if result is None:
        raise HTTPException(404, "Subject not found")
    if include_open_practice and ADVANCED_SCOPE not in {choice["code"] for choice in result}:
        from app.modules.content.open_practice import available_open_practice_scopes
        if ADVANCED_SCOPE in available_open_practice_scopes(db, subject, grade):
            result.append({"code": ADVANCED_SCOPE, "name": "Углублённая программа", "open_practice_only": True})
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/topics")
def topics(request: Request, response: Response, subject: Annotated[str, Query(min_length=1, max_length=64)],
           grade: Annotated[int, Query(ge=5, le=11)],
           scope: Annotated[str, Query(max_length=SCOPE_LENGTH)] = BASIC_SCOPE, db=Depends(database)):
    require_account(request, db)
    result = service.catalog_topics(db, subject, grade, scope=scope)
    if result is None:
        raise HTTPException(404, "Subject not found")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/items")
def items(request: Request, response: Response, subject: Annotated[str, Query(min_length=1, max_length=64)],
          grade: Annotated[int, Query(ge=5, le=11)], topic: Annotated[str | None, Query(max_length=96)] = None,
          limit: Annotated[int, Query(ge=1, le=100)] = 50, offset: Annotated[int, Query(ge=0)] = 0,
          scope: Annotated[str, Query(max_length=SCOPE_LENGTH)] = BASIC_SCOPE, db=Depends(database)):
    require_account(request, db)
    result = service.catalog_items(db, subject, grade, topic, limit, offset, scope=scope)
    if result is None:
        raise HTTPException(404, "Subject not found")
    response.headers["Cache-Control"] = "no-store"
    return result

"""Authenticated open-practice catalog; deliberately no student submission or grading."""
from functools import lru_cache
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import (CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, SmallInteger,
                        String, Table, Text, Uuid, func, insert, select, text)
from sqlalchemy.dialects.postgresql import JSONB

from app.db import Base
from app.modules.content.models import Curriculum, Grade, Subject
from app.modules.content.practice_attachments import (ASSET_DIR, ATTRIBUTION, asset_response,
                                                      attachment_paths, attachment_pins, matches_attachment)
from app.modules.content.scope import BASIC_SCOPE
from app.modules.content.service import active_curriculum, selected_audiences
from app.modules.identity.api import database, local_enabled, require_account
from app.modules.identity.roles import has_permission, log_action

catalog_router = APIRouter(prefix="/api/v1/catalog", dependencies=[Depends(local_enabled)])
editor_router = APIRouter(prefix="/api/v1/admin/open-practice", dependencies=[Depends(local_enabled)])

practice = Table(
    "open_practice_revisions", Base.metadata,
    Column("external_id", String(128), primary_key=True),
    Column("version", Integer(), primary_key=True),
    Column("subject_id", Uuid(), ForeignKey("content.subjects.id"), nullable=False),
    Column("grade_id", SmallInteger(), ForeignKey("content.grades.id"), nullable=False),
    Column("curriculum_id", Uuid(), ForeignKey("content.curricula.id"), nullable=False),
    Column("scope_code", String(64), nullable=False),
    Column("state", String(16), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("verification", String(20), nullable=False),
    Column("prompt", Text(), nullable=False),
    Column("rubric", JSONB(), nullable=False),
    Column("source_url", Text(), nullable=False),
    Column("source_section", String(64), nullable=False),
    Column("review_ref", String(200), nullable=False),
    Column("decision_by", Uuid(), ForeignKey("identity.accounts.id", ondelete="SET NULL")),
    Column("decided_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("version >= 1", name="ck_open_practice_version"),
    CheckConstraint("scope_code IN ('basic', 'advanced')", name="ck_open_practice_scope"),
    CheckConstraint("state IN ('approved', 'withdrawn')", name="ck_open_practice_state"),
    CheckConstraint("kind IN ('written', 'proof', 'map', 'field', 'lab', 'oral')", name="ck_open_practice_kind"),
    CheckConstraint("verification IN ('rubric', 'teacher-observation') AND "
                    "(kind NOT IN ('field', 'lab', 'oral') OR verification = 'teacher-observation')",
                    name="ck_open_practice_verification"),
    CheckConstraint("jsonb_typeof(rubric) = 'array'", name="ck_open_practice_rubric"),
    schema="content",
)
Index("ix_open_practice_scope", practice.c.subject_id, practice.c.grade_id, practice.c.curriculum_id, practice.c.scope_code)

SubjectCode = Literal["history", "geography", "russian", "mathematics", "physics"]
Kind = Literal["written", "proof", "map", "field", "lab", "oral"]
Verification = Literal["rubric", "teacher-observation"]
TaskId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)]
Section = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]*(?:\([1-9][0-9]*\))?(?:\.[0-9]+(?:\([1-9][0-9]*\))?)*$", max_length=64)]
ReviewRef = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Criterion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
FEDERAL_REGISTER = "https://fgosreestr.edsoo.ru"


@lru_cache(maxsize=1)
def approved_section_index():
    path = Path(__file__).with_name("approved_practice_sections.json")
    index = json.loads(path.read_text(encoding="utf-8"))
    if index["schema_version"] != 1:
        raise RuntimeError("Unsupported open-practice allowlist version")
    tracks = {(r["subject"], r["grade"], r["level"]): (r["source"], frozenset(r["allowed"]))
              for r in index["tracks"]}
    return index["curriculum_version"], tracks


def plain_text(value):
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ValueError("Invalid text")
    return value


class Approval(BaseModel, extra="forbid"):
    external_id: TaskId
    expected_version: Annotated[int, Field(strict=True, ge=0, le=2_000_000_000)]
    subject: SubjectCode
    grade: Annotated[int, Field(strict=True, ge=5, le=11)]
    scope: Literal["basic", "advanced"]
    curriculum_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    kind: Kind
    verification: Verification
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    rubric: Annotated[list[Criterion], Field(min_length=1, max_length=10)]
    source_url: Annotated[str, StringConstraints(min_length=1, max_length=150)]
    source_section: Section
    review_ref: ReviewRef
    confirmation: Literal["APPROVE-OPEN-PRACTICE"]

    @field_validator("prompt", "review_ref")
    @classmethod
    def validate_text(cls, value):
        return plain_text(value)

    @field_validator("rubric")
    @classmethod
    def validate_rubric(cls, values):
        return [plain_text(value) for value in values]

    @model_validator(mode="after")
    def valid_review(self):
        if not self.external_id.startswith(f"g{self.grade}-{self.subject}-"):
            raise ValueError("Task ID must belong to this class and subject")
        if self.kind in {"field", "lab", "oral"} and self.verification != "teacher-observation":
            raise ValueError("This practice requires teacher observation")
        version, tracks = approved_section_index()
        entry = tracks.get((self.subject, self.grade, self.scope))
        if self.curriculum_version != version or entry is None:
            raise ValueError("Expected reviewed federal program version and audience")
        source, allowed = entry
        if self.source_url not in {f"{FEDERAL_REGISTER}/educational-program/{source}",
                                   f"{FEDERAL_REGISTER}/api/files/foop/{source}"} or self.source_section not in allowed:
            raise ValueError("Section is not approved for this federal class, subject and profile")
        return self


class Withdrawal(BaseModel, extra="forbid"):
    expected_version: Annotated[int, Field(strict=True, ge=1, le=2_000_000_000)]
    review_ref: ReviewRef
    confirmation: Literal["WITHDRAW-OPEN-PRACTICE"]

    @field_validator("review_ref")
    @classmethod
    def validate_text(cls, value):
        return plain_text(value)


def actor_for_write(request, db):
    actor = require_account(request, db)
    if not has_permission(db, actor.id, "content.publish"):
        raise HTTPException(403, "Content publication permission required")
    # Shares serialization with curriculum publish and content editor mutations.
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    if not has_permission(db, actor.id, "content.publish"):
        raise HTTPException(403, "Content publication permission required")
    return actor


def latest_version(db, external_id):
    return db.execute(select(practice).where(practice.c.external_id == external_id)
                      .order_by(practice.c.version.desc()).limit(1)).mappings().one_or_none()


def visible_practice_query(subject, grade, curriculum_id, allowed):
    p = practice.c
    # Evaluate supersession across all versions before returning a visible one.
    # A withdrawn latest version never makes an earlier one visible again.
    newer = practice.alias("newer_practice")
    superseded = select(newer.c.external_id).where(
        newer.c.external_id == p.external_id, newer.c.version > p.version).exists()
    return (select(practice).join(Subject, Subject.id == p.subject_id).join(Grade, Grade.id == p.grade_id)
        .join(Curriculum, Curriculum.id == p.curriculum_id)
        .where(p.state == "approved", ~superseded, Subject.status == "published",
               Subject.code == subject, p.grade_id == grade, Grade.is_active.is_(True),
               p.curriculum_id == curriculum_id, p.scope_code.in_(allowed), Curriculum.status == "active"))


def available_open_practice_scopes(db, subject, grade):
    from app.modules.content.scope import ADVANCED_SCOPE, audience_codes
    curriculum = active_curriculum(db, grade)
    if curriculum is None:
        return set()
    try:
        audience_codes(subject, grade, ADVANCED_SCOPE)
    except ValueError:
        return set()
    query = visible_practice_query(subject, grade, curriculum.id, (ADVANCED_SCOPE,))
    return set(db.scalars(query.with_only_columns(practice.c.scope_code).distinct()))


@catalog_router.get("/open-practice/assets/worksheet-1914-1923-attribution.txt", include_in_schema=False)
def practice_worksheet_attribution():
    # The license notice is public; no student/teacher key or account information is included.
    return asset_response(ATTRIBUTION)


@catalog_router.get("/open-practice/assets/{name}")
def download_practice_asset(name: str, request: Request, db=Depends(database)):
    require_account(request, db)
    pin = attachment_pins().get(name)
    if pin is None:
        raise HTTPException(404, "Practice attachment not found", headers={"Cache-Control": "no-store"})
    curriculum = active_curriculum(db, pin["grade"])
    if curriculum is not None and curriculum.version == approved_section_index()[0]:
        p = practice.c
        query = visible_practice_query(pin["subject"], pin["grade"], curriculum.id, (pin["level"],))
        row = db.execute(query.where(p.external_id == pin["id"])).mappings().one_or_none()
        if row is not None and matches_attachment(row, pin, pin["subject"], pin["grade"]):
            if (ASSET_DIR / name).is_file():
                return asset_response(name)
    raise HTTPException(404, "Practice attachment not found", headers={"Cache-Control": "no-store"})


@catalog_router.get("/open-practice")
def list_approved_practice(
    request: Request,
    response: Response,
    subject: SubjectCode,
    grade: Annotated[int, Query(ge=5, le=11)],
    scope: Annotated[str, Query(max_length=64)] = BASIC_SCOPE,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    db=Depends(database),
):
    require_account(request, db)
    response.headers["Cache-Control"] = "no-store"
    allowed = selected_audiences(subject, grade, scope)
    curriculum = active_curriculum(db, grade)
    if curriculum is None:
        return []
    p = practice.c
    query = visible_practice_query(subject, grade, curriculum.id, allowed)
    rows = db.execute(query.with_only_columns(p.external_id, p.version, p.scope_code, p.kind, p.verification,
                                             p.prompt, p.rubric, p.source_url, p.source_section)
                      .order_by(p.external_id).limit(limit).offset(offset)).mappings()
    return [{"id": row["external_id"], "version": row["version"], "subject": subject, "grade": grade,
             "scope": row["scope_code"], "kind": row["kind"], "verification": row["verification"],
             "prompt": row["prompt"], "rubric": row["rubric"], "automatic_check": False,
             "attachments": (attachment_paths(row, subject, grade)
                             if curriculum.version == approved_section_index()[0] else []),
             "source": {"url": row["source_url"], "section": row["source_section"],
                        "curriculum_version": curriculum.version}} for row in rows]


@editor_router.post("/approve")
def approve(data: Approval, request: Request, db=Depends(database)):
    actor = actor_for_write(request, db)
    selected_audiences(data.subject, data.grade, data.scope)
    subject = db.execute(select(Subject).where(Subject.code == data.subject,
                                               Subject.status == "published")).scalar_one_or_none()
    grade = db.get(Grade, data.grade)
    curriculum = active_curriculum(db, data.grade)
    expected_code = "ru-soo" if data.grade >= 10 else "ru-ooo"
    if (subject is None or grade is None or not grade.is_active or curriculum is None
            or (curriculum.code, curriculum.version) != (expected_code, data.curriculum_version)):
        raise HTTPException(409, "Expected active federal program, grade and subject")

    prior = latest_version(db, data.external_id)
    identity = dict(subject_id=subject.id, grade_id=data.grade, scope_code=data.scope, curriculum_id=curriculum.id)
    if ((prior["version"] if prior else 0) != data.expected_version
            or prior is not None and any(prior[key] != value for key, value in identity.items())):
        raise HTTPException(409, "Practice version or audience changed")
    version = data.expected_version + 1
    db.execute(insert(practice).values(**identity, external_id=data.external_id, version=version,
               state="approved", kind=data.kind, verification=data.verification, prompt=data.prompt,
               rubric=data.rubric, source_url=data.source_url, source_section=data.source_section,
               review_ref=data.review_ref, decision_by=actor.id))
    log_action(db, actor.id, "content.open_practice.approve", data.external_id,
               {"version": version, "curriculum_version": curriculum.version})
    db.commit()
    return {"id": data.external_id, "version": version, "state": "approved"}


@editor_router.post("/{external_id}/withdraw")
def withdraw(external_id: TaskId, data: Withdrawal, request: Request, db=Depends(database)):
    actor = actor_for_write(request, db)
    prior = latest_version(db, external_id)
    if prior is None:
        raise HTTPException(404, "Practice not found")
    if prior["version"] != data.expected_version or prior["state"] != "approved":
        raise HTTPException(409, "Practice version changed")
    version = data.expected_version + 1
    carry = {field: prior[field] for field in ("external_id", "subject_id", "grade_id", "scope_code", "curriculum_id",
                                              "kind", "verification", "prompt", "rubric", "source_url", "source_section")}
    db.execute(insert(practice).values(**carry, version=version, state="withdrawn",
               review_ref=data.review_ref, decision_by=actor.id))
    log_action(db, actor.id, "content.open_practice.withdraw", external_id, {"version": version})
    db.commit()
    return {"id": external_id, "version": version, "state": "withdrawn"}

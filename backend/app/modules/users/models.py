from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, SmallInteger, String, func, true
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (CheckConstraint("current_grade BETWEEN 5 AND 11", name="ck_profile_grade"), {"schema": "users"})
    account_id: Mapped[UUID] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(60))
    current_grade: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Settings(Base):
    __tablename__ = "settings"
    __table_args__ = (CheckConstraint("theme IN ('light','dark','system')", name="ck_settings_theme"), {"schema": "users"})
    account_id: Mapped[UUID] = mapped_column(primary_key=True)
    locale: Mapped[str] = mapped_column(String(12), default="ru")
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    theme: Mapped[str] = mapped_column(String(8), default="system")
    daily_review_limit: Mapped[int | None] = mapped_column(SmallInteger)
    require_card_rating: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

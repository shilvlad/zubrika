from uuid import UUID
from sqlalchemy.orm import Session
from app.modules.users.models import Profile, Settings


def create_profile(db: Session, account_id: UUID, display_name: str, grade: int):
    db.add_all([Profile(account_id=account_id, display_name=display_name, current_grade=grade),
                Settings(account_id=account_id)])


def get_profile(db: Session, account_id: UUID):
    profile = db.get(Profile, account_id)
    settings = db.get(Settings, account_id)
    if profile is None or settings is None:
        raise RuntimeError("Missing account profile")
    return profile, settings

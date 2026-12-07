import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user_settings import UserSettings
from app.schemas.settings import SettingsRead, SettingsUpdate


def _row(db: Session, user_id: uuid.UUID) -> UserSettings:
    return db.scalars(select(UserSettings).where(UserSettings.user_id == user_id)).one()


def read_settings(db: Session, *, user_id: uuid.UUID) -> SettingsRead:
    return SettingsRead.model_validate(_row(db, user_id))


def update_settings(db: Session, *, user_id: uuid.UUID, data: SettingsUpdate) -> SettingsRead:
    settings = _row(db, user_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        # Only the nutrition targets may be cleared with null.
        if value is not None or name in ("calorie_target", "protein_target_g"):
            setattr(settings, name, value)
    db.flush()
    return SettingsRead.model_validate(settings)

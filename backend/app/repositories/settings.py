from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.runtime_setting import RuntimeSetting


class SettingsRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> dict[str, str]:
        return {row.key: row.value for row in self.db.scalars(select(RuntimeSetting))}

    def upsert(self, changes: dict[str, str]) -> None:
        for key, value in changes.items():
            self.db.merge(RuntimeSetting(key=key, value=value))
        self.db.commit()

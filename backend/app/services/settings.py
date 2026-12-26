import logging
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import BASE_DIR, Settings
from app.core.exceptions import AppError
from app.repositories.settings import SettingsRepository
from app.schemas.settings import SettingsPatch, SettingsResponse, SettingValue

DEFAULTS = {
    "request_timeout": 30,
    "log_level": "INFO",
    "daily_briefing_time": "07:30",
    "max_parallel_jobs": 4,
}


class SettingsService:
    def __init__(
        self, config: Settings, repository: SettingsRepository, active_jobs: int | None = None
    ):
        self.config = config
        self.repository = repository
        self.active_jobs = active_jobs

    def effective(self, key: str, persisted: dict[str, str]):
        override = getattr(self.config, key)
        if override is not None:
            return override, "environment"
        if key in persisted:
            value = int(persisted[key]) if isinstance(DEFAULTS[key], int) else persisted[key]
            return value, "database"
        return DEFAULTS[key], "default"

    def read(self) -> SettingsResponse:
        persisted = self.repository.get_all()
        result = []
        for key in DEFAULTS:
            value, source = self.effective(key, persisted)
            requires_restart = key == "max_parallel_jobs"
            active = (
                self.active_jobs if requires_restart and self.active_jobs is not None else value
            )
            result.append(
                SettingValue(
                    key=key,
                    value=value,
                    active_value=active,
                    source=source,
                    editable=source != "environment",
                    requires_restart=requires_restart,
                    restart_pending=active != value,
                )
            )
        database = make_url(self.config.database_url).database
        directory = (
            str((BASE_DIR / Path(database)).resolve().parent)
            if database not in (None, "", ":memory:")
            else ":memory:"
        )
        for key, value, config_field in (
            ("api_port", self.config.port, "port"),
            ("data_folder", directory, "database_url"),
        ):
            result.append(
                SettingValue(
                    key=key,
                    value=value,
                    active_value=value,
                    source="environment"
                    if config_field in self.config.model_fields_set
                    else "default",
                    editable=False,
                    requires_restart=True,
                    restart_pending=False,
                )
            )
        return SettingsResponse(settings=result)

    def patch(self, patch: SettingsPatch) -> SettingsResponse:
        changes = patch.model_dump(exclude_unset=True)
        for key, value in changes.items():
            if value is None:
                raise AppError("INVALID_VALUE", f"{key} cannot be empty.", 422)
            if getattr(self.config, key) is not None:
                raise AppError(
                    "SETTING_READ_ONLY",
                    "An environment override controls this setting. Edit the backend configuration and restart.",
                    409,
                )
        self.repository.upsert({key: str(value) for key, value in changes.items()})
        response = self.read()
        log_level = next(row.value for row in response.settings if row.key == "log_level")
        logging.getLogger("lumi").setLevel(str(log_level))
        return response

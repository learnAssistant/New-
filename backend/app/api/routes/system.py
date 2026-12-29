from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.repositories.settings import SettingsRepository
from app.schemas.settings import HealthResponse, SettingsPatch, SettingsResponse
from app.services.settings import SettingsService

router = APIRouter(dependencies=[Depends(require_token)], tags=["System"])


def service(request: Request, db: Annotated[Session, Depends(get_db)]) -> SettingsService:
    return SettingsService(
        request.app.state.config, SettingsRepository(db), request.app.state.active_jobs
    )


@router.get("/health", response_model=HealthResponse)
def health(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[SettingsService, Depends(service)],
):
    db.execute(text("SELECT 1"))
    config = request.app.state.config
    timeout, _ = settings.effective("request_timeout", settings.repository.get_all())
    return HealthResponse(
        name=config.app_name,
        version=config.app_version,
        llm_key_configured=any(
            k.get_secret_value().strip()
            for k in (config.llm_api_key, config.openai_api_key, config.gemini_api_key)
        ),
        request_timeout=timeout,
    )


@router.get("/settings", response_model=SettingsResponse)
def read_settings(settings: Annotated[SettingsService, Depends(service)]):
    return settings.read()


@router.patch("/settings", response_model=SettingsResponse)
def update_settings(patch: SettingsPatch, settings: Annotated[SettingsService, Depends(service)]):
    return settings.patch(patch)

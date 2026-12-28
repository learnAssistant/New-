import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes.search import router as search_router
from app.api.routes.system import router
from app.api.routes.workspace import router as workspace_router
from app.core.config import Settings, get_settings
from app.core.exception_handlers import register_exception_handlers
from app.core.observability import Observability
from app.db.migrations import migrate_database
from app.db.session import create_database, make_session_factory
from app.middleware.request_context import RequestContextMiddleware
from app.repositories.settings import SettingsRepository
from app.services.settings import SettingsService


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        started = time.perf_counter()
        engine = create_database(config.database_url)
        migrate_database(engine)
        application.state.session_factory = make_session_factory(engine)
        with application.state.session_factory() as db:
            service = SettingsService(config, SettingsRepository(db))
            saved = service.repository.get_all()
            application.state.active_jobs = service.effective("max_parallel_jobs", saved)[0]
            logging.getLogger("lumi").setLevel(service.effective("log_level", saved)[0])
        application.state.observability.record(
            application.state.observability.new_run(),
            "startup",
            duration_ms=(time.perf_counter() - started) * 1000,
            status=200,
        )
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title=config.app_name,
        version=config.app_version,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.state.config = config
    application.state.observability = Observability.for_database(config.database_url)
    register_exception_handlers(application)
    application.include_router(router)
    application.include_router(workspace_router)
    application.include_router(search_router)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_methods=["GET", "PATCH", "POST"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(RequestContextMiddleware, recorder=application.state.observability)
    return application

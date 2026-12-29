import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.local_docs import add_local_docs
from app.api.routes.assistant import router as assistant_router
from app.api.routes.calendar import router as calendar_router
from app.api.routes.changes import router as changes_router
from app.api.routes.files import router as files_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.search import router as search_router
from app.api.routes.stream import router as stream_router
from app.api.routes.system import router
from app.api.routes.workspace import router as workspace_router
from app.core.config import BASE_DIR, Settings, get_settings
from app.core.exception_handlers import register_exception_handlers
from app.core.observability import Observability
from app.core.queue_lock import queue_lock
from app.db.migrations import migrate_database
from app.db.session import create_database, make_session_factory
from app.middleware.limits import RequestLimitsMiddleware
from app.middleware.request_context import RequestContextMiddleware
from app.repositories.settings import SettingsRepository
from app.services.settings import SettingsService
from app.services.worker import Worker


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        started = time.perf_counter()
        engine = create_database(config.database_url)
        try:
            with queue_lock(engine.url.database):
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
                worker = Worker(
                    application.state.session_factory,
                    application.state.active_jobs,
                    application.state.observability,
                    config,
                )
                worker.start()
                application.state.worker = worker
                try:
                    yield
                finally:
                    worker.stop()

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
    application.state.stream_count = 0
    application.state.observability = Observability.for_database(config.database_url)
    register_exception_handlers(application)
    add_local_docs(application)
    for existing in (router, workspace_router, search_router):
        application.include_router(existing, prefix="/api", include_in_schema=False)
        application.include_router(existing, prefix="/api/v1")
    for new in (
        calendar_router,
        files_router,
        changes_router,
        jobs_router,
        stream_router,
        assistant_router,
    ):
        application.include_router(new, prefix="/api/v1")
    dist = BASE_DIR.parent / "frontend" / "dist"
    if (dist / "index.html").is_file():
        application.mount("/assets", StaticFiles(directory=dist / "assets"), name="frontend-assets")

        @application.get("/{page:path}", include_in_schema=False)
        def frontend(page: str):
            from fastapi import HTTPException

            if page.startswith(("api/", "assets/")):
                raise HTTPException(status_code=404)
            return FileResponse(dist / "index.html")

    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    application.add_middleware(
        RequestLimitsMiddleware, rate=config.api_rate_limit, body_bytes=config.api_max_body_bytes
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_methods=["GET", "PATCH", "POST"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(RequestContextMiddleware, recorder=application.state.observability)
    return application

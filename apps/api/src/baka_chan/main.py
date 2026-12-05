import asyncio
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from clerk_backend_api.security.types import AuthenticateRequestOptions
from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware

from baka_chan.api.dependencies import Organization, OrganizationAccess
from baka_chan.api.errors import handle_failures, http_error, validation_error
from baka_chan.api.routes import (
    agents,
    conversations,
    exotel,
    exotel_voice,
    health,
    voice,
)
from baka_chan.core.config import Settings
from baka_chan.core.logging import make_logger
from baka_chan.knowledge.files import MAX_FILE_BYTES
from baka_chan.knowledge.retrieval import Embeddings
from baka_chan.middleware.request_context import RequestContextMiddleware
from baka_chan.persistence.conversations import reconcile_stale, reconcile_stale_once
from baka_chan.persistence.database import make_engine
from baka_chan.persistence.exotel_recordings import reconcile_recordings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    logger = make_logger(settings)

    embeddings = Embeddings(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        url = settings.postgres_url()
        engine = make_engine(url, settings) if url is not None else None
        app.state.engine = engine
        app.state.sessions = (
            async_sessionmaker(engine, expire_on_commit=False)
            if engine is not None
            else None
        )
        reconciler = None
        importer = None
        try:
            try:
                async with asyncio.timeout(15):
                    await embeddings.initialize()
            except Exception as exc:
                # Keep agent administration available when the optional model is missing.
                logger.error("embeddings.startup_failed", error_type=type(exc).__name__)
            logger.info(
                "application.started",
                component="lifespan",
                environment=settings.app_env,
            )
            if app.state.sessions is not None:
                try:
                    async with asyncio.timeout(5):
                        await reconcile_stale_once(app.state.sessions)
                except Exception as exc:
                    logger.warning(
                        "conversations.stale_reconcile_failed",
                        error_type=type(exc).__name__,
                    )
                reconciler = asyncio.create_task(reconcile_stale(app.state.sessions))
            if (
                app.state.sessions is not None
                and settings.exotel_consent_stream_password is not None
            ):
                importer = asyncio.create_task(
                    reconcile_recordings(app.state.sessions, settings)
                )
            yield
        finally:
            for task in (reconciler, importer):
                if task is not None:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            if engine is not None:
                await engine.dispose()
            logger.info("application.stopped", component="lifespan")

    app = FastAPI(
        title="Baka-chan API",
        description="Manage agent drafts and publish read-only configuration snapshots.",
        version=version("baka-chan-api"),
        lifespan=lifespan,
        max_body_size=MAX_FILE_BYTES,
    )
    app.state.exotel_test_lock = asyncio.Lock()
    app.state.recording_uploads = asyncio.Semaphore(2)
    app.state.file_parsers = asyncio.Semaphore(2)
    app.state.voice_connections = asyncio.Semaphore(settings.voice_max_connections)
    app.state.public_voice_connections = asyncio.Semaphore(voice.PUBLIC_CONCURRENCY)
    app.state.public_voice_starts = deque()
    app.state.embeddings = embeddings
    app.state.settings = settings
    app.state.logger = logger
    app.state.clerk_options = (
        AuthenticateRequestOptions(
            secret_key=settings.clerk_secret_key.get_secret_value(),
            authorized_parties=[
                str(origin).rstrip("/") for origin in settings.clerk_authorized_parties
            ]
            or ["http://localhost:3000", "http://127.0.0.1:3000"],
            audience=settings.clerk_audience,
            accepts_token=["session_token"],
        )
        if settings.clerk_secret_key is not None
        else None
    )
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)

    app.middleware("http")(handle_failures)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in settings.allowed_origins],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID", "Server-Timing"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(RequestContextMiddleware, logger=logger)
    api = APIRouter(prefix="/api/v1")

    @api.get("/auth/me", tags=["auth"])
    async def current_organization(access: Organization) -> OrganizationAccess:
        return access

    api.include_router(exotel.router)
    api.include_router(exotel_voice.router)
    api.include_router(health.router)
    api.include_router(agents.router)
    api.include_router(voice.router)
    api.include_router(conversations.router)
    app.include_router(api)
    return app

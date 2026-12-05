"""Separate Cloud Run AI & Background Worker ASGI entrypoint sharing domain modules."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from brahmastra import __version__
from brahmastra.api.v1 import jobs
from brahmastra.core.config import get_settings
from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.services.boardroom import build_boardroom_graph


def create_worker_app(*, database_url: str | None = None) -> FastAPI:
    """Build standalone worker service handling Cloud Tasks / Pub/Sub deliveries."""
    settings = get_settings()
    engine, session_factory = create_engine_and_sessionmaker(database_url=database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.boardroom_graph = build_boardroom_graph()
        await init_db(engine)
        yield
        await engine.dispose()

    worker = FastAPI(
        title=f"{settings.app_name} — Worker",
        version=__version__,
        lifespan=lifespan,
    )
    worker.include_router(jobs.router, prefix="/api/v1")

    @worker.get("/health", tags=["Worker Health"])
    async def worker_health() -> dict:
        async with session_factory() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "brahmastra-worker", "version": __version__}

    return worker


worker_app = create_worker_app()

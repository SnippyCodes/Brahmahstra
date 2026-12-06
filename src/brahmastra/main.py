"""FastAPI application entrypoint, startup graph compilation, MCP mount, and health routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import text

from brahmastra import __version__
from brahmastra.api.v1 import (
    approvals,
    auth,
    chat,
    creative,
    jobs,
    knowledge,
    organizations,
    outcomes,
    research,
    seo,
    telemetry,
    tools,
    videos,
    workflows,
    workspaces,
)
from brahmastra.core.config import get_settings
from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.core.security import RateLimitAndPayloadMiddleware, RequestTelemetryMiddleware
from brahmastra.services.boardroom import build_boardroom_graph
from brahmastra.services.mcp_server import MCPAuthMiddleware, create_mcp_server
from brahmastra.services.video_research import build_video_research_graph


def create_app(*, database_url: str | None = None) -> FastAPI:
    """Application factory compiling LangGraph workflows once and managing DB/MCP lifespans."""
    settings = get_settings()
    engine, session_factory = create_engine_and_sessionmaker(database_url=database_url)
    mcp_server = create_mcp_server(session_factory=session_factory)
    mcp_asgi = mcp_server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.mcp_allowed_hosts,
            allowed_origins=[f"http://{h}" for h in settings.mcp_allowed_hosts]
            + settings.cors_origins,
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.video_research_graph = build_video_research_graph()
        app.state.boardroom_graph = build_boardroom_graph()
        # Production uses Alembic migrations (`alembic upgrade head`); auto-create only locally/SQLite.
        if engine.dialect.name == "sqlite" or settings.environment.strip().lower() in {
            "development",
            "dev",
            "test",
            "local",
        }:
            await init_db(engine)
        async with mcp_server.session_manager.run():
            yield
        await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Project Brahmastra: Universal Marketing & Content Intelligence Python Backend "
            "(AI CMO, AI Boardroom, Live SEO/GEO Auditor, Creator Video Research Copilot & MCP)."
        ),
        lifespan=lifespan,
    )

    # Pure ASGI middlewares (avoids BaseHTTPMiddleware overhead)
    app.add_middleware(RateLimitAndPayloadMiddleware)
    app.add_middleware(RequestTelemetryMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(organizations.router, prefix=prefix)
    app.include_router(workspaces.router, prefix=prefix)
    app.include_router(seo.router, prefix=prefix)
    app.include_router(tools.router, prefix=prefix)
    app.include_router(knowledge.router, prefix=prefix)
    app.include_router(research.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)
    app.include_router(videos.router, prefix=prefix)
    app.include_router(creative.router, prefix=prefix)
    app.include_router(workflows.router, prefix=prefix)
    app.include_router(jobs.router, prefix=prefix)
    app.include_router(approvals.router, prefix=prefix)
    app.include_router(outcomes.router, prefix=prefix)
    app.include_router(telemetry.router, prefix=prefix)

    @app.get("/api/v1/health", tags=["Health"])
    async def health_check() -> dict:
        """Report API readiness, database connectivity, and LLM routing mode."""
        async with session_factory() as db:
            await db.execute(text("SELECT 1"))
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": __version__,
            "llm_mode": "live" if settings.has_live_llm else "deterministic_local_synthesizer",
            "mcp_endpoint": "/mcp",
        }

    app.mount("/mcp", MCPAuthMiddleware(mcp_asgi, session_factory=session_factory))
    return app


app = create_app()

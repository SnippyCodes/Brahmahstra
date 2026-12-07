"""Async SQLAlchemy 2.0 database engine, WAL setup, and session lifecycle."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session

from brahmastra.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all Project Brahmastra ORM models."""


def _configure_sqlite_pragmas(engine: AsyncEngine) -> None:
    """Enable WAL mode, foreign keys, and busy timeout for local SQLite."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()


def create_engine_and_sessionmaker(
    database_url: str | None = None,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Build an async SQLAlchemy engine and session factory."""
    settings = get_settings()
    url = database_url or settings.database_url
    is_sqlite = url.startswith("sqlite")

    engine_kwargs: dict = {
        "echo": False,
        "future": True,
    }
    if not is_sqlite:
        is_prod = not settings.is_dev_or_test
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_size"] = 2 if is_prod else 10
        engine_kwargs["max_overflow"] = 3 if is_prod else 20
        if "-pooler." in url:
            # Neon / PgBouncer transaction pooling requires disabling asyncpg prepared-statement cache.
            engine_kwargs["connect_args"] = {"statement_cache_size": 0}

    target_engine = create_async_engine(url, **engine_kwargs)
    if is_sqlite:
        _configure_sqlite_pragmas(target_engine)

    session_factory = async_sessionmaker(
        bind=target_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return target_engine, session_factory


@event.listens_for(Session, "after_begin")
def _apply_rls_on_begin(session: Session, _transaction, connection) -> None:
    """Re-apply transaction-local RLS tenant context on every new Postgres transaction (e.g. post-commit refresh)."""
    if connection.dialect.name != "postgresql":
        return
    org_id = session.info.get("rls_org_id")
    user_id = session.info.get("rls_user_id")
    if org_id:
        connection.execute(
            text("SELECT set_config('app.current_org_id', :org_id, true)"),
            {"org_id": org_id},
        )
    if user_id:
        connection.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": user_id},
        )


engine, async_session_factory = create_engine_and_sessionmaker()


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    """Create database tables if they do not exist."""
    import brahmastra.models.entities  # noqa: F401  # ensure ORM metadata is registered

    eng = target_engine or engine
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def set_rls_org_context(db: AsyncSession, organization_id: str | None) -> None:
    """Set PostgreSQL transaction-local RLS tenant variable when running on PostgreSQL."""
    if not organization_id:
        return
    db.info["rls_org_id"] = organization_id
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT set_config('app.current_org_id', :org_id, true)"),
            {"org_id": organization_id},
        )


async def set_rls_user_context(db: AsyncSession, user_id: str | None) -> None:
    """Set PostgreSQL transaction-local authenticated user ID for membership/workspace lookups."""
    if not user_id:
        return
    db.info["rls_user_id"] = user_id
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": user_id},
        )


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async database session from app state."""
    factory = getattr(request.app.state, "session_factory", async_session_factory)
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

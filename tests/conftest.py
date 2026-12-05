"""Pytest helpers providing isolated temporary SQLite DBs and task-safe async ASGI clients."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from brahmastra.main import create_app


@asynccontextmanager
async def open_test_client(tmp_path: Path, name: str = "test_brahmastra.db") -> AsyncIterator[AsyncClient]:
    """Create a fresh app + lifespan + AsyncClient inside the caller's asyncio task."""
    db_file = tmp_path / name
    app = create_app(database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
            yield ac

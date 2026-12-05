"""FastAPI dependencies for authentication, workspace tenant isolation, and compiled graphs."""

from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.database import get_db
from brahmastra.core.security import decode_access_token
from brahmastra.models.entities import User, Workspace, WorkspaceMember

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate caller from Bearer JWT and load User row."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


async def require_workspace_access(
    workspace_id: str,
    user: User,
    db: AsyncSession,
    *,
    allowed_roles: tuple[str, ...] = ("owner", "editor", "reviewer", "viewer"),
) -> tuple[Workspace, WorkspaceMember]:
    """Enforce strict multi-tenant workspace membership and role boundaries."""
    membership = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace",
        )
    if membership.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{membership.role}' lacks permission for this operation",
        )

    workspace = (
        await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    ).scalar_one_or_none()
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace, membership


def get_video_research_graph(request: Request) -> Any:
    """Retrieve the startup-compiled LangGraph video research workflow."""
    return request.app.state.video_research_graph


def get_boardroom_graph(request: Request) -> Any:
    """Retrieve the startup-compiled LangGraph 7-step AI Boardroom workflow."""
    return request.app.state.boardroom_graph

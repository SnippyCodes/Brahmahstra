"""Video Content Research Chatbot & Talk-to-AI-CMO routes (JSON + SSE streaming)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import (
    get_current_user,
    get_video_research_graph,
    require_workspace_access,
)
from brahmastra.core.database import async_session_factory, get_db
from brahmastra.models.entities import ChatMessage, ChatSession, User
from brahmastra.schemas.api import (
    ChatMessageOut,
    ChatSessionCreate,
    ChatSessionOut,
    ChatTurnRequest,
)
from brahmastra.services.credits import (
    CREDIT_COSTS,
    charge_workspace_credits,
    ensure_sufficient_credits,
)
from brahmastra.services.video_research import (
    prepare_chat_context,
    run_video_research_turn,
    stream_video_research_events,
)

router = APIRouter(prefix="/chat", tags=["Video Research Chatbot & AI CMO"])


async def _load_owned_session(
    session_id: str,
    user: User,
    db: AsyncSession,
) -> ChatSession:
    session = (
        await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")
    await require_workspace_access(session.workspace_id, user, db)
    if session.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chat session belongs to another user in this workspace",
        )
    return session


@router.post("/sessions", response_model=ChatSessionOut, status_code=status.HTTP_201_CREATED)
async def create_chat_session(
    payload: ChatSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSession:
    """Create a persistent Video Research Copilot or AI CMO chat session."""
    ws, _ = await require_workspace_access(payload.workspace_id, current_user, db)
    session = ChatSession(
        workspace_id=ws.id,
        user_id=current_user.id,
        mode=payload.mode,
        title=payload.title.strip(),
        context_pills_json=payload.context_pills,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/sessions/workspace/{workspace_id}", response_model=list[ChatSessionOut])
async def list_chat_sessions(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatSession]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(ChatSession)
            .where(
                ChatSession.workspace_id == workspace_id,
                ChatSession.user_id == current_user.id,
            )
            .order_by(ChatSession.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
async def get_session_messages(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatMessage]:
    session = await _load_owned_session(session_id, current_user, db)
    rows = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc())
        )
    ).scalars().all()
    return list(rows)


@router.post("/sessions/{session_id}/messages", response_model=ChatMessageOut)
async def send_chat_message(
    session_id: str,
    payload: ChatTurnRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph: Any = Depends(get_video_research_graph),
) -> ChatMessage:
    """Run one grounded research turn via LangGraph and return assistant message + video angles."""
    session = await _load_owned_session(session_id, current_user, db)
    ws, _ = await require_workspace_access(session.workspace_id, current_user, db)
    action_key = "video_research_turn" if session.mode == "video_research" else "ai_cmo_turn"
    ensure_sufficient_credits(ws, action_key)

    history_rows = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc())
        )
    ).scalars().all()
    history = [(m.role, m.content) for m in history_rows]

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=payload.message.strip(),
        evidence_label="Verified",
    )
    db.add(user_msg)
    await db.flush()

    state = await prepare_chat_context(
        db,
        workspace=ws,
        user_message=payload.message,
        mode=session.mode,
        history_messages=history,
        run_youtube_lookup=payload.run_youtube_lookup,
    )
    result = await run_video_research_turn(graph, state)

    credits = CREDIT_COSTS[action_key]
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type=action_key,
        credits=credits,
        cost_usd=float(result.get("cost_usd") or 0.0),
        model_used=str(result.get("model_used") or "local"),
        latency_ms=float(result.get("latency_ms") or 0.0),
        metadata={"session_id": session.id, "intent": result.get("intent")},
    )

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=result.get("assistant_reply", ""),
        evidence_label=result.get("evidence_label", "Strategic recommendation"),
        citations_json=result.get("citations", []),
        structured_payload_json=result.get("structured_payload", {}),
        model_used=result.get("model_used", "deterministic-local-synthesizer"),
        cost_usd=float(result.get("cost_usd") or 0.0),
        latency_ms=float(result.get("latency_ms") or 0.0),
        credits_charged=credits,
    )
    db.add(assistant_msg)
    await db.commit()
    await db.refresh(assistant_msg)
    return assistant_msg


@router.post("/sessions/{session_id}/stream")
async def stream_chat_message(
    session_id: str,
    payload: ChatTurnRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph: Any = Depends(get_video_research_graph),
) -> StreamingResponse:
    """Stream video research citations and synthesis tokens over Server-Sent Events (SSE)."""
    session = await _load_owned_session(session_id, current_user, db)
    ws, _ = await require_workspace_access(session.workspace_id, current_user, db)
    action_key = "video_research_turn" if session.mode == "video_research" else "ai_cmo_turn"
    ensure_sufficient_credits(ws, action_key)

    history_rows = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc())
        )
    ).scalars().all()
    history = [(m.role, m.content) for m in history_rows]

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=payload.message.strip(),
        evidence_label="Verified",
    )
    db.add(user_msg)
    credits = CREDIT_COSTS[action_key]
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type=action_key,
        credits=credits,
        model_used="streaming",
        metadata={"session_id": session.id, "stream": True},
    )
    await db.flush()

    state = await prepare_chat_context(
        db,
        workspace=ws,
        user_message=payload.message,
        mode=session.mode,
        history_messages=history,
        run_youtube_lookup=payload.run_youtube_lookup,
    )
    await db.commit()

    session_factory = getattr(request.app.state, "session_factory", async_session_factory)
    return StreamingResponse(
        stream_video_research_events(
            graph,
            state,
            session_factory=session_factory,
            session_id=session.id,
            workspace_id=ws.id,
            organization_id=ws.organization_id,
            user_id=current_user.id,
            action_type=action_key,
            credits_charged=credits,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

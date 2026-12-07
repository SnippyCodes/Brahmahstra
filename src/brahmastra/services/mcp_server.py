"""Model Context Protocol (MCP) server factory exposing Brahmastra SEO, Creator & Brand tools."""

import contextvars
import json
from typing import Any

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import ASGIApp, Receive, Scope, Send

from brahmastra.api.deps import verify_workspace_access_for_user_id
from brahmastra.core.database import async_session_factory, set_rls_user_context
from brahmastra.core.security import decode_access_token
from brahmastra.models.entities import ActionQueueItem, BrandDocument, User
from brahmastra.services.seo_auditor import (
    build_utm_links,
    generate_schema_jsonld,
    run_live_seo_audit,
)

_mcp_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_mcp_user_id", default=None
)


class MCPAuthMiddleware:
    """ASGI wrapper requiring a valid Bearer JWT and existing User before serving /mcp."""

    def __init__(
        self,
        app: ASGIApp,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.app = app
        self.session_factory = session_factory or async_session_factory

    @staticmethod
    async def _send_unauthorized(send: Send, detail: str) -> None:
        payload = json.dumps({"detail": detail}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_raw = headers.get(b"authorization", b"").decode("latin-1").strip()
        if not auth_raw.lower().startswith("bearer "):
            await self._send_unauthorized(send, "Missing Bearer token for /mcp")
            return

        token = auth_raw[7:].strip()
        try:
            payload = decode_access_token(token)
        except HTTPException as exc:
            await self._send_unauthorized(send, str(exc.detail))
            return

        user_id = payload.get("sub")
        if not user_id:
            await self._send_unauthorized(send, "Invalid token subject")
            return

        async with self.session_factory() as db:
            exists = (
                await db.execute(select(User.id).where(User.id == user_id))
            ).scalar_one_or_none()
        if exists is None:
            await self._send_unauthorized(send, "User not found")
            return

        ctx_token = _mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            _mcp_user_id.reset(ctx_token)


def create_mcp_server(
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> MCPServer:
    """Build a fresh MCPServer instance bound to the given database session factory."""
    factory = session_factory or async_session_factory
    server = MCPServer(
        name="Project Brahmastra MCP",
        instructions=(
            "Project Brahmastra AI CMO & Content Creator MCP server. "
            "Supports SEO/GEO live audits, Schema JSON-LD validation, GA4 UTM building, "
            "workspace brand context retrieval, and pending human-approval listing."
        ),
    )

    @server.tool()
    async def audit_url_seo_geo(url: str) -> dict[str, Any]:
        """Run a live SEO, Technical, and GEO (AI search readiness) audit on any public URL."""
        return await run_live_seo_audit(url)

    @server.tool()
    async def generate_schema_markup(
        schema_type: str,
        fields: dict[str, Any],
        wrap_script_tag: bool = False,
    ) -> dict[str, Any]:
        """Generate and validate Schema.org JSON-LD structured data for SEO and AI citations."""
        return generate_schema_jsonld(
            schema_type=schema_type,
            fields=fields,
            wrap_script_tag=wrap_script_tag,
        )

    @server.tool()
    async def build_utm_link(
        base_url: str,
        preset: str = "youtube_organic",
        utm_campaign: str = "launch",
    ) -> dict[str, Any]:
        """Build a GA4-normalized UTM tracking URL using Brahmastra channel presets."""
        return build_utm_links(
            [{"base_url": base_url, "preset": preset, "utm_campaign": utm_campaign}]
        )

    @server.tool()
    async def get_workspace_brand_context(workspace_id: str) -> list[dict[str, Any]]:
        """Retrieve editable Brand Context Markdown documents for a workspace."""
        user_id = _mcp_user_id.get()
        if not user_id:
            raise PermissionError("Authentication required")
        async with factory() as db:
            await set_rls_user_context(db, user_id)
            try:
                await verify_workspace_access_for_user_id(workspace_id, user_id, db)
            except HTTPException as exc:
                raise PermissionError(str(exc.detail)) from exc
            rows = (
                await db.execute(
                    select(BrandDocument).where(BrandDocument.workspace_id == workspace_id)
                )
            ).scalars().all()
            return [
                {
                    "doc_type": r.doc_type,
                    "title": r.title,
                    "evidence_label": r.evidence_label,
                    "version": r.version,
                    "content_md": r.content_md,
                }
                for r in rows
            ]

    @server.tool()
    async def list_pending_approvals(workspace_id: str) -> list[dict[str, Any]]:
        """List human-in-the-loop Agents Feed items awaiting approval (read-only safety check)."""
        user_id = _mcp_user_id.get()
        if not user_id:
            raise PermissionError("Authentication required")
        async with factory() as db:
            await set_rls_user_context(db, user_id)
            try:
                await verify_workspace_access_for_user_id(workspace_id, user_id, db)
            except HTTPException as exc:
                raise PermissionError(str(exc.detail)) from exc
            rows = (
                await db.execute(
                    select(ActionQueueItem).where(
                        ActionQueueItem.workspace_id == workspace_id,
                        ActionQueueItem.approval_status == "pending_review",
                    )
                )
            ).scalars().all()
            return [
                {
                    "id": r.id,
                    "agent_name": r.agent_name,
                    "item_type": r.item_type,
                    "platform": r.platform,
                    "title": r.title,
                    "evidence_label": r.evidence_label,
                }
                for r in rows
            ]

    return server

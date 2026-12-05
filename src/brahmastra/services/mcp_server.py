"""Model Context Protocol (MCP) server factory exposing Brahmastra SEO, Creator & Brand tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from brahmastra.core.database import async_session_factory
from brahmastra.models.entities import ActionQueueItem, BrandDocument
from brahmastra.services.seo_auditor import (
    build_utm_links,
    generate_schema_jsonld,
    run_live_seo_audit,
)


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
        async with factory() as db:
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
        async with factory() as db:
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

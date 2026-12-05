"""Free creator & SEO utility endpoints (Okara 9-tool parity)."""

from fastapi import APIRouter, HTTPException, status

from brahmastra.schemas.api import (
    HumanizeRequest,
    LlmsTxtRequest,
    MetaDescriptionGenRequest,
    MetaTagCheckRequest,
    RobotsTxtRequest,
    SchemaJsonLdRequest,
    SitemapXmlRequest,
    UtmBuilderRequest,
)
from brahmastra.services.seo_auditor import (
    analyze_html_document,
    build_utm_links,
    fetch_url,
    generate_llms_txt_from_pages,
    generate_meta_description_variants,
    generate_robots_txt,
    generate_schema_jsonld,
    generate_sitemap_xml,
    humanize_text,
)

router = APIRouter(prefix="/tools", tags=["Free Creator & SEO Tools"])


@router.post("/llms-txt")
async def tool_generate_llms_txt(payload: LlmsTxtRequest) -> dict:
    """Generate a standards-aligned llms.txt Markdown index."""
    content = generate_llms_txt_from_pages(
        base_origin=payload.base_origin,
        site_title=payload.site_title,
        site_description=payload.site_description,
        pages=payload.pages,
    )
    return {"llms_txt": content}


@router.post("/robots-txt")
async def tool_generate_robots_txt(payload: RobotsTxtRequest) -> dict:
    """Audit or generate robots.txt with AI crawler policy and Sitemap directive."""
    content = generate_robots_txt(
        base_origin=payload.base_origin,
        existing_robots=payload.existing_robots,
        disallow_paths=payload.disallow_paths,
        allow_ai_bots=payload.allow_ai_bots,
    )
    return {"robots_txt": content}


@router.post("/sitemap-xml")
async def tool_generate_sitemap_xml(payload: SitemapXmlRequest) -> dict:
    """Deduplicate same-origin URLs and emit valid XML sitemap."""
    xml = generate_sitemap_xml(base_origin=payload.base_origin, urls=payload.urls)
    return {"sitemap_xml": xml}


@router.post("/meta-tags")
async def tool_check_meta_tags(payload: MetaTagCheckRequest) -> dict:
    """Inspect live URL or supplied HTML for Title, Meta Description, OG, Twitter, Canonical, and H1."""
    if payload.html:
        audit = analyze_html_document(url=payload.url or "https://example.com", html=payload.html)
        return {"summary": audit["summary"], "issues": audit["issues"], "passed_checks": audit["passed_checks"]}

    if not payload.url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'url' or 'html' to inspect meta tags",
        )
    try:
        page = await fetch_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if page.error or page.status_code == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=page.error or "Failed to fetch URL")

    audit = analyze_html_document(url=page.url, html=page.html, ttfb_ms=page.ttfb_ms)
    return {"summary": audit["summary"], "issues": audit["issues"], "passed_checks": audit["passed_checks"]}


@router.post("/meta-description")
async def tool_generate_meta_descriptions(payload: MetaDescriptionGenRequest) -> dict:
    """Generate 3 SERP-sized meta description variants with green/amber/red length status."""
    return await generate_meta_description_variants(
        topic=payload.topic,
        keywords=payload.keywords,
        tone=payload.tone,
        current_description=payload.current_description,
    )


@router.post("/schema-jsonld")
async def tool_generate_schema(payload: SchemaJsonLdRequest) -> dict:
    """Generate and validate JSON-LD across 12+ creator and SEO schema types."""
    try:
        return generate_schema_jsonld(
            schema_type=payload.schema_type,
            fields=payload.fields,
            wrap_script_tag=payload.wrap_script_tag,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/utm-builder")
async def tool_build_utms(payload: UtmBuilderRequest) -> dict:
    """Build GA4-normalized UTM tracking URLs with 15 presets and CSV export."""
    return build_utm_links([item.model_dump() for item in payload.items])


@router.post("/humanize")
async def tool_humanize_copy(payload: HumanizeRequest) -> dict:
    """Rewrite stiff AI drafts into natural human creator voice."""
    try:
        return await humanize_text(payload.text, tone=payload.tone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

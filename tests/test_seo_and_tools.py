"""Unit and route tests for SSRF security, SEO/GEO analyzer, and free creator tools."""

from pathlib import Path

import httpx
import pytest
import respx

from brahmastra.core.config import get_settings
from brahmastra.core.security import RateLimitAndPayloadMiddleware, validate_public_http_url
from brahmastra.services.seo_auditor import analyze_html_document, fetch_url
from tests.conftest import open_test_client


def test_ssrf_blocks_private_and_loopback_targets() -> None:
    for bad in (
        "http://127.0.0.1:8000",
        "http://[::1]:8000",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "ftp://example.com/file",
    ):
        with pytest.raises(ValueError):
            validate_public_http_url(bad, allow_local=False)

    assert validate_public_http_url("example.com/blog", allow_local=False) == "https://example.com/blog"


@respx.mock
async def test_fetch_url_blocks_ssrf_redirect_and_caps_response_size() -> None:
    respx.get("https://public.example.com/redir").mock(
        return_value=httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
    )
    with pytest.raises(ValueError, match="SSRF"):
        await fetch_url("https://public.example.com/redir", allow_local=False)

    huge_body = b"a" * (2 * 1024 * 1024 + 1024)
    respx.get("https://public.example.com/huge").mock(
        return_value=httpx.Response(200, content=huge_body, headers={"content-type": "text/html"})
    )
    page = await fetch_url("https://public.example.com/huge", allow_local=False)
    assert page.status_code == 200
    assert len(page.html.encode("utf-8")) == 2 * 1024 * 1024


async def test_rate_limiter_uses_rightmost_xff_and_throttles_public_tools(
    tmp_path: Path, monkeypatch
) -> None:
    assert (
        RateLimitAndPayloadMiddleware._resolve_rate_limit_key(
            {"client": ("10.0.0.1", 1234)},
            {b"x-forwarded-for": b"1.1.1.1, 203.0.113.55"},
        )
        == "ip:203.0.113.55"
    )

    monkeypatch.setenv("TOOLS_RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()
    try:
        async with open_test_client(tmp_path, name="tools_rl.db") as client:
            for _ in range(2):
                ok = await client.post(
                    "/api/v1/tools/humanize",
                    headers={"X-Forwarded-For": "9.9.9.9, 198.51.100.4"},
                    json={"text": "Delve into seamless growth.", "tone": "casual"},
                )
                assert ok.status_code == 200
            # Spoofing leftmost XFF must still share the rightmost proxy IP bucket and hit 429
            blocked = await client.post(
                "/api/v1/tools/humanize",
                headers={"X-Forwarded-For": "8.8.8.8, 198.51.100.4"},
                json={"text": "Delve into seamless growth.", "tone": "casual"},
            )
            assert blocked.status_code == 429
    finally:
        get_settings.cache_clear()


def test_html_analyzer_flags_seo_technical_and_geo_gaps() -> None:
    html = """
    <html>
      <head>
        <title>Short</title>
        <script src="/blocking.js"></script>
      </head>
      <body>
        <img src="/hero.png" />
        <p>Minimal body text.</p>
      </body>
    </html>
    """
    robots = "User-agent: GPTBot\nDisallow: /\n"
    result = analyze_html_document(
        url="https://creator.example.com/",
        html=html,
        ttfb_ms=950.0,
        robots_txt=robots,
        sitemap_xml=None,
        llms_txt=None,
    )

    codes = {i["code"] for i in result["issues"]}
    assert result["seo_score"] < 70
    assert result["geo_score"] < 50
    assert result["technical_score"] < 70
    assert {"missing_meta_description", "missing_h1", "missing_canonical", "missing_llms_txt", "ai_bots_blocked"} <= codes
    assert "GPTBot" in result["summary"]["blocked_ai_bots"]


async def test_free_creator_seo_tools_endpoints(tmp_path: Path) -> None:
    async with open_test_client(tmp_path) as client:
        # 1. llms.txt generator
        llms_resp = await client.post(
            "/api/v1/tools/llms-txt",
            json={
                "base_origin": "https://brahmastra.dev",
                "site_title": "Brahmastra Studio",
                "site_description": "Creator marketing intelligence",
                "pages": [{"url": "https://brahmastra.dev/pricing", "title": "Pricing", "summary": "Plans starting at $19"}],
            },
        )
        assert llms_resp.status_code == 200
        assert "# Brahmastra Studio" in llms_resp.json()["llms_txt"]

        # 2. robots.txt generator
        robots_resp = await client.post(
            "/api/v1/tools/robots-txt",
            json={"base_origin": "https://brahmastra.dev", "allow_ai_bots": True},
        )
        assert robots_resp.status_code == 200
        assert "Sitemap: https://brahmastra.dev/sitemap.xml" in robots_resp.json()["robots_txt"]
        assert "User-agent: GPTBot" in robots_resp.json()["robots_txt"]

        # 3. sitemap.xml generator deduplicates & drops external links
        sitemap_resp = await client.post(
            "/api/v1/tools/sitemap-xml",
            json={
                "base_origin": "https://brahmastra.dev",
                "urls": [
                    "https://brahmastra.dev/blog?utm_source=x",
                    "https://brahmastra.dev/blog#top",
                    "https://external.example.org/ignored",
                ],
            },
        )
        assert sitemap_resp.status_code == 200
        xml = sitemap_resp.json()["sitemap_xml"]
        assert xml.count("<loc>https://brahmastra.dev/blog</loc>") == 1
        assert "external.example.org" not in xml

        # 4. Meta description generator
        meta_resp = await client.post(
            "/api/v1/tools/meta-description",
            json={"topic": "YouTube SEO Research", "keywords": ["video hooks", "retention"], "tone": "persuasive"},
        )
        assert meta_resp.status_code == 200
        assert len(meta_resp.json()["variants"]) == 3

        # 5. Schema JSON-LD generator (VideoObject validation)
        schema_bad = await client.post(
            "/api/v1/tools/schema-jsonld",
            json={"schema_type": "VideoObject", "fields": {"name": "How to audit SEO"}},
        )
        assert schema_bad.status_code == 200
        assert schema_bad.json()["valid"] is False
        assert "uploadDate" in schema_bad.json()["missing_required_fields"]

        schema_good = await client.post(
            "/api/v1/tools/schema-jsonld",
            json={
                "schema_type": "VideoObject",
                "fields": {
                    "name": "How to audit SEO",
                    "description": "Complete walkthrough",
                    "thumbnailUrl": "https://brahmastra.dev/thumb.jpg",
                    "uploadDate": "2026-12-04",
                },
                "wrap_script_tag": True,
            },
        )
        assert schema_good.status_code == 200
        assert schema_good.json()["valid"] is True
        assert '<script type="application/ld+json">' in schema_good.json()["output"]

        # 6. UTM Builder with GA4 normalization & CSV export
        utm_resp = await client.post(
            "/api/v1/tools/utm-builder",
            json={
                "items": [
                    {
                        "base_url": "https://brahmastra.dev/launch",
                        "preset": "youtube_organic",
                        "utm_campaign": "December Creator Launch",
                    }
                ]
            },
        )
        assert utm_resp.status_code == 200
        link = utm_resp.json()["links"][0]
        assert "utm_source=youtube" in link["final_url"]
        assert "utm_medium=video" in link["final_url"]
        assert "utm_campaign=december-creator-launch" in link["final_url"]
        assert "final_url,utm_source" in utm_resp.json()["csv_export"]

        # 7. AI Humanizer cleanup
        hum_resp = await client.post(
            "/api/v1/tools/humanize",
            json={
                "text": "In today's fast-paced world, let us delve into how to unlock the power of seamless video growth.",
                "tone": "casual",
            },
        )
        assert hum_resp.status_code == 200
        rewritten = hum_resp.json()["rewritten_text"].lower()
        assert "delve into" not in rewritten
        assert "unlock the power of" not in rewritten

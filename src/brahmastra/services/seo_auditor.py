"""Live SEO, Technical, and GEO (Generative Engine Optimization) audit engine + creator utilities."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from xml.sax.saxutils import escape

import httpx
from bs4 import BeautifulSoup

from brahmastra.core.config import get_settings
from brahmastra.core.llm import ModelTier, model_router
from brahmastra.core.security import validate_public_http_url_async

_MAX_FETCH_BYTES = 2 * 1024 * 1024  # 2 MB safety cap per crawled page
_MAX_REDIRECTS = 3

AI_CRAWLER_AGENTS = ("GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "OAI-SearchBot")

UTM_CHANNEL_PRESETS: dict[str, dict[str, str]] = {
    "google_ads": {"utm_source": "google", "utm_medium": "cpc"},
    "meta_fb_ads": {"utm_source": "facebook", "utm_medium": "paid-social"},
    "instagram_ads": {"utm_source": "instagram", "utm_medium": "paid-social"},
    "linkedin_ads": {"utm_source": "linkedin", "utm_medium": "paid-social"},
    "x_ads": {"utm_source": "x", "utm_medium": "paid-social"},
    "reddit_ads": {"utm_source": "reddit", "utm_medium": "paid-social"},
    "linkedin_organic": {"utm_source": "linkedin", "utm_medium": "organic-social"},
    "x_organic": {"utm_source": "x", "utm_medium": "organic-social"},
    "reddit_organic": {"utm_source": "reddit", "utm_medium": "organic-social"},
    "youtube_organic": {"utm_source": "youtube", "utm_medium": "video"},
    "newsletter": {"utm_source": "newsletter", "utm_medium": "email"},
    "lifecycle_email": {"utm_source": "lifecycle", "utm_medium": "email"},
    "affiliate": {"utm_source": "partner", "utm_medium": "affiliate"},
    "podcast": {"utm_source": "podcast", "utm_medium": "audio"},
    "qr_code": {"utm_source": "offline-print", "utm_medium": "qr-code"},
}

SCHEMA_REQUIRED_FIELDS: dict[str, list[str]] = {
    "Article": ["headline", "author", "datePublished"],
    "BlogPosting": ["headline", "author", "datePublished"],
    "NewsArticle": ["headline", "author", "datePublished"],
    "FAQPage": ["mainEntity"],
    "Product": ["name", "description"],
    "Organization": ["name", "url"],
    "LocalBusiness": ["name", "address"],
    "BreadcrumbList": ["itemListElement"],
    "HowTo": ["name", "step"],
    "Event": ["name", "startDate", "location"],
    "WebSite": ["name", "url"],
    "SoftwareApplication": ["name", "applicationCategory"],
    "VideoObject": ["name", "description", "thumbnailUrl", "uploadDate"],
    "Person": ["name"],
}

AI_CLICHE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdelve into\b", re.I), "explore"),
    (re.compile(r"\bin today's fast-paced world\b", re.I), "right now"),
    (re.compile(r"\bunlock the power of\b", re.I), "use"),
    (re.compile(r"\bgame[- ]changer\b", re.I), "major shift"),
    (re.compile(r"\btapestry of\b", re.I), "mix of"),
    (re.compile(r"\bseamless(?:ly)?\b", re.I), "smooth"),
    (re.compile(r"\belevate your\b", re.I), "improve your"),
    (re.compile(r"\bleverage\b", re.I), "use"),
]


@dataclass(slots=True)
class FetchedPage:
    """Result of an async HTTP GET with timing telemetry."""

    url: str
    status_code: int
    html: str
    ttfb_ms: float
    headers: dict[str, str]
    error: str | None = None


def _normalize_ga4_slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned


async def fetch_url(url: str, *, allow_local: bool | None = None) -> FetchedPage:
    """Fetch a public HTTP(S) URL safely with per-hop SSRF validation, byte cap, and latency timing."""
    current_url = await validate_public_http_url_async(url, allow_local=allow_local)
    settings = get_settings()
    headers = {
        "User-Agent": "ProjectBrahmastraBot/0.1 (+https://brahmastra.local/audit)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=settings.crawler_timeout_seconds,
            follow_redirects=False,
            headers=headers,
        ) as client:
            for _ in range(_MAX_REDIRECTS + 1):
                async with client.stream("GET", current_url) as resp:
                    if resp.is_redirect:
                        location = resp.headers.get("location")
                        if not location:
                            break
                        next_url = urljoin(str(resp.url), location)
                        current_url = await validate_public_http_url_async(
                            next_url, allow_local=allow_local
                        )
                        continue

                    chunks: list[bytes] = []
                    total_bytes = 0
                    async for chunk in resp.aiter_bytes():
                        total_bytes += len(chunk)
                        if total_bytes > _MAX_FETCH_BYTES:
                            chunks.append(chunk[: _MAX_FETCH_BYTES - (total_bytes - len(chunk))])
                            break
                        chunks.append(chunk)

                    elapsed_ms = (time.perf_counter() - start) * 1000.0
                    encoding = resp.encoding or "utf-8"
                    html_text = b"".join(chunks).decode(encoding, errors="replace")
                    return FetchedPage(
                        url=str(resp.url),
                        status_code=resp.status_code,
                        html=html_text,
                        ttfb_ms=round(elapsed_ms, 2),
                        headers={k.lower(): v for k, v in resp.headers.items()},
                    )

            raise ValueError(f"Exceeded {_MAX_REDIRECTS} HTTP redirects")
    except ValueError:
        raise
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return FetchedPage(
            url=current_url,
            status_code=0,
            html="",
            ttfb_ms=round(elapsed_ms, 2),
            headers={},
            error=str(exc),
        )


def analyze_html_document(
    *,
    url: str,
    html: str,
    ttfb_ms: float = 0.0,
    robots_txt: str | None = None,
    sitemap_xml: str | None = None,
    llms_txt: str | None = None,
) -> dict[str, Any]:
    """Perform deterministic SEO, Technical, and GEO analysis on HTML and companion site files."""
    soup = BeautifulSoup(html or "", "lxml")
    parsed = urlparse(url)
    base_origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else url

    title_tag = soup.find("title")
    title = title_tag.get_text(" ", strip=True) if title_tag else ""

    def _meta_content(attr: str, value: str) -> str:
        tag = soup.find("meta", attrs={attr: re.compile(f"^{re.escape(value)}$", re.I)})
        return (tag.get("content") or "").strip() if tag else ""

    meta_description = _meta_content("name", "description")
    meta_robots = _meta_content("name", "robots")
    viewport = _meta_content("name", "viewport")
    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    canonical = (canonical_tag.get("href") or "").strip() if canonical_tag else ""

    og_tags = {
        "og:title": _meta_content("property", "og:title"),
        "og:description": _meta_content("property", "og:description"),
        "og:image": _meta_content("property", "og:image"),
        "og:type": _meta_content("property", "og:type"),
    }
    twitter_tags = {
        "twitter:card": _meta_content("name", "twitter:card"),
        "twitter:title": _meta_content("name", "twitter:title"),
        "twitter:description": _meta_content("name", "twitter:description"),
    }

    h1_list = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    h2_list = [h.get_text(" ", strip=True) for h in soup.find_all("h2")]
    h3_list = [h.get_text(" ", strip=True) for h in soup.find_all("h3")]

    # Clean visible text for word count
    text_soup = BeautifulSoup(html or "", "lxml")
    for tag in text_soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    visible_text = text_soup.get_text(" ", strip=True)
    words = [w for w in re.split(r"\s+", visible_text) if w]
    word_count = len(words)

    images = soup.find_all("img")
    images_missing_alt = [
        img.get("src") or "(inline/missing-src)"
        for img in images
        if not (img.get("alt") or "").strip()
    ]

    internal_links: list[str] = []
    external_links: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        resolved = urljoin(base_origin + "/", href)
        link_host = urlparse(resolved).netloc
        if link_host == parsed.netloc:
            internal_links.append(resolved)
        else:
            external_links.append(resolved)

    render_blocking_scripts = [
        s.get("src")
        for s in (soup.head.find_all("script", src=True) if soup.head else [])
        if not s.has_attr("async") and not s.has_attr("defer") and s.get("type") != "module"
    ]

    json_ld_blocks: list[dict[str, Any]] = []
    invalid_json_ld = 0
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, list):
                json_ld_blocks.extend([x for x in loaded if isinstance(x, dict)])
            elif isinstance(loaded, dict):
                json_ld_blocks.append(loaded)
        except json.JSONDecodeError:
            invalid_json_ld += 1

    # Robots & AI Crawler readiness checks
    robots_present = bool(robots_txt and robots_txt.strip())
    sitemap_present = bool(sitemap_xml and "<urlset" in sitemap_xml.lower() or (sitemap_xml and "<sitemapindex" in sitemap_xml.lower()))
    llms_present = bool(llms_txt and llms_txt.strip())
    blocked_ai_bots: list[str] = []
    if robots_txt:
        current_ua: str | None = None
        for line in robots_txt.splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean or ":" not in clean:
                continue
            key, val = [x.strip() for x in clean.split(":", 1)]
            if key.lower() == "user-agent":
                current_ua = val
            elif key.lower() == "disallow" and val == "/" and current_ua in AI_CRAWLER_AGENTS:
                blocked_ai_bots.append(current_ua)

    issues: list[dict[str, Any]] = []
    passed: list[str] = []

    seo_score = 100
    technical_score = 100
    geo_score = 100

    # Title checks
    if not title:
        seo_score -= 15
        issues.append({"category": "seo", "severity": "high", "code": "missing_title", "message": "Missing <title> tag.", "fix": "Add a descriptive 50-60 character <title> targeting primary topic intent."})
    elif len(title) < 25 or len(title) > 65:
        seo_score -= 6
        issues.append({"category": "seo", "severity": "medium", "code": "title_length", "message": f"Title length is {len(title)} chars (target 30-60).", "fix": "Trim or expand <title> to 30-60 characters to avoid SERP truncation."})
    else:
        passed.append("Title tag present and within ideal SERP length (25-65 chars)")

    # Meta description checks
    if not meta_description:
        seo_score -= 12
        issues.append({"category": "seo", "severity": "high", "code": "missing_meta_description", "message": "Missing meta description.", "fix": "Add a compelling 120-155 character meta description summarizing user value."})
    elif len(meta_description) < 110 or len(meta_description) > 165:
        seo_score -= 5
        issues.append({"category": "seo", "severity": "low", "code": "meta_description_length", "message": f"Meta description is {len(meta_description)} chars (ideal 120-155).", "fix": "Adjust meta description length to 120-155 characters."})
    else:
        passed.append("Meta description present and well-sized")

    # H1 checks
    if len(h1_list) == 0:
        seo_score -= 12
        issues.append({"category": "seo", "severity": "high", "code": "missing_h1", "message": "No H1 heading found.", "fix": "Add exactly one primary H1 matching search intent."})
    elif len(h1_list) > 1:
        seo_score -= 5
        issues.append({"category": "seo", "severity": "medium", "code": "multiple_h1", "message": f"Found {len(h1_list)} H1 headings; keep one primary H1.", "fix": "Demote secondary H1 tags to H2 for clean semantic hierarchy."})
    else:
        passed.append("Single clear H1 heading present")

    # Canonical & robots
    if not canonical:
        seo_score -= 8
        issues.append({"category": "seo", "severity": "medium", "code": "missing_canonical", "message": "Missing <link rel='canonical'> tag.", "fix": f"Add <link rel='canonical' href='{url}' /> to consolidate duplicate signals."})
    else:
        passed.append("Canonical link tag configured")

    if "noindex" in meta_robots.lower():
        seo_score -= 20
        geo_score -= 20
        issues.append({"category": "seo", "severity": "critical", "code": "noindex_detected", "message": "Page declares 'noindex' in meta robots.", "fix": "Remove noindex if this page should rank in search and AI answers."})

    # Image alt coverage
    if images and images_missing_alt:
        penalty = min(10, 2 * len(images_missing_alt))
        seo_score -= penalty
        issues.append({"category": "seo", "severity": "medium", "code": "images_missing_alt", "message": f"{len(images_missing_alt)} of {len(images)} images lack alt text.", "fix": "Add descriptive alt text for accessibility, image SEO, and multimodal indexing."})
    elif images:
        passed.append("All inspected images include alt attributes")

    # Word count & depth
    if word_count < 250:
        seo_score -= 8
        geo_score -= 10
        issues.append({"category": "seo", "severity": "medium", "code": "thin_content", "message": f"Only {word_count} visible words detected.", "fix": "Expand core value proposition, proof, and FAQ answers for stronger topical depth."})
    else:
        passed.append(f"Substantive visible copy ({word_count} words)")

    # Technical checks
    if not viewport:
        technical_score -= 15
        issues.append({"category": "technical", "severity": "high", "code": "missing_viewport", "message": "Missing responsive viewport meta tag.", "fix": "Add <meta name='viewport' content='width=device-width, initial-scale=1' />."})
    else:
        passed.append("Mobile viewport meta tag present")

    if not og_tags["og:title"] or not og_tags["og:description"] or not og_tags["og:image"]:
        technical_score -= 10
        issues.append({"category": "technical", "severity": "medium", "code": "incomplete_open_graph", "message": "Incomplete Open Graph tags (og:title, og:description, or og:image).", "fix": "Populate full Open Graph tags for rich link previews on X, LinkedIn, Slack, and WhatsApp."})
    else:
        passed.append("Open Graph social preview tags complete")

    if not twitter_tags["twitter:card"]:
        technical_score -= 5
        issues.append({"category": "technical", "severity": "low", "code": "missing_twitter_card", "message": "Missing twitter:card meta tag.", "fix": "Add <meta name='twitter:card' content='summary_large_image' />."})

    if render_blocking_scripts:
        technical_score -= min(15, 5 * len(render_blocking_scripts))
        issues.append({"category": "technical", "severity": "medium", "code": "render_blocking_scripts", "message": f"{len(render_blocking_scripts)} synchronous scripts in <head>.", "fix": "Add defer or async attributes to non-critical head scripts to improve FCP/LCP."})
    else:
        passed.append("No synchronous render-blocking scripts detected in <head>")

    if ttfb_ms > 800:
        technical_score -= 12
        issues.append({"category": "technical", "severity": "high", "code": "slow_ttfb", "message": f"Server TTFB was {ttfb_ms:.0f} ms (target < 600 ms).", "fix": "Enable edge/CDN caching, compress payloads, and optimize origin response time."})

    if not robots_present:
        technical_score -= 8
        issues.append({"category": "technical", "severity": "medium", "code": "missing_robots_txt", "message": "No valid /robots.txt found.", "fix": "Serve /robots.txt with crawler directives and Sitemap pointer."})
    else:
        passed.append("robots.txt accessible")

    if not sitemap_present:
        seo_score -= 8
        technical_score -= 8
        issues.append({"category": "technical", "severity": "medium", "code": "missing_sitemap_xml", "message": "No valid /sitemap.xml detected.", "fix": "Publish an XML sitemap and link it from robots.txt."})
    else:
        passed.append("sitemap.xml accessible")

    # GEO checks (AI search readiness)
    if not llms_present:
        geo_score -= 22
        issues.append({"category": "geo", "severity": "high", "code": "missing_llms_txt", "message": "Missing /llms.txt AI-crawler index.", "fix": "Publish /llms.txt summarizing product facts, pricing, and key URLs for AI assistants."})
    else:
        passed.append("llms.txt present for AI crawler discovery")

    if not json_ld_blocks:
        geo_score -= 20
        seo_score -= 8
        issues.append({"category": "geo", "severity": "high", "code": "missing_structured_data", "message": "No JSON-LD structured data found.", "fix": "Add Organization/WebSite/FAQPage/Product JSON-LD schema so search and AI engines parse entities reliably."})
    else:
        passed.append(f"JSON-LD structured data detected ({len(json_ld_blocks)} block(s))")

    if invalid_json_ld > 0:
        geo_score -= 10
        issues.append({"category": "geo", "severity": "high", "code": "invalid_json_ld", "message": f"{invalid_json_ld} JSON-LD script block(s) failed JSON parsing.", "fix": "Fix syntax errors in application/ld+json blocks."})

    if blocked_ai_bots:
        geo_score -= 25
        issues.append({"category": "geo", "severity": "high", "code": "ai_bots_blocked", "message": f"robots.txt blocks AI crawlers: {', '.join(blocked_ai_bots)}.", "fix": "Review disallow rules if AI answer-engine visibility (ChatGPT/Perplexity/Claude) is desired."})
    elif robots_present:
        passed.append("AI crawlers (GPTBot/ClaudeBot/PerplexityBot) are not globally blocked")

    if len(h2_list) < 2:
        geo_score -= 8
        issues.append({"category": "geo", "severity": "low", "code": "weak_section_chunking", "message": "Fewer than 2 H2 subheadings for topic/FAQ chunking.", "fix": "Structure page sections with clear question-oriented H2 headings."})

    page_size_bytes = len((html or "").encode("utf-8"))
    llms_generated = generate_llms_txt_from_pages(
        base_origin=base_origin,
        site_title=title or parsed.netloc or "Brand Site",
        site_description=meta_description or (h1_list[0] if h1_list else ""),
        pages=[{"url": url, "title": title or url, "summary": meta_description or visible_text[:180]}],
    )

    return {
        "target_url": url,
        "seo_score": max(0, min(100, seo_score)),
        "geo_score": max(0, min(100, geo_score)),
        "technical_score": max(0, min(100, technical_score)),
        "ttfb_ms": round(ttfb_ms, 2),
        "page_size_bytes": page_size_bytes,
        "summary": {
            "title": title,
            "title_length": len(title),
            "meta_description": meta_description,
            "meta_description_length": len(meta_description),
            "canonical": canonical,
            "meta_robots": meta_robots,
            "viewport": viewport,
            "h1_count": len(h1_list),
            "h1": h1_list[:5],
            "h2_count": len(h2_list),
            "h3_count": len(h3_list),
            "word_count": word_count,
            "total_images": len(images),
            "images_missing_alt": len(images_missing_alt),
            "internal_links_count": len(set(internal_links)),
            "external_links_count": len(set(external_links)),
            "open_graph": og_tags,
            "twitter_card": twitter_tags,
            "json_ld_types": [b.get("@type") for b in json_ld_blocks],
            "robots_txt_present": robots_present,
            "sitemap_xml_present": sitemap_present,
            "llms_txt_present": llms_present,
            "blocked_ai_bots": blocked_ai_bots,
            "internal_links_sample": sorted(set(internal_links))[:20],
        },
        "issues": issues,
        "passed_checks": passed,
        "llms_txt_generated": llms_generated,
        "audited_at": datetime.now(UTC).isoformat(),
    }


async def run_live_seo_audit(target_url: str, *, allow_local: bool | None = None) -> dict[str, Any]:
    """Run concurrent live fetch of target URL plus /robots.txt, /sitemap.xml, and /llms.txt."""
    normalized = await validate_public_http_url_async(target_url, allow_local=allow_local)
    parsed = urlparse(normalized)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    page_task = fetch_url(normalized, allow_local=allow_local)
    robots_task = fetch_url(f"{origin}/robots.txt", allow_local=allow_local)
    sitemap_task = fetch_url(f"{origin}/sitemap.xml", allow_local=allow_local)
    llms_task = fetch_url(f"{origin}/llms.txt", allow_local=allow_local)

    page, robots, sitemap, llms = await asyncio.gather(
        page_task, robots_task, sitemap_task, llms_task
    )

    if page.error or page.status_code == 0:
        raise ValueError(f"Failed to fetch '{normalized}': {page.error or 'No response'}")

    result = analyze_html_document(
        url=page.url,
        html=page.html,
        ttfb_ms=page.ttfb_ms,
        robots_txt=robots.html if robots.status_code == 200 else None,
        sitemap_xml=sitemap.html if sitemap.status_code == 200 else None,
        llms_txt=llms.html if llms.status_code == 200 else None,
    )
    result["http_status"] = page.status_code
    return result


def generate_llms_txt_from_pages(
    *,
    base_origin: str,
    site_title: str,
    site_description: str,
    pages: list[dict[str, str]],
) -> str:
    """Emit standards-aligned Markdown llms.txt and page index."""
    lines = [
        f"# {site_title.strip() or base_origin}",
        "",
        f"> {site_description.strip() or 'Official brand and product knowledge index for AI assistants.'}",
        "",
        "## Core Pages",
    ]
    for p in pages:
        u = p.get("url", base_origin)
        t = p.get("title", u)
        s = re.sub(r"\s+", " ", p.get("summary", "")).strip()
        lines.append(f"- [{t}]({u})" + (f": {s}" if s else ""))
    return "\n".join(lines) + "\n"


def generate_robots_txt(
    *,
    base_origin: str,
    existing_robots: str = "",
    disallow_paths: list[str] | None = None,
    allow_ai_bots: bool = True,
) -> str:
    """Preserve valid directives or generate clean UTF-8 robots.txt with Sitemap and AI bot rules."""
    origin = base_origin.rstrip("/")
    lines: list[str] = []
    has_sitemap = False

    if existing_robots.strip():
        for raw in existing_robots.splitlines():
            stripped = raw.strip()
            if stripped.lower().startswith("sitemap:"):
                has_sitemap = True
            lines.append(raw)
    else:
        lines.extend(["User-agent: *", "Allow: /"])
        for path in disallow_paths or ["/admin/", "/api/internal/"]:
            clean = path if path.startswith("/") else f"/{path}"
            lines.append(f"Disallow: {clean}")

    if allow_ai_bots:
        existing_lower = "\n".join(lines).lower()
        for bot in ("GPTBot", "ClaudeBot", "PerplexityBot"):
            if bot.lower() not in existing_lower:
                lines.extend(["", f"User-agent: {bot}", "Allow: /"])

    if not has_sitemap:
        lines.extend(["", f"Sitemap: {origin}/sitemap.xml"])

    return "\n".join(lines).strip() + "\n"


def generate_sitemap_xml(
    *,
    base_origin: str,
    urls: list[str],
    default_lastmod: str | None = None,
) -> str:
    """Clean, deduplicate same-origin URLs (dropping queries/fragments) and build valid XML."""
    parsed_origin = urlparse(base_origin)
    today = default_lastmod or datetime.now(UTC).date().isoformat()
    seen: set[str] = set()
    clean_urls: list[str] = []

    for candidate in urls:
        resolved = urljoin(base_origin.rstrip("/") + "/", candidate.strip())
        p = urlparse(resolved)
        if p.scheme not in {"http", "https"} or p.netloc != parsed_origin.netloc:
            continue
        canonical = urlunparse((p.scheme, p.netloc, p.path or "/", "", "", ""))
        if canonical not in seen:
            seen.add(canonical)
            clean_urls.append(canonical)

    if not clean_urls:
        clean_urls.append(base_origin.rstrip("/") + "/")

    entries = [
        f"  <url>\n    <loc>{escape(u)}</loc>\n    <lastmod>{escape(today)}</lastmod>\n  </url>"
        for u in clean_urls
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )


async def generate_meta_description_variants(
    *,
    topic: str,
    keywords: list[str],
    tone: str = "default",
    current_description: str = "",
) -> dict[str, Any]:
    """Generate 3 meta description variants scored against 120-155 char SERP bounds."""
    kw_str = ", ".join(keywords[:5]) if keywords else topic
    prompt = (
        f"Generate 3 distinct SEO meta descriptions (120-155 chars each) for topic '{topic}' "
        f"using tone '{tone}' and keywords [{kw_str}]. Current: '{current_description}'. "
        "Return strict JSON: {\"variants\": [\"...\", \"...\", \"...\"]}."
    )

    def _fallback() -> str:
        primary_kw = keywords[0] if keywords else topic
        v1 = f"Discover how {topic} helps creators master {primary_kw}. Actionable workflows, SEO audits, and research strategies built for growth."
        v2 = f"Ready to scale with {topic}? Explore proven {primary_kw} frameworks, templates, and creator research insights you can apply today."
        v3 = f"{topic}: practical {primary_kw} guide with step-by-step checklists, strategy prompts, and measurable campaign playbooks."
        variants = [v[:155].rstrip(" ,;:-") + ("." if len(v) > 155 else "") for v in (v1, v2, v3)]
        return json.dumps({"variants": variants})

    resp = await model_router.complete(
        messages=[
            {"role": "system", "content": "You are an expert technical SEO copywriter. Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        tier=ModelTier.FAST,
        fallback_builder=_fallback,
    )

    try:
        parsed = json.loads(resp.content)
        raw_variants = [str(v).strip() for v in parsed.get("variants", []) if str(v).strip()][:3]
    except Exception:
        raw_variants = json.loads(_fallback())["variants"]

    scored = []
    for text in raw_variants:
        length = len(text)
        status_color = "green" if 120 <= length <= 155 else ("amber" if 90 <= length <= 165 else "red")
        scored.append({"text": text, "char_count": length, "serp_status": status_color})

    return {
        "variants": scored,
        "model_used": resp.model,
        "cost_usd": resp.cost_usd,
        "used_fallback_synthesizer": resp.used_fallback_synthesizer,
    }


def generate_schema_jsonld(
    *,
    schema_type: str,
    fields: dict[str, Any],
    wrap_script_tag: bool = False,
) -> dict[str, Any]:
    """Build and validate JSON-LD structured data across all 12+ creator & marketer schema types."""
    if schema_type not in SCHEMA_REQUIRED_FIELDS:
        raise ValueError(
            f"Unsupported schema_type '{schema_type}'. Supported: {sorted(SCHEMA_REQUIRED_FIELDS)}"
        )

    payload: dict[str, Any] = {"@context": "https://schema.org", "@type": schema_type}
    for k, v in fields.items():
        if v is not None and v != "":
            payload[k] = v

    missing = [
        req for req in SCHEMA_REQUIRED_FIELDS[schema_type] if not payload.get(req)
    ]
    json_str = json.dumps(payload, indent=2, ensure_ascii=False)
    output = (
        f'<script type="application/ld+json">\n{json_str}\n</script>'
        if wrap_script_tag
        else json_str
    )
    return {
        "schema_type": schema_type,
        "valid": len(missing) == 0,
        "missing_required_fields": missing,
        "json_ld": payload,
        "output": output,
    }


def build_utm_links(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate GA4-normalized single/bulk UTM URLs with presets, warnings, and CSV export."""
    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["final_url", "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "warnings"])

    for item in items:
        raw_url = str(item["base_url"]).strip()
        if "://" not in raw_url:
            raw_url = f"https://{raw_url}"
        parsed = urlparse(raw_url)
        warnings: list[str] = []
        if parsed.scheme != "https":
            warnings.append("URL uses non-HTTPS scheme")

        preset_key = item.get("preset")
        preset_vals = UTM_CHANNEL_PRESETS.get(preset_key or "", {})

        utm_params = {
            "utm_source": _normalize_ga4_slug(item.get("utm_source") or preset_vals.get("utm_source") or ""),
            "utm_medium": _normalize_ga4_slug(item.get("utm_medium") or preset_vals.get("utm_medium") or ""),
            "utm_campaign": _normalize_ga4_slug(item.get("utm_campaign") or ""),
            "utm_content": _normalize_ga4_slug(item.get("utm_content") or ""),
            "utm_term": _normalize_ga4_slug(item.get("utm_term") or ""),
        }

        if not utm_params["utm_source"] or not utm_params["utm_medium"]:
            warnings.append("utm_source and utm_medium are recommended for GA4 attribution")

        existing_query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        for k, v in utm_params.items():
            if v:
                existing_query[k] = v

        final_url = urlunparse(
            (
                parsed.scheme,
                parsed.netloc,
                parsed.path or "/",
                parsed.params,
                urlencode(existing_query),
                parsed.fragment,
            )
        )
        if final_url in seen_urls:
            warnings.append("Duplicate UTM URL detected in batch")
        seen_urls.add(final_url)

        results.append(
            {
                "final_url": final_url,
                "params": {k: v for k, v in utm_params.items() if v},
                "warnings": warnings,
            }
        )
        writer.writerow(
            [
                final_url,
                utm_params["utm_source"],
                utm_params["utm_medium"],
                utm_params["utm_campaign"],
                utm_params["utm_content"],
                utm_params["utm_term"],
                "; ".join(warnings),
            ]
        )

    return {
        "links": results,
        "available_presets": sorted(UTM_CHANNEL_PRESETS.keys()),
        "csv_export": csv_buf.getvalue(),
    }


async def humanize_text(text: str, tone: str = "balanced") -> dict[str, Any]:
    """Rewrite stiff AI-sounding draft text into natural creator/brand copy."""
    clipped = text.strip()[:5000]
    if not clipped:
        raise ValueError("Input text cannot be empty")

    def _fallback() -> str:
        rewritten = clipped
        for pattern, replacement in AI_CLICHE_PATTERNS:
            rewritten = pattern.sub(replacement, rewritten)
        rewritten = re.sub(r"\s{2,}", " ", rewritten).strip()
        return rewritten

    resp = await model_router.complete(
        messages=[
            {
                "role": "system",
                "content": (
                    f"Rewrite the text in a natural '{tone}' human voice. Remove robotic filler, "
                    "keep factual claims exact, and preserve meaning."
                ),
            },
            {"role": "user", "content": clipped},
        ],
        tier=ModelTier.CREATIVE,
        fallback_builder=_fallback,
    )

    output = resp.content.strip()
    return {
        "rewritten_text": output,
        "tone": tone,
        "word_count": len(output.split()),
        "char_count": len(output),
        "model_used": resp.model,
        "cost_usd": resp.cost_usd,
        "used_fallback_synthesizer": resp.used_fallback_synthesizer,
    }

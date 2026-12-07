"""Content Creator Video Research Copilot (LangGraph) + Quota-Aware YouTube Adapter."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from brahmastra.core.config import get_settings
from brahmastra.core.database import set_rls_org_context, set_rls_user_context
from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.core.llm import ModelTier, model_router
from brahmastra.models.entities import (
    BrandDocument,
    ChatMessage,
    CreditTransaction,
    KnowledgeSource,
    PerformanceOutcome,
    Workspace,
)
from brahmastra.services.credits import charge_workspace_credits
from brahmastra.services.knowledge_brain import ingest_text_source, search_knowledge_sources

CURATED_VIDEO_FORMATS: list[dict[str, Any]] = [
    {
        "id": "founder-problem-solution",
        "category": "product_launch",
        "format_name": "Problem-Agitate-Demo Launch",
        "best_for": ["X", "YouTube", "LinkedIn"],
        "ideal_duration": "60-120s",
        "structure": ["Painful relatable hook (0-3s)", "Why existing tools break (3-15s)", "Live product workflow demo (15-75s)", "Outcome & clear CTA (75-90s)"],
    },
    {
        "id": "outlier-deep-dive",
        "category": "educational",
        "format_name": "Deep-Dive Breakdown / Teardown",
        "best_for": ["YouTube"],
        "ideal_duration": "8-15 min",
        "structure": ["Curiosity-gap result promise", "Stakes & thesis", "3-5 chronological evidence chapters", "Framework takeaway", "Next video bridge"],
    },
    {
        "id": "contrarian-myth-buster",
        "category": "contrarian",
        "format_name": "Contrarian Myth-Buster",
        "best_for": ["YouTube Shorts", "Instagram Reels", "TikTok", "X"],
        "ideal_duration": "35-60s",
        "structure": ["Challenge common industry advice", "Show verified data/example", "Give replacement rule", "Prompt debate in comments"],
    },
    {
        "id": "before-after-experiment",
        "category": "case_study",
        "format_name": "Before / After Campaign Experiment",
        "best_for": ["YouTube", "LinkedIn"],
        "ideal_duration": "5-10 min",
        "structure": ["Baseline metrics & hypothesis", "Exact changes shipped", "Measured results & failures", "What we would change next"],
    },
    {
        "id": "build-in-public-sprint",
        "category": "behind_the_scenes",
        "format_name": "24-Hour / 7-Day Build Sprint",
        "best_for": ["YouTube", "X", "TikTok"],
        "ideal_duration": "3-8 min",
        "structure": ["Clear deadline constraint", "Obstacle hit mid-build", "Architecture or creative pivot", "Live working reveal"],
    },
    {
        "id": "zero-fluff-tutorial",
        "category": "educational",
        "format_name": "Step-by-Step Zero-Fluff Tutorial",
        "best_for": ["YouTube", "Instagram Reels"],
        "ideal_duration": "4-9 min",
        "structure": ["Show finished outcome in first 5s", "Prerequisites", "3 crisp execution steps", "Common mistakes & downloadable checklist"],
    },
]


class YouTubeResearchClient:
    """Quota-aware YouTube Data API v3 search + workspace cache."""

    SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"

    async def search_videos_with_quota_guard(
        self,
        db: AsyncSession,
        *,
        workspace_id: str,
        query: str,
        max_results: int = 5,
    ) -> dict[str, Any]:
        """Return cached or live YouTube search results while respecting daily 100-call limits."""
        settings = get_settings()
        clean_query = query.strip()
        if not clean_query:
            return {"status": "skipped", "reason": "Empty query", "videos": []}

        # 1. Check workspace KnowledgeSource cache (last 24h) to avoid wasting daily quota
        cutoff = datetime.now(UTC) - timedelta(hours=24)
        cached_rows = (
            await db.execute(
                select(KnowledgeSource).where(
                    KnowledgeSource.workspace_id == workspace_id,
                    KnowledgeSource.source_type == "youtube_search_cache",
                    KnowledgeSource.fetched_at >= cutoff,
                )
            )
        ).scalars().all()
        for row in cached_rows:
            if row.metadata_json.get("query", "").lower() == clean_query.lower():
                return {
                    "status": "cache_hit",
                    "quota_used_today": await self._count_today_calls(db, workspace_id),
                    "videos": row.metadata_json.get("videos", []),
                    "source_id": row.id,
                }

        # 2. Check configured YouTube API key
        if not settings.youtube_api_key.strip():
            return {
                "status": "api_key_missing",
                "reason": (
                    "YOUTUBE_API_KEY is not configured. Live YouTube channel/outlier numbers "
                    "are marked as Unknown / insufficient data; synthesis uses workspace knowledge."
                ),
                "videos": [],
            }

        # 3. Check daily quota budget (default 100 search.list calls/day)
        used_today = await self._count_today_calls(db, workspace_id)
        if used_today >= settings.youtube_daily_search_quota:
            return {
                "status": "quota_exhausted",
                "reason": (
                    f"Daily YouTube search.list budget reached ({used_today}/{settings.youtube_daily_search_quota})."
                ),
                "videos": [],
            }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    self.SEARCH_URL,
                    params={
                        "part": "snippet",
                        "q": clean_query,
                        "type": "video",
                        "order": "relevance",
                        "maxResults": max(1, min(10, max_results)),
                        "key": settings.youtube_api_key,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {
                "status": "fetch_error",
                "reason": f"YouTube Data API lookup failed: {exc}",
                "videos": [],
            }

        videos: list[dict[str, Any]] = []
        summary_lines = [f"YouTube Search Results for '{clean_query}':"]
        for item in data.get("items", []):
            vid_id = item.get("id", {}).get("videoId")
            snip = item.get("snippet", {})
            if not vid_id:
                continue
            video_url = f"https://www.youtube.com/watch?v={vid_id}"
            record = {
                "video_id": vid_id,
                "title": snip.get("title", ""),
                "channel_title": snip.get("channelTitle", ""),
                "published_at": snip.get("publishedAt", ""),
                "description": snip.get("description", ""),
                "url": video_url,
            }
            videos.append(record)
            summary_lines.append(
                f"- {record['title']} by {record['channel_title']} ({record['published_at']}): {record['description'][:160]} [{video_url}]"
            )

        src, _ = await ingest_text_source(
            db,
            workspace_id=workspace_id,
            title=f"YouTube Research Cache: {clean_query}",
            content="\n".join(summary_lines),
            source_type="youtube_search_cache",
            url=None,
            metadata={"query": clean_query, "videos": videos, "quota_units": 100},
        )
        ws_balance = int(
            (
                await db.execute(select(Workspace.credit_balance).where(Workspace.id == workspace_id))
            ).scalar()
            or 0
        )
        db.add(
            CreditTransaction(
                workspace_id=workspace_id,
                user_id=None,
                action_type="youtube_search_api",
                credits_delta=0,
                balance_after=ws_balance,
                cost_usd=0.0,
                model_used="youtube_data_api_v3",
                metadata_json={"query": clean_query, "quota_units": 100},
            )
        )
        await db.flush()
        return {
            "status": "live_fetched",
            "quota_used_today": used_today + 1,
            "videos": videos,
            "source_id": src.id,
        }

    @staticmethod
    async def _count_today_calls(db: AsyncSession, workspace_id: str) -> int:
        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        count_q = select(func.count(CreditTransaction.id)).where(
            CreditTransaction.workspace_id == workspace_id,
            CreditTransaction.action_type == "youtube_search_api",
            CreditTransaction.created_at >= day_start,
        )
        return int((await db.execute(count_q)).scalar() or 0)


youtube_client = YouTubeResearchClient()


class VideoResearchState(TypedDict, total=False):
    """LangGraph state for creator video research and AI CMO chat."""

    workspace_name: str
    creator_niche: str
    primary_platform: str
    brand_audience: str
    mode: str
    user_message: str
    history_summary: str
    brand_docs_summary: str
    citations: list[dict[str, Any]]
    youtube_status: str
    youtube_videos: list[dict[str, Any]]
    recent_lessons: list[str]
    intent: str
    assistant_reply: str
    structured_payload: dict[str, Any]
    evidence_label: str
    missing_data: list[str]
    model_used: str
    cost_usd: float
    latency_ms: float


async def _node_classify_intent(state: VideoResearchState) -> dict[str, Any]:
    msg = (state.get("user_message") or "").lower()
    mode = state.get("mode") or "video_research"

    if mode == "ai_cmo":
        if any(k in msg for k in ("seo", "geo", "audit", "meta", "robots", "sitemap", "llms")):
            intent = "seo_geo_advisor"
        elif any(k in msg for k in ("budget", "offline", "billboard", "event", "print", "channel")):
            intent = "omnichannel_cmo_strategy"
        else:
            intent = "ai_cmo_general"
    elif any(k in msg for k in ("hook", "title", "thumbnail", "ctr")):
        intent = "hook_title_lab"
    elif any(k in msg for k in ("script", "storyboard", "outline", "b-roll", "scene")):
        intent = "script_storyboard"
    elif any(k in msg for k in ("repurpose", "shorts", "reels", "tiktok", "linkedin", "thread")):
        intent = "repurposing"
    elif any(k in msg for k in ("competitor", "outlier", "gap", "trending")):
        intent = "competitor_gap"
    else:
        intent = "topic_discovery"

    return {"intent": intent}


async def _node_synthesize_creator_research(state: VideoResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    intent = state.get("intent", "topic_discovery")
    topic = (state.get("user_message") or "").strip()
    workspace_name = state.get("workspace_name") or "Creator Brand"
    niche = state.get("creator_niche") or "Digital Media & Creators"
    platform = state.get("primary_platform") or "youtube"
    audience = state.get("brand_audience") or "Target creators & marketers"
    citations = state.get("citations") or []
    yt_videos = state.get("youtube_videos") or []
    yt_status = state.get("youtube_status") or "api_key_missing"
    recent_lessons = state.get("recent_lessons") or []

    missing_data: list[str] = []
    if not citations:
        missing_data.append("No workspace knowledge sources matched yet; ingest competitor URLs or transcripts for deeper source grounding.")
    if yt_status == "api_key_missing":
        missing_data.append("Live YouTube Data API metrics unavailable (YOUTUBE_API_KEY unset); competitor view velocity cannot be verified.")

    evidence_label = (
        EvidenceLabel.VERIFIED.value
        if (citations and yt_videos)
        else EvidenceLabel.STRATEGIC_RECOMMENDATION.value
    )

    def _deterministic_payload() -> str:
        short_topic = topic[:90].rstrip(".?!") or niche
        angles = [
            {
                "title": f"Why Most Creators Fail at {short_topic} (And the 3-Step Fix)",
                "angle_type": "Contrarian Myth-Buster",
                "target_audience": audience,
                "hooks": [
                    f"Everyone tells you to optimize {short_topic}—here is why that actually hurts retention.",
                    f"We audited real creator workflows around {short_topic} and found one bottleneck nobody talks about.",
                    f"Stop guessing {short_topic} in 2026: use this 3-part research loop instead.",
                ],
                "retention_beats": [
                    {"beat": "0:00-0:20 Hook & Proof", "goal": "State the counter-intuitive insight and show the outcome upfront."},
                    {"beat": "0:20-2:00 Problem Breakdown", "goal": "Compare generic AI output vs source-grounded research."},
                    {"beat": "2:00-6:00 Step-by-Step Playbook", "goal": "Walk through research -> angle selection -> packaging."},
                    {"beat": "6:00-7:30 Takeaways & CTA", "goal": "Summarize checklist and bridge to next video."},
                ],
                "thumbnail_concept": "Split-screen contrast: crossed-out generic prompt on left vs clean verified workflow result on right (3-word bold overlay).",
                "repurposing_plan": [
                    {"platform": "YouTube Shorts / IG Reels / TikTok", "asset": "45s clip of the myth-busting hook + 1 quick fix"},
                    {"platform": "X / Twitter", "asset": "5-post teardown thread with screenshot proof"},
                    {"platform": "LinkedIn", "asset": "Founder/creator lesson post linking to full breakdown"},
                ],
            },
            {
                "title": f"Step-by-Step {short_topic} Blueprint for {workspace_name}",
                "angle_type": "Zero-Fluff Tutorial",
                "target_audience": audience,
                "hooks": [
                    f"Here is the exact {short_topic} system you can replicate in under 20 minutes.",
                    f"If you are starting from zero on {platform}, build this {short_topic} pipeline first.",
                    f"Watch me turn raw research into a publish-ready {short_topic} brief step by step.",
                ],
                "retention_beats": [
                    {"beat": "0:00-0:15 Result Preview", "goal": "Show finished deliverable immediately."},
                    {"beat": "0:15-3:30 Research & Sources", "goal": "Demonstrate live knowledge ingestion and audience questions."},
                    {"beat": "3:30-6:30 Execution & QA", "goal": "Review checklist, SEO/GEO packaging, and approval gates."},
                ],
                "thumbnail_concept": "Clean checklist card + creator portrait pointing to '3-STEP SYSTEM'.",
                "repurposing_plan": [
                    {"platform": "Newsletter / Blog", "asset": "Written SOP companion with schema markup"},
                    {"platform": "Instagram Carousel", "asset": "5-slide visual framework"},
                ],
            },
            {
                "title": f"I Tested {short_topic} for 30 Days — Honest Results & Next Moves",
                "angle_type": "Before / After Case Study",
                "target_audience": audience,
                "hooks": [
                    f"Here is what actually changed after applying {short_topic} across digital and offline channels.",
                    f"No hype, no fake numbers—let's inspect what worked and what flopped with {short_topic}.",
                    f"Three experiments in {short_topic}: one failed completely, one doubled engagement.",
                ],
                "retention_beats": [
                    {"beat": "0:00-0:25 Hypothesis", "goal": "State starting baseline and constraints."},
                    {"beat": "0:25-4:00 Execution Log", "goal": "Show decisions made and obstacles encountered."},
                    {"beat": "4:00-6:00 Honest Review", "goal": "Share verified outcomes and next iteration."},
                ],
                "thumbnail_concept": "Minimalist experiment timeline arrow with 'DAY 1 -> DAY 30' and honest verdict.",
                "repurposing_plan": [
                    {"platform": "Reddit / Community", "asset": "Value-first breakdown of methodology and lessons (no hard sell)"},
                    {"platform": "Podcast / Audio", "asset": "10-minute Q&A deep dive on failures"},
                ],
            },
        ]

        cite_line = (
            f"Grounded in {len(citations)} workspace source(s)"
            if citations
            else "Generated from workspace brand profile (no matched knowledge sources yet)"
        )
        yt_line = (
            f" and {len(yt_videos)} cached/live YouTube reference(s)."
            if yt_videos
            else "."
        )
        lesson_line = (
            f" Incorporated {len(recent_lessons)} historical performance lesson(s)."
            if recent_lessons
            else ""
        )
        reply_md = (
            f"### Video Content Research Plan ({intent.replace('_', ' ').title()})\n\n"
            f"**Epistemic Status:** `{evidence_label}` — {cite_line}{yt_line}{lesson_line}\n\n"
            f"For **{workspace_name}** (`{platform}`, niche: `{niche}`), I synthesized **3 structured video concepts** "
            f"tailored to your request: *\"{topic[:140]}\"*.\n\n"
            + "\n".join(
                f"{idx}. **{a['title']}** (*{a['angle_type']}*) — Lead hook: *\"{a['hooks'][0]}\"*"
                for idx, a in enumerate(angles, start=1)
            )
            + "\n\nUse `POST /api/v1/videos/concepts` to promote any angle directly into the **Content Brain** production pipeline."
        )
        return json.dumps(
            {
                "answer_md": reply_md,
                "video_angles": angles,
                "youtube_references": yt_videos,
                "assumptions": [
                    f"Primary publishing channel is {platform} with cross-platform repurposing.",
                    "Audience values evidence-backed workflows over unverified hype.",
                ],
                "missing_data": missing_data,
            }
        )

    prompt_context = (
        f"Workspace: {workspace_name} | Niche: {niche} | Platform: {platform} | Audience: {audience}\n"
        f"Mode: {state.get('mode')} | Detected Intent: {intent}\n"
        f"Brand Context:\n{state.get('brand_docs_summary', '')[:2500]}\n\n"
        f"Cited Knowledge Snippets:\n{json.dumps(citations[:4], ensure_ascii=False)}\n\n"
        f"YouTube Findings ({yt_status}):\n{json.dumps(yt_videos[:4], ensure_ascii=False)}\n\n"
        f"Recent Outcome Lessons:\n{json.dumps(recent_lessons[:3], ensure_ascii=False)}\n\n"
        f"Conversation History:\n{state.get('history_summary', '')[:1200]}"
    )

    resp = await model_router.complete(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Project Brahmastra's Content Creator Video Research Copilot & AI CMO. "
                    "Never invent statistics or pretend unverified views exist. Return strict JSON with keys: "
                    "answer_md (string), video_angles (list of 3 objects with title, angle_type, target_audience, "
                    "hooks [3 strings], retention_beats, thumbnail_concept, repurposing_plan), "
                    "assumptions (list of strings), missing_data (list of strings)."
                ),
            },
            {
                "role": "user",
                "content": f"{prompt_context}\n\nCreator Request: {topic}",
            },
        ],
        tier=ModelTier.CREATIVE,
        max_tokens=1800,
        response_format={"type": "json_object"},
        fallback_builder=_deterministic_payload,
    )

    try:
        parsed = json.loads(resp.content)
        answer_md = str(parsed.get("answer_md") or "").strip()
        if not answer_md:
            raise ValueError("Empty answer_md")
    except Exception:
        if not model_router.settings.should_fallback_on_llm_error:
            raise
        parsed = json.loads(_deterministic_payload())
        answer_md = parsed["answer_md"]

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "assistant_reply": answer_md,
        "structured_payload": parsed,
        "evidence_label": evidence_label,
        "missing_data": parsed.get("missing_data", missing_data),
        "model_used": resp.model,
        "cost_usd": resp.cost_usd,
        "latency_ms": latency_ms,
    }


def build_video_research_graph():
    """Compile the LangGraph video research workflow ONCE at application startup."""
    builder = StateGraph(VideoResearchState)
    builder.add_node("classify_intent", _node_classify_intent)
    builder.add_node("synthesize_creator_research", _node_synthesize_creator_research)
    builder.add_edge(START, "classify_intent")
    builder.add_edge("classify_intent", "synthesize_creator_research")
    builder.add_edge("synthesize_creator_research", END)
    return builder.compile()


async def prepare_chat_context(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_message: str,
    mode: str,
    history_messages: list[tuple[str, str]],
    run_youtube_lookup: bool = True,
) -> VideoResearchState:
    """Gather brand docs, cited knowledge snippets, YouTube cache/API, and learning lessons."""
    docs = (
        await db.execute(
            select(BrandDocument).where(BrandDocument.workspace_id == workspace.id)
        )
    ).scalars().all()
    brand_summary = "\n\n".join(
        f"## {d.title} ({d.evidence_label})\n{d.content_md[:600]}" for d in docs
    )

    citations = await search_knowledge_sources(
        db, workspace_id=workspace.id, query=user_message, limit=5
    )

    yt_res: dict[str, Any] = {"status": "skipped", "videos": []}
    if run_youtube_lookup and mode == "video_research":
        yt_res = await youtube_client.search_videos_with_quota_guard(
            db, workspace_id=workspace.id, query=user_message[:120], max_results=5
        )

    outcomes = (
        await db.execute(
            select(PerformanceOutcome)
            .where(PerformanceOutcome.workspace_id == workspace.id)
            .order_by(PerformanceOutcome.recorded_at.desc())
            .limit(3)
        )
    ).scalars().all()
    recent_lessons = [
        lesson
        for out in outcomes
        for lesson in (out.lessons_learned_json or [])
    ]

    history_summary = "\n".join(
        f"{role.upper()}: {text[:350]}" for role, text in history_messages[-6:]
    )

    return VideoResearchState(
        workspace_name=workspace.name,
        creator_niche=workspace.industry,
        primary_platform=workspace.primary_platform,
        brand_audience=workspace.brand_audience,
        mode=mode,
        user_message=user_message,
        history_summary=history_summary,
        brand_docs_summary=brand_summary,
        citations=[c.model_dump() for c in citations],
        youtube_status=yt_res.get("status", "skipped"),
        youtube_videos=yt_res.get("videos", []),
        recent_lessons=recent_lessons,
    )


async def run_video_research_turn(
    compiled_graph: Any,
    state: VideoResearchState,
    *,
    config: dict[str, Any] | None = None,
) -> VideoResearchState:
    """Execute compiled LangGraph video research turn."""
    return await compiled_graph.ainvoke(state, config=config)


async def stream_video_research_events(
    compiled_graph: Any,
    state: VideoResearchState,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    session_id: str | None = None,
    workspace_id: str | None = None,
    organization_id: str | None = None,
    user_id: str | None = None,
    action_type: str = "video_research_turn",
    credits_charged: int = 0,
) -> AsyncIterator[str]:
    """Yield SSE-formatted events, persisting the assistant message or refunding credits on error."""
    yield f"event: status\ndata: {json.dumps({'stage': 'researching_sources', 'citations_found': len(state.get('citations', []))})}\n\n"
    try:
        result = await compiled_graph.ainvoke(state)
    except Exception:
        if session_factory is not None and workspace_id and credits_charged > 0:
            async with session_factory() as err_db:
                await set_rls_user_context(err_db, user_id)
                await set_rls_org_context(err_db, organization_id)
                ws = (
                    await err_db.execute(select(Workspace).where(Workspace.id == workspace_id))
                ).scalar_one_or_none()
                if ws is not None:
                    await charge_workspace_credits(
                        err_db,
                        workspace=ws,
                        user_id=user_id,
                        action_type=f"{action_type}_refund",
                        credits=-credits_charged,
                        model_used="system",
                        metadata={"session_id": session_id, "reason": "stream_error"},
                    )
                    await err_db.commit()
        raise

    if session_factory is not None and session_id:
        async with session_factory() as save_db:
            await set_rls_user_context(save_db, user_id)
            await set_rls_org_context(save_db, organization_id)
            save_db.add(
                ChatMessage(
                    session_id=session_id,
                    role="assistant",
                    content=result.get("assistant_reply", ""),
                    evidence_label=result.get("evidence_label", "Strategic recommendation"),
                    citations_json=result.get("citations", []),
                    structured_payload_json=result.get("structured_payload", {}),
                    model_used=result.get("model_used", "deterministic-local-synthesizer"),
                    cost_usd=float(result.get("cost_usd") or 0.0),
                    latency_ms=float(result.get("latency_ms") or 0.0),
                    credits_charged=credits_charged,
                )
            )
            await save_db.commit()

    yield f"event: citations\ndata: {json.dumps({'citations': result.get('citations', [])})}\n\n"

    reply = result.get("assistant_reply", "")
    # Stream answer in crisp semantic chunks
    words = reply.split(" ")
    chunk_size = 18
    for i in range(0, len(words), chunk_size):
        piece = " ".join(words[i : i + chunk_size])
        if i + chunk_size < len(words):
            piece += " "
        yield f"event: chunk\ndata: {json.dumps({'delta': piece})}\n\n"

    yield (
        "event: complete\ndata: "
        + json.dumps(
            {
                "evidence_label": result.get("evidence_label"),
                "structured_payload": result.get("structured_payload", {}),
                "missing_data": result.get("missing_data", []),
                "model_used": result.get("model_used"),
                "cost_usd": result.get("cost_usd", 0.0),
                "latency_ms": result.get("latency_ms", 0.0),
            }
        )
        + "\n\n"
    )

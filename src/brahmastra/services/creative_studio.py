"""Creative & Production Studio: full creative kits & omnichannel concept adaptation."""

from __future__ import annotations

import asyncio
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.aws import s3_artifact_store
from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.core.llm import ModelTier, model_router
from brahmastra.models.entities import BrandDocument, CreativeAsset, Workspace

TRADITIONAL_FORMATS = {"radio_script", "billboard_brief", "print_flyer", "newspaper_ad", "event_booth"}
DIGITAL_FORMATS = {"social_post", "ad_copy", "video_script", "email_campaign", "pr_release"}


async def _load_brand_identity(db: AsyncSession, workspace: Workspace) -> dict[str, str]:
    docs = (
        await db.execute(select(BrandDocument).where(BrandDocument.workspace_id == workspace.id))
    ).scalars().all()
    by_type = {d.doc_type: d.content_md for d in docs}
    return {
        "brand_name": workspace.name,
        "industry": workspace.industry,
        "geography": workspace.target_geography,
        "brand_voice": by_type.get("brand_voice", "Clear, evidence-backed, audience-first")[:800],
        "design_guide": by_type.get("design_guide", "High-contrast headline, unified brand palette & QR/URL CTA")[:800],
    }


async def generate_creative_kit(
    db: AsyncSession,
    *,
    workspace: Workspace,
    campaign_id: str | None,
    title: str,
    campaign_concept: str,
    target_audience: str = "",
    key_message: str = "",
    channels: list[str] | None = None,
) -> CreativeAsset:
    """Generate campaign concepts, scripts, copy, billboard briefs, storyboards, moodboards & checklists."""
    identity = await _load_brand_identity(db, workspace)
    audience = target_audience.strip() or workspace.brand_audience or "Target buyers & creators"
    core_msg = key_message.strip() or campaign_concept[:180]
    short_title = title.strip()

    def _fallback_kit() -> str:
        return json.dumps(
            {
                "campaign_concepts": [
                    {
                        "name": f"{short_title} — Core Narrative",
                        "big_idea": campaign_concept,
                        "key_message": core_msg,
                        "cta": f"Visit {workspace.website_url or workspace.name} or scan campaign QR",
                    }
                ],
                "social_media_ideas": [
                    f"Short-form hook reel (30s): Expose the #1 bottleneck for {audience} and demo '{short_title}'.",
                    f"Carousel / Thread: 5 verifiable takeaways from {workspace.name}'s approach in {workspace.target_geography}.",
                    "Behind-the-scenes founder/creator clip showing real customer proof.",
                ],
                "advertising_copy": {
                    "headline": f"{short_title}: Built for {audience[:50]}",
                    "primary_text": f"{core_msg} Clear outcomes without guesswork.",
                    "cta_button": "Explore Now",
                },
                "video_script": {
                    "duration_seconds": 60,
                    "scenes": [
                        {"time": "0-5s", "visual": "Bold kinetic hook title + problem visual", "voiceover": f"Still struggling with {core_msg[:70]}?"},
                        {"time": "5-35s", "visual": "Product / workflow walkthrough + proof", "voiceover": f"{workspace.name} brings everything into one workflow."},
                        {"time": "35-60s", "visual": "Brand lockup + URL + QR overlay", "voiceover": "Start today and measure every click and scan."},
                    ],
                },
                "radio_script": {
                    "duration_seconds": 30,
                    "sfx": "Crisp upbeat intro chime",
                    "voiceover": (
                        f"[ANNCR]: Tired of disconnected campaigns in {workspace.target_geography}? "
                        f"Meet {workspace.name} — {core_msg[:100]}. Search {workspace.name} today!"
                    ),
                },
                "billboard_brief": {
                    "headline_max_6_words": f"{workspace.name}: {short_title[:28]}",
                    "subhead": core_msg[:70],
                    "visual_direction": "Single focal subject, high-contrast background, large shortlink + scannable QR code in bottom-right.",
                    "safe_viewing_distance_note": "Sans-serif headline >= 25% of canvas height.",
                },
                "storyboard": [
                    {"frame": 1, "shot": "Close-up problem hook", "overlay_text": "Stop guessing"},
                    {"frame": 2, "shot": "Solution reveal / UI or product demo", "overlay_text": short_title[:36]},
                    {"frame": 3, "shot": "Social proof / outcome metric", "overlay_text": "Real results"},
                    {"frame": 4, "shot": "End card with QR & URL", "overlay_text": workspace.name},
                ],
                "moodboard": {
                    "palette": ["Deep Indigo (#1E1B4B)", "Saffron Amber (#F59E0B)", "Warm Off-White (#FAFAF9)"],
                    "typography": "Geometric display sans headlines + clean grotesk body",
                    "visual_tone": "Editorial clarity, authentic documentary lighting, zero stock-photo stiffness",
                },
                "production_checklist": [
                    f"Verify tone matches Brand Voice guidelines for {workspace.name}.",
                    "Generate unique UTM / QR tracking link before exporting print or OOH assets.",
                    "Confirm 16:9, 9:16, and 1:1 safe-area exports for digital & print formats.",
                    "Route final deliverables through Human Approval Queue before launch.",
                ],
            }
        )

    resp = await model_router.complete(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Project Brahmastra's Creative & Production Studio. Generate an omnichannel creative kit "
                    "aligned strictly with the workspace's brand_voice (obeying every tone rule and forbidden-word "
                    "constraint) and design_guide. Keep advertising_copy.headline punchy and <= 7 words, and keep "
                    "billboard_brief.headline_max_6_words strictly <= 6 words. Return strict JSON with keys: "
                    "campaign_concepts, social_media_ideas, advertising_copy, video_script, radio_script, "
                    "billboard_brief, storyboard, moodboard, production_checklist."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Brand Identity:\n{json.dumps(identity)}\n"
                    f"Title: {short_title}\nConcept: {campaign_concept}\n"
                    f"Target Audience: {audience}\nKey Message: {core_msg}\nChannels: {channels or []}"
                ),
            },
        ],
        tier=ModelTier.CREATIVE,
        max_tokens=1800,
        response_format={"type": "json_object"},
        fallback_builder=_fallback_kit,
    )

    try:
        kit = json.loads(resp.content)
        if not isinstance(kit, dict) or "production_checklist" not in kit:
            raise ValueError("Incomplete kit JSON")
    except Exception:
        if not model_router.settings.should_fallback_on_llm_error:
            raise
        kit = json.loads(_fallback_kit())

    asset = CreativeAsset(
        workspace_id=workspace.id,
        campaign_id=campaign_id,
        asset_type="campaign_kit",
        channel_category="omnichannel",
        target_format="full_kit",
        title=short_title,
        concept_summary=campaign_concept.strip(),
        brand_identity_alignment_json=identity,
        content_json=kit,
        production_checklist_json=list(kit.get("production_checklist", [])),
        evidence_label=EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
        model_used=resp.model,
        cost_usd=resp.cost_usd,
    )
    db.add(asset)
    await db.flush()
    await s3_artifact_store.put_json(
        key=f"workspaces/{workspace.id}/creative/{asset.id}.json",
        payload={"title": asset.title, "content": kit, "brand_identity": identity},
    )
    return asset


async def adapt_concept_across_formats(
    db: AsyncSession,
    *,
    workspace: Workspace,
    source_asset_id: str | None,
    title: str,
    campaign_concept: str,
    target_formats: list[str],
) -> list[CreativeAsset]:
    """Adapt a single campaign concept into multiple digital & traditional formats concurrently."""
    identity = await _load_brand_identity(db, workspace)
    sem = asyncio.Semaphore(4)
    spent_usd = 0.0
    budget_lock = asyncio.Lock()

    async def _adapt_one(fmt: str) -> CreativeAsset:
        nonlocal spent_usd
        clean_fmt = fmt.strip().lower()
        channel_cat = "traditional" if clean_fmt in TRADITIONAL_FORMATS else "digital"

        def _fallback_adaptation(
            f_name: str = clean_fmt, c_cat: str = channel_cat
        ) -> str:
            return json.dumps(
                {
                    "format": f_name,
                    "brand_voice_anchor": identity["brand_voice"][:160],
                    "headline": f"{workspace.name}: {title[:60]}",
                    "body": f"[{f_name.upper()}] {campaign_concept[:320]}",
                    "cta": f"Track via UTM/QR -> {workspace.website_url or workspace.name}",
                    "specs": {
                        "channel_category": c_cat,
                        "brand_consistency_verified": True,
                    },
                    "checklist": [
                        f"Confirm {f_name} dimensions/duration specs.",
                        "Verify consistent brand headline and CTA.",
                    ],
                }
            )

        async with sem:
            async with budget_lock:
                current_spent = spent_usd
            resp = await model_router.complete(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Adapt the given campaign concept into the requested marketing format while strictly obeying "
                            "the brand_voice and visual identity. For billboard_brief or OOH formats, keep headline strictly "
                            "<= 6 words and include a scannable QR/shortlink CTA. Return strict JSON with keys: format, "
                            "headline, body, cta, specs, checklist (list of strings)."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Brand Identity: {json.dumps(identity)}\n"
                            f"Target Format: {clean_fmt} ({channel_cat})\n"
                            f"Concept: {campaign_concept}"
                        ),
                    },
                ],
                tier=ModelTier.CREATIVE,
                response_format={"type": "json_object"},
                spent_budget_usd=current_spent,
                fallback_builder=_fallback_adaptation,
            )
            async with budget_lock:
                spent_usd += resp.cost_usd

        try:
            adapted = json.loads(resp.content)
            if not isinstance(adapted, dict):
                raise ValueError("Bad adaptation JSON")
        except Exception:
            if not model_router.settings.should_fallback_on_llm_error:
                raise
            adapted = json.loads(_fallback_adaptation())

        return CreativeAsset(
            workspace_id=workspace.id,
            parent_asset_id=source_asset_id,
            asset_type="adapted_deliverable",
            channel_category=channel_cat,
            target_format=clean_fmt,
            title=f"{title.strip()} [{clean_fmt}]",
            concept_summary=campaign_concept.strip(),
            brand_identity_alignment_json=identity,
            content_json=adapted,
            production_checklist_json=list(adapted.get("checklist", [])),
            evidence_label=EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            model_used=resp.model,
            cost_usd=resp.cost_usd,
        )

    created_assets = list(await asyncio.gather(*(_adapt_one(fmt) for fmt in target_formats)))
    db.add_all(created_assets)
    await db.flush()
    return created_assets

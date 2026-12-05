"""LangGraph 7-Step Signature Workflow & AI Boardroom (Digital + Traditional Omnichannel)."""

from __future__ import annotations

import json
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.core.llm import ModelTier, model_router


class BoardroomState(TypedDict, total=False):
    """State carried across the 7-step Signature Workflow."""

    workspace_name: str
    website_url: str | None
    industry: str
    target_geography: str
    objective: str
    target_audience: str
    budget_inr: float
    constraints: list[str]
    use_boardroom: bool
    brand_context_md: str
    citations: list[dict[str, Any]]
    market_research_findings: list[dict[str, Any]]
    latest_seo_summary: dict[str, Any]
    past_lessons: list[str]

    # Outputs across steps
    context_profile: dict[str, Any]
    research_findings: list[dict[str, Any]]
    boardroom_deliberation: dict[str, Any]
    channel_plan: dict[str, Any]
    creative_briefs: list[dict[str, Any]]
    proposed_queue_items: list[dict[str, Any]]
    epistemic_summary: dict[str, Any]
    reviewer_validation: dict[str, Any]
    total_cost_usd: float
    total_latency_ms: float
    models_used: list[str]


async def _step_understand(state: BoardroomState) -> dict[str, Any]:
    missing: list[str] = []
    if not state.get("website_url"):
        missing.append("Brand website URL not provided (website-specific SEO/GEO signals omitted).")
    if not state.get("budget_inr"):
        missing.append("Exact campaign budget in INR not specified; using lean/balanced scenario ranges.")
    if not state.get("target_audience"):
        missing.append("Target audience persona missing; inferred from workspace profile.")

    profile = {
        "brand": state.get("workspace_name"),
        "objective": state.get("objective"),
        "industry": state.get("industry"),
        "geography": state.get("target_geography") or "Global",
        "audience": state.get("target_audience") or "Decision makers & active niche audience",
        "budget_inr": float(state.get("budget_inr") or 0.0),
        "constraints": state.get("constraints") or [],
        "missing_inputs": missing,
    }
    return {"context_profile": profile}


async def _step_research(state: BoardroomState) -> dict[str, Any]:
    citations = state.get("citations") or []
    seo = state.get("latest_seo_summary") or {}
    lessons = state.get("past_lessons") or []

    findings: list[dict[str, Any]] = []
    if seo:
        findings.append(
            {
                "finding": (
                    f"Latest technical audit shows SEO {seo.get('seo_score', 'N/A')}/100, "
                    f"GEO {seo.get('geo_score', 'N/A')}/100, Technical {seo.get('technical_score', 'N/A')}/100."
                ),
                "label": EvidenceLabel.VERIFIED.value,
                "source": seo.get("target_url") or state.get("website_url"),
            }
        )
    for c in citations[:4]:
        findings.append(
            {
                "finding": c.get("excerpt", "")[:260],
                "label": EvidenceLabel.VERIFIED.value,
                "source": c.get("url") or c.get("title"),
                "fetched_at": c.get("fetched_at"),
                "confidence": c.get("confidence", 0.75),
            }
        )
    for lesson in lessons[:2]:
        findings.append(
            {
                "finding": f"Historical outcome lesson: {lesson}",
                "label": EvidenceLabel.VERIFIED.value,
                "source": "Workspace Performance Outcomes",
            }
        )
    for mr in (state.get("market_research_findings") or [])[:3]:
        findings.append(
            {
                "finding": mr.get("finding", ""),
                "label": mr.get("evidence_label", EvidenceLabel.ESTIMATED.value),
                "source": f"Market Research ({mr.get('category', 'market')})",
                "confidence": mr.get("confidence_score", 0.65),
            }
        )

    if not findings:
        findings.append(
            {
                "finding": "No prior crawl or uploaded documents matched; strategy relies on brief inputs and explicit assumptions.",
                "label": EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value,
                "source": "Brief intake only",
            }
        )
    return {"research_findings": findings}


async def _step_deliberate(state: BoardroomState) -> dict[str, Any]:
    profile = state.get("context_profile", {})
    use_boardroom = bool(state.get("use_boardroom", True))
    budget = float(profile.get("budget_inr") or 0.0)
    objective = profile.get("objective", "")

    def _fallback_deliberation() -> str:
        perspectives = [
            {
                "role": "AI CMO",
                "stance": (
                    f"Sequence foundation fixes (SEO/GEO + brand positioning) before scaling paid or offline media for '{objective[:100]}'."
                ),
            },
            {
                "role": "Market Research Analyst",
                "stance": (
                    f"Benchmark competitor positioning in {profile.get('geography', 'Global')} and prioritize underserved search/AI-answer gaps."
                ),
            },
            {
                "role": "Audience Analyst",
                "stance": (
                    f"Anchor messaging on verified pain points of '{profile.get('audience', 'target buyers')}'; launch with video and community proof."
                ),
            },
            {
                "role": "Creative Strategist",
                "stance": (
                    "Use a unified visual + verbal campaign concept adapted cleanly across digital video, social, print, and OOH/QR touchpoints."
                ),
            },
            {
                "role": "Performance Analyst",
                "stance": (
                    f"Instrument UTMs + dedicated QR/promo landing paths within the INR {budget:,.0f} budget; evaluate CAC/CPL at 14-day and 30-day checkpoints."
                ),
            },
            {
                "role": "Critical Reviewer",
                "stance": (
                    "Risk: spreading a limited budget across too many channels dilutes signal. "
                    "Recommendation: focus primary spend on 2-3 high-fit digital channels + 1-2 localized traditional activations first."
                ),
            },
        ]
        if not use_boardroom:
            perspectives = [perspectives[0], perspectives[-1]]

        return json.dumps(
            {
                "synthesized_recommendation": (
                    f"Run a focused digital + traditional launch around '{objective[:120]}', starting with search/AI-discovery "
                    "readiness and flagship storytelling, reinforced by tracked local offline activations."
                ),
                "alternatives": [
                    "Digital-first organic + creator sprint (lowest cash spend, slower physical reach).",
                    "Omnichannel burst pairing YouTube/SEO/Paid Ads with local events, print flyers, and QR-tracked OOH.",
                ],
                "dissent": perspectives[-1]["stance"],
                "assumptions": [
                    f"Budget envelope (~INR {budget:,.0f}) covers production/tooling before paid media expansion."
                    if budget > 0
                    else "Zero paid media budget assumed until pilot ROI is validated.",
                    "Human approval gates remain active before publishing or spending.",
                ],
                "perspectives": perspectives,
            }
        )

    resp = await model_router.complete(
        messages=[
            {
                "role": "system",
                "content": (
                    "You run Project Brahmastra's AI CMO Boardroom. Convene all 6 specialized roles: "
                    "AI CMO, Market Research Analyst, Audience Analyst, Creative Strategist, Performance Analyst, "
                    "and Critical Reviewer. Return strict JSON with keys: synthesized_recommendation, alternatives (list), "
                    "dissent (string), assumptions (list), perspectives (list of {role, stance})."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Context Profile: {json.dumps(profile)}\n"
                    f"Research Findings: {json.dumps(state.get('research_findings', [])[:5])}\n"
                    f"Use Full Boardroom: {use_boardroom}"
                ),
            },
        ],
        tier=ModelTier.REASONING if use_boardroom else ModelTier.FAST,
        spent_budget_usd=float(state.get("total_cost_usd") or 0.0),
        fallback_builder=_fallback_deliberation,
    )

    try:
        deliberation = json.loads(resp.content)
    except Exception:
        deliberation = json.loads(_fallback_deliberation())

    return {
        "boardroom_deliberation": deliberation,
        "total_cost_usd": round(float(state.get("total_cost_usd") or 0.0) + resp.cost_usd, 6),
        "total_latency_ms": round(float(state.get("total_latency_ms") or 0.0) + resp.latency_ms, 2),
        "models_used": list(state.get("models_used") or []) + [resp.model],
    }


async def _step_plan_and_brief(state: BoardroomState) -> dict[str, Any]:
    profile = state.get("context_profile", {})
    delib = state.get("boardroom_deliberation", {})
    budget = float(profile.get("budget_inr") or 0.0)
    brand = profile.get("brand") or "Brand"
    objective = profile.get("objective") or "Growth campaign"
    geo = profile.get("geography") or "Target market"

    # Universal Digital (6) + Traditional (6) Channel Mix tailored to budget & geography
    lean_budget = round(budget * 0.4 if budget > 0 else 15000, 0)
    balanced_budget = round(budget if budget > 0 else 50000, 0)
    scale_budget = round(budget * 2.0 if budget > 0 else 125000, 0)
    high_budget = balanced_budget >= 100000

    channel_plan = {
        "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
        "core_message": delib.get("synthesized_recommendation", objective),
        "geography_focus": geo,
        "digital_channels": [
            {
                "channel": "Social media marketing",
                "priority": "primary",
                "role": "Short-form video, creator storytelling & daily X/LinkedIn/IG engagement",
                "kpis": ["Watch-time retention", "Engagement rate", "Profile clicks"],
            },
            {
                "channel": "Search engine optimization (SEO)",
                "priority": "primary",
                "role": "Capture high-intent searchers & AI-search citations via llms.txt & schema",
                "kpis": ["Organic clicks", "GEO readiness score", "Non-branded impressions"],
            },
            {
                "channel": "Paid advertising",
                "priority": "secondary" if balanced_budget < 40000 else "primary",
                "role": "Retargeting + high-intent search/social amplification with strict CPA caps",
                "kpis": ["CPC", "CTR", "Cost per lead"],
            },
            {
                "channel": "Influencer marketing",
                "priority": "secondary",
                "role": "Creator partnerships & niche co-hosted teardowns for trust transfer",
                "kpis": ["Referral signups", "Creator promo code redemptions"],
            },
            {
                "channel": "Email marketing",
                "priority": "primary",
                "role": "Owned audience nurture, onboarding sequences & repeat activation",
                "kpis": ["Open rate", "Click-through rate", "Conversion rate"],
            },
            {
                "channel": "Content marketing and digital PR",
                "priority": "primary",
                "role": "Authority guides, podcasts, digital press notes & community AMAs",
                "kpis": ["Referring domains", "Branded search lift", "Qualified demos"],
            },
        ],
        "traditional_physical_channels": [
            {
                "channel": "Newspaper and magazine advertising",
                "priority": "secondary" if high_budget else "optional",
                "role": f"Regional print credibility in {geo} with dedicated QR/promo tracking",
                "measurement": "Print-specific UTM QR scans + coupon codes",
                "execution_note": "Confirm publication reach & print lead times before booking.",
            },
            {
                "channel": "Billboards and outdoor advertising",
                "priority": "secondary" if high_budget else "optional",
                "role": f"High-frequency commuter recall in high-density corridors of {geo}",
                "measurement": "Geo-fenced branded search lift + short vanity URL/QR scans",
                "execution_note": "Use max 6-word headline and high-contrast QR/shortlink.",
            },
            {
                "channel": "Television and radio advertising",
                "priority": "optional" if not high_budget else "secondary",
                "role": f"Regional drive-time radio spots or local cable awareness in {geo}",
                "measurement": "Time-window spike in direct traffic & call/SMS/promo redemptions",
                "execution_note": "Requires broadcast script approval and spot-schedule verification.",
            },
            {
                "channel": "Events and exhibitions",
                "priority": "primary",
                "role": f"High-trust live demos, trade booths & community workshops in {geo}",
                "measurement": "Booth QR scans + captured leads + post-event conversions",
                "execution_note": "Requires venue/booth confirmation and pre-event digital RSVP.",
            },
            {
                "channel": "Brochures, flyers and pamphlets",
                "priority": "primary",
                "role": "Tangible leave-behinds for retail counters, events & partner hubs",
                "measurement": "Batch-coded UTM QR links (utm_medium=qr-code)",
                "execution_note": "Human approval of print layout and mobile QR test required.",
            },
            {
                "channel": "Ground-level promotions and activations",
                "priority": "primary",
                "role": f"Campus/retail pop-ups, street demos & local ambassador sampling in {geo}",
                "measurement": "Activation-specific promo codes + daily lead tally",
                "execution_note": "Assign field coordinator and daily outcome logging.",
            },
        ],
        "budget_scenarios": [
            {
                "scenario": "Lean (Organic + Owned + Local Print/Activations)",
                "monthly_inr": lean_budget,
                "digital_share_percent": 75,
                "traditional_share_percent": 25,
                "allocations": {
                    "social_and_content": round(lean_budget * 0.45, 0),
                    "seo_geo_and_email": round(lean_budget * 0.30, 0),
                    "flyers_and_ground_activations": round(lean_budget * 0.25, 0),
                },
            },
            {
                "scenario": "Balanced (Recommended Omnichannel Mix)",
                "monthly_inr": balanced_budget,
                "digital_share_percent": 65,
                "traditional_share_percent": 35,
                "allocations": {
                    "social_video_and_content": round(balanced_budget * 0.30, 0),
                    "seo_geo_paid_and_email": round(balanced_budget * 0.35, 0),
                    "events_print_and_ground_activations": round(balanced_budget * 0.35, 0),
                },
            },
            {
                "scenario": "Scale (Full 12-Channel Expansion)",
                "monthly_inr": scale_budget,
                "digital_share_percent": 55,
                "traditional_share_percent": 45,
                "allocations": {
                    "paid_ads_and_influencer": round(scale_budget * 0.35, 0),
                    "seo_content_and_email": round(scale_budget * 0.20, 0),
                    "ooh_print_radio_and_events": round(scale_budget * 0.45, 0),
                },
            },
        ],
        "measurement_framework": {
            "digital": ["GA4 UTMs", "Google Search Console", "Paid ad CPL/CPA", "YouTube retention analytics"],
            "offline": ["Unique QR / promo codes", "Event/POS lead capture", "Geo-lift / MMM calibration (Meridian/Robyn ready)"],
        },
        "timeline_weeks": [
            {"week": 1, "focus": "Brand alignment, technical SEO/GEO fixes, research synthesis, creative & print brief approval"},
            {"week": 2, "focus": "Flagship video, ad copy, radio/billboard briefs & QR landing page setup"},
            {"week": 3, "focus": "Digital campaign launch (social/SEO/ads/email) + local events/flyers/ground activation"},
            {"week": 4, "focus": "Performance Intelligence review comparing spend, clicks, leads, conversions & QR scans vs objectives"},
        ],
    }

    creative_briefs = [
        {
            "brief_type": "Flagship Video + Repurposing Brief",
            "channel_category": "digital",
            "platform": "youtube",
            "title": f"{brand}: Flagship Story & Solution Breakdown",
            "hook": f"How to solve {objective[:80]} without wasted budget",
            "deliverables": ["1x 6-10 min YouTube video", "3x 45s Shorts/Reels", "1x X/LinkedIn summary thread"],
            "checklist": ["Verify cited stats against Knowledge Brain", "Add Schema VideoObject JSON-LD", "Attach GA4 UTM link in description"],
        },
        {
            "brief_type": "Offline Event / QR Print Activation Brief",
            "channel_category": "traditional",
            "platform": "events_print_qr",
            "title": f"{brand}: Local Activation & Tracked QR Collateral",
            "hook": "Scan for exclusive checklist / pilot access",
            "deliverables": ["A4/Standee print layout spec", "Unique UTM QR link (utm_medium=qr-code)", "Post-event follow-up email"],
            "checklist": ["Human approval of print budget & vendor quote", "Test QR destination on mobile", "Log batch promo code for Learning Loop"],
        },
        {
            "brief_type": "SEO / GEO Authority Article Brief",
            "channel_category": "digital",
            "platform": "web_seo_geo",
            "title": f"Complete Guide to {objective[:70]}",
            "hook": "Answer-first structure optimized for Google Search and AI citations",
            "deliverables": ["1,500-word article", "FAQPage + Article JSON-LD", "Updated llms.txt entry"],
            "checklist": ["Check 120-155 char meta description", "Ensure single H1 and H2 question headings", "Submit PR / CMS draft for review"],
        },
    ]

    # Human-in-the-loop queue items ready for approval (NEVER auto-executed!)
    proposed_queue_items = [
        {
            "agent_name": "video_research_agent",
            "item_type": "video_brief",
            "channel_category": "digital",
            "platform": "youtube",
            "title": creative_briefs[0]["title"],
            "payload": creative_briefs[0],
            "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
        },
        {
            "agent_name": "offline_coordinator",
            "item_type": "offline_activation",
            "channel_category": "traditional",
            "platform": "events_print_qr",
            "title": creative_briefs[1]["title"],
            "payload": creative_briefs[1],
            "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
        },
        {
            "agent_name": "seo_geo_agent",
            "item_type": "article_brief",
            "channel_category": "digital",
            "platform": "web_seo_geo",
            "title": creative_briefs[2]["title"],
            "payload": creative_briefs[2],
            "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
        },
    ]

    epistemic_summary = {
        "verified_facts_count": sum(
            1 for f in state.get("research_findings", []) if f.get("label") == EvidenceLabel.VERIFIED.value
        ),
        "assumptions": delib.get("assumptions", []),
        "missing_inputs": profile.get("missing_inputs", []),
        "human_approval_required": True,
    }

    return {
        "channel_plan": channel_plan,
        "creative_briefs": creative_briefs,
        "proposed_queue_items": proposed_queue_items,
        "epistemic_summary": epistemic_summary,
    }


async def _step_reviewer_agent(state: BoardroomState) -> dict[str, Any]:
    """Dedicated Reviewer Agent gate validating brand consistency, completeness & unsupported claims."""
    profile = state.get("context_profile", {})
    delib = state.get("boardroom_deliberation", {})
    channel_plan = state.get("channel_plan", {})
    briefs = state.get("creative_briefs", [])
    findings = state.get("research_findings", [])

    warnings: list[str] = []
    unsupported_claims: list[str] = []
    verified_count = sum(
        1 for f in findings if f.get("label") == EvidenceLabel.VERIFIED.value
    )
    if verified_count == 0:
        warnings.append(
            "No verified live citations attached; strategy relies on brief assumptions and requires human review."
        )
    if not channel_plan.get("digital_channels") or not channel_plan.get("traditional_physical_channels"):
        warnings.append("Channel plan missing digital or traditional channel coverage.")
    if not briefs:
        warnings.append("No creative deliverables generated.")

    core_msg = str(channel_plan.get("core_message") or "")
    if any(phrase in core_msg.lower() for phrase in ("guaranteed viral", "100% guaranteed")):
        unsupported_claims.append("Claimed guaranteed virality or outcomes unsupported by evidence.")

    validation = {
        "reviewer_role": "Reviewer Agent",
        "passed": len(unsupported_claims) == 0 and bool(briefs) and bool(channel_plan),
        "brand_alignment_checked": bool(state.get("brand_context_md") or profile.get("brand")),
        "completeness_ok": bool(delib.get("perspectives")) and len(briefs) >= 1,
        "verified_evidence_count": verified_count,
        "warnings": warnings,
        "unsupported_claims_flagged": unsupported_claims,
        "objective_aligned": bool(profile.get("objective")),
    }
    return {"reviewer_validation": validation}


def build_boardroom_graph():
    """Compile the 7-step Signature Workflow LangGraph once at app startup."""
    builder = StateGraph(BoardroomState)
    builder.add_node("understand", _step_understand)
    builder.add_node("research", _step_research)
    builder.add_node("deliberate", _step_deliberate)
    builder.add_node("plan_and_brief", _step_plan_and_brief)
    builder.add_node("reviewer_agent", _step_reviewer_agent)
    builder.add_edge(START, "understand")
    builder.add_edge("understand", "research")
    builder.add_edge("research", "deliberate")
    builder.add_edge("deliberate", "plan_and_brief")
    builder.add_edge("plan_and_brief", "reviewer_agent")
    builder.add_edge("reviewer_agent", END)
    return builder.compile()


async def run_boardroom_workflow(compiled_graph: Any, initial_state: BoardroomState) -> BoardroomState:
    """Execute the full Signature Workflow with wall-clock timing."""
    start = time.perf_counter()
    out = await compiled_graph.ainvoke(initial_state)
    out["total_latency_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
    return out

"""Shared Performance Intelligence & Learning Loop across digital and offline channels."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.models.entities import PerformanceOutcome


def evaluate_outcome_and_lessons(
    *,
    channel_type: str,
    measurement_method: str,
    hypothesis_summary: str,
    metrics: dict[str, Any],
) -> tuple[str, list[str], list[str]]:
    """Compare observed metrics against expected targets and synthesize repeatable lessons."""
    lessons: list[str] = []
    next_recs: list[str] = []

    target = float(metrics.get("target_value") or 0.0)
    actual = float(metrics.get("actual_value") or 0.0)
    ad_spend = float(metrics.get("ad_spend") or 0.0)
    impressions = float(metrics.get("impressions") or 0.0)
    clicks = float(metrics.get("clicks") or 0.0)
    leads = float(metrics.get("leads") or 0.0)
    conversions = float(metrics.get("conversions") or 0.0)
    qr_scans = float(metrics.get("qr_scans") or 0.0)
    revenue = float(metrics.get("revenue") or 0.0)

    ctr = metrics.get("ctr_percent")
    if ctr is None and impressions > 0 and clicks > 0:
        ctr = round((clicks / impressions) * 100.0, 2)
    retention = metrics.get("avg_view_duration_percent")

    if target > 0:
        ratio = actual / target
        if ratio >= 1.1:
            assessment = "exceeded"
            lessons.append(
                f"Hypothesis '{hypothesis_summary[:100]}' exceeded target by {(ratio - 1.0) * 100:.0f}% via {measurement_method}."
            )
            next_recs.append("Double down on this hook/channel format and document winning angle in Brand Voice.")
        elif ratio >= 0.85:
            assessment = "on_track"
            lessons.append(
                f"Hypothesis '{hypothesis_summary[:100]}' met target range ({actual:g} vs {target:g})."
            )
            next_recs.append("Test A/B thumbnail or headline variations to lift conversion efficiency.")
        else:
            assessment = "underperformed"
            lessons.append(
                f"Hypothesis '{hypothesis_summary[:100]}' underperformed target ({actual:g} vs {target:g}) on {channel_type}/{measurement_method}."
            )
            next_recs.append("Audit packaging/CTR vs retention drop-off before allocating additional budget.")
    else:
        assessment = "recorded_baseline"
        lessons.append(
            f"Recorded baseline metrics via {measurement_method} for '{hypothesis_summary[:100]}'."
        )
        next_recs.append("Set explicit numeric target_value on next iteration for automated variance scoring.")

    if ad_spend > 0:
        if clicks > 0:
            cpc = ad_spend / clicks
            lessons.append(f"Observed CPC: {cpc:.2f} across {int(clicks)} clicks on {ad_spend:,.0f} spend.")
        if leads > 0:
            cpl = ad_spend / leads
            lessons.append(f"Observed Cost Per Lead (CPL): {cpl:.2f} from {int(leads)} leads.")
        if conversions > 0:
            cpa = ad_spend / conversions
            lessons.append(f"Observed CPA: {cpa:.2f} across {int(conversions)} conversions.")
            if revenue > 0:
                roas = revenue / ad_spend
                lessons.append(f"Observed ROAS: {roas:.2f}x.")
        elif clicks >= 50:
            lessons.append("Spend drove clicks without conversions; funnel drop-off detected post-click.")
            next_recs.append("Tighten landing-page message match and simplify lead/checkout CTA.")

    if clicks > 0 and leads > 0 and conversions > 0 and (conversions / leads) < 0.15:
        lessons.append(
            f"Lead-to-conversion rate is low ({(conversions / leads) * 100:.1f}%); lead qualification or follow-up speed needs improvement."
        )
        next_recs.append("Refine targeting criteria and add immediate post-lead nurture sequence.")

    if qr_scans > 0:
        lessons.append(
            f"Offline attribution captured {int(qr_scans)} QR-code scans via {measurement_method}."
        )
        if conversions > 0:
            lessons.append(f"QR-to-conversion rate: {(conversions / qr_scans) * 100:.1f}%.")
        else:
            next_recs.append("Add mobile-first instant incentive on QR landing destination to convert scans into leads.")

    if ctr is not None and float(ctr) < 3.0:
        lessons.append(f"Observed CTR ({ctr}%) indicates thumbnail/title or headline hook needs sharper curiosity gap.")
        next_recs.append("Run 3 new hook/title variants in Video Research Copilot before next publish.")

    if retention is not None and float(retention) < 35.0:
        lessons.append(f"Retention ({retention}%) suggests slow intro pacing or mismatch with title promise.")
        next_recs.append("Tighten 0-30s hook and deliver core proof earlier.")

    if channel_type == "traditional":
        next_recs.append(
            "Reminder: offline metrics (QR/POS/brand-lift) omit unattributed exposure; corroborate with geo-lift or Meridian/Robyn MMM once scale permits."
        )

    return assessment, lessons, next_recs


async def create_performance_outcome(
    db: AsyncSession,
    *,
    workspace_id: str,
    campaign_id: str | None,
    video_concept_id: str | None,
    channel_type: str,
    measurement_method: str,
    hypothesis_summary: str,
    metrics: dict[str, Any],
) -> PerformanceOutcome:
    """Persist outcome evaluation and lessons so future recommendations improve."""
    assessment, lessons, next_recs = evaluate_outcome_and_lessons(
        channel_type=channel_type,
        measurement_method=measurement_method,
        hypothesis_summary=hypothesis_summary,
        metrics=metrics,
    )
    row = PerformanceOutcome(
        workspace_id=workspace_id,
        campaign_id=campaign_id,
        video_concept_id=video_concept_id,
        channel_type=channel_type,
        measurement_method=measurement_method,
        hypothesis_summary=hypothesis_summary,
        metrics_json=metrics,
        outcome_assessment=assessment,
        lessons_learned_json=lessons,
        next_recommendations_json=next_recs,
    )
    db.add(row)
    await db.flush()
    return row


async def get_workspace_learning_summary(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    """Summarize campaign & video learning history for a workspace."""
    rows = (
        await db.execute(
            select(PerformanceOutcome)
            .where(PerformanceOutcome.workspace_id == workspace_id)
            .order_by(PerformanceOutcome.recorded_at.desc())
        )
    ).scalars().all()

    breakdown = {"exceeded": 0, "on_track": 0, "underperformed": 0, "recorded_baseline": 0}
    for r in rows:
        breakdown[r.outcome_assessment] = breakdown.get(r.outcome_assessment, 0) + 1

    return {
        "total_outcomes": len(rows),
        "assessment_breakdown": breakdown,
        "recent_lessons": [
            lesson for r in rows[:5] for lesson in (r.lessons_learned_json or [])
        ],
        "outcomes": rows,
    }

"""Pydantic v2 request and response schemas for Project Brahmastra API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# --- Auth ---
class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    created_at: datetime


# --- Organizations (Agency / Business Multi-Tenancy) ---
class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    plan_tier: str = "free"


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner_id: str
    name: str
    slug: str
    plan_tier: str
    created_at: datetime


class OrganizationInviteRequest(BaseModel):
    email: str
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")


# --- Workspaces (Brands) & Brand Context ---
class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    organization_id: str | None = None
    website_url: str | None = None
    industry: str = "Creator & Digital Media"
    primary_platform: str = "youtube"
    target_geography: str = "Global"
    brand_audience: str = ""
    monthly_budget_inr: float | None = Field(default=None, ge=0)
    plan_tier: str = "free"


class WorkspaceUpdate(BaseModel):
    name: str | None = None
    website_url: str | None = None
    industry: str | None = None
    primary_platform: str | None = None
    target_geography: str | None = None
    brand_audience: str | None = None
    monthly_budget_inr: float | None = Field(default=None, ge=0)
    general_instructions: str | None = None
    writing_instructions: dict[str, Any] | None = None


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str | None = None
    owner_id: str
    name: str
    slug: str
    website_url: str | None
    industry: str
    primary_platform: str
    target_geography: str
    brand_audience: str
    monthly_budget_inr: float | None
    plan_tier: str
    credit_balance: int
    credit_monthly_limit: int
    general_instructions: str
    writing_instructions: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class WorkspaceInviteRequest(BaseModel):
    email: str
    role: str = Field(default="editor", pattern="^(editor|reviewer|viewer)$")


class BrandDocumentUpdate(BaseModel):
    title: str | None = None
    content_md: str
    evidence_label: str = "Verified"


class BrandDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    doc_type: str
    title: str
    content_md: str
    version: int
    evidence_label: str
    source_urls: list[str]
    updated_at: datetime


class OnboardWebsiteRequest(BaseModel):
    website_url: str


class OnboardBusinessProfileRequest(BaseModel):
    business_description: str = Field(..., min_length=10, max_length=4000)
    products_services: list[str] = Field(default_factory=list)
    target_audience: str = ""
    industry: str = ""
    positioning: str = ""
    existing_marketing_presence: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)
    target_geography: str = ""
    monthly_budget_inr: float | None = Field(default=None, ge=0)


# --- SEO & GEO Audits ---
class SeoAuditRequest(BaseModel):
    workspace_id: str
    target_url: str
    queue_top_fixes: bool = True


class SeoAuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    target_url: str
    seo_score: int
    geo_score: int
    technical_score: int
    ttfb_ms: float
    page_size_bytes: int
    summary_json: dict[str, Any]
    issues_json: list[dict[str, Any]]
    passed_checks_json: list[str]
    llms_txt_content: str
    created_at: datetime


# --- Free Creator & SEO Utilities ---
class LlmsTxtRequest(BaseModel):
    base_origin: str
    site_title: str = "Brand Site"
    site_description: str = ""
    pages: list[dict[str, str]] = Field(default_factory=list)


class RobotsTxtRequest(BaseModel):
    base_origin: str
    existing_robots: str = ""
    disallow_paths: list[str] = Field(default_factory=lambda: ["/admin/"])
    allow_ai_bots: bool = True


class SitemapXmlRequest(BaseModel):
    base_origin: str
    urls: list[str] = Field(default_factory=list)


class MetaTagCheckRequest(BaseModel):
    url: str | None = None
    html: str | None = None


class MetaDescriptionGenRequest(BaseModel):
    topic: str = Field(..., min_length=2)
    keywords: list[str] = Field(default_factory=list)
    tone: str = "default"
    current_description: str = ""


class SchemaJsonLdRequest(BaseModel):
    schema_type: str
    fields: dict[str, Any]
    wrap_script_tag: bool = False


class UtmLinkItem(BaseModel):
    base_url: str
    preset: str | None = None
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    utm_content: str | None = None
    utm_term: str | None = None


class UtmBuilderRequest(BaseModel):
    items: list[UtmLinkItem] = Field(..., min_length=1, max_length=100)


class HumanizeRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=5000)
    tone: str = Field(default="balanced", pattern="^(balanced|casual|professional|punchy|thought_leader)$")


# --- Knowledge Brain ---
class IngestUrlRequest(BaseModel):
    workspace_id: str
    url: str
    source_type: str = "webpage"
    consent_scope: str = "workspace_only"


class IngestTextRequest(BaseModel):
    workspace_id: str
    title: str = Field(..., min_length=2, max_length=300)
    content: str = Field(..., min_length=10)
    source_type: str = "transcript"
    url: str | None = None
    consent_scope: str = "workspace_only"


class KnowledgeSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    source_type: str
    title: str
    url: str | None
    content_hash: str
    consent_scope: str
    fetched_at: datetime


# --- Video Research Copilot & AI CMO Chat ---
class ChatSessionCreate(BaseModel):
    workspace_id: str
    mode: str = Field(default="video_research", pattern="^(video_research|ai_cmo|knowledge_qa)$")
    title: str = "New Content Research Session"
    context_pills: list[str] = Field(default_factory=list)


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    user_id: str
    mode: str
    title: str
    context_pills_json: list[str]
    created_at: datetime


class ChatTurnRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=4000)
    run_youtube_lookup: bool = True


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: str
    role: str
    content: str
    evidence_label: str
    citations_json: list[dict[str, Any]]
    structured_payload_json: dict[str, Any]
    model_used: str
    cost_usd: float
    latency_ms: float
    credits_charged: int
    created_at: datetime


# --- Content Brain: Video Concepts ---
class VideoConceptCreate(BaseModel):
    workspace_id: str
    source_session_id: str | None = None
    title: str
    topic: str
    target_platform: str = "youtube"
    hooks: list[str] = Field(default_factory=list)
    angle: str = ""
    script_outline: str = ""
    storyboard: list[dict[str, Any]] = Field(default_factory=list)
    packaging: dict[str, Any] = Field(default_factory=dict)
    repurposing: list[dict[str, Any]] = Field(default_factory=list)
    evidence_label: str = "Strategic recommendation"
    citations: list[dict[str, Any]] = Field(default_factory=list)


class VideoConceptStageUpdate(BaseModel):
    stage: str = Field(..., pattern="^(idea|pre_production|production|post_production|published)$")


class VideoConceptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    source_session_id: str | None
    title: str
    topic: str
    target_platform: str
    stage: str
    hooks_json: list[str]
    angle: str
    script_outline: str
    storyboard_json: list[dict[str, Any]]
    packaging_json: dict[str, Any]
    repurposing_json: list[dict[str, Any]]
    evidence_label: str
    citations_json: list[dict[str, Any]]
    created_at: datetime


# --- AI Boardroom & 7-Step Signature Workflow ---
class BoardroomRunRequest(BaseModel):
    workspace_id: str
    title: str = Field(..., min_length=3, max_length=240)
    objective: str = Field(..., min_length=5, max_length=3000)
    target_audience: str = ""
    budget_inr: float = Field(default=0.0, ge=0)
    constraints: list[str] = Field(default_factory=list)
    use_boardroom: bool = True


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    title: str
    objective: str
    target_audience: str
    budget_inr: float
    status: str
    workflow_stage: str
    boardroom_used: bool
    strategy_json: dict[str, Any]
    channel_mix_json: dict[str, Any]
    briefs_json: list[dict[str, Any]]
    epistemic_summary_json: dict[str, Any]
    total_cost_usd: float
    total_latency_ms: float
    created_at: datetime


# --- Human-in-the-Loop Action Queue ---
class ActionApprovalRequest(BaseModel):
    note: str = ""


class ActionTaskUpdateRequest(BaseModel):
    assignee_name: str | None = Field(default=None, max_length=120)
    progress_status: str | None = Field(
        default=None, pattern="^(todo|in_progress|in_review|completed|blocked)$"
    )
    due_date: datetime | None = None
    deliverable_notes: str | None = None
    deliverable_url: str | None = Field(default=None, max_length=1000)
    review_feedback: str | None = None


class ActionQueueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    campaign_id: str | None
    agent_name: str
    item_type: str
    channel_category: str
    platform: str
    title: str
    payload_json: dict[str, Any]
    evidence_label: str
    sources_json: list[dict[str, Any]]
    approval_status: str
    progress_status: str
    assignee_name: str | None
    due_date: datetime | None
    deliverable_notes: str
    deliverable_url: str | None
    review_feedback: str
    idempotency_key: str
    approved_by: str | None
    approved_at: datetime | None
    execution_result_json: dict[str, Any]
    created_at: datetime


# --- Live Market Research Agent ---
class MarketResearchRequest(BaseModel):
    workspace_id: str
    topic: str = Field(..., min_length=3, max_length=400)
    competitor_urls: list[str] = Field(default_factory=list, max_length=5)
    focus_areas: list[str] = Field(
        default_factory=lambda: [
            "industry",
            "competitors",
            "target_audience",
            "market_trends",
            "opportunities",
        ]
    )
    update_competitor_doc: bool = True


class MarketResearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    query_topic: str
    competitor_urls_json: list[str]
    findings_json: list[dict[str, Any]]
    opportunities_json: list[str]
    references_json: list[dict[str, Any]]
    overall_confidence: str
    evidence_label: str
    model_used: str
    cost_usd: float
    latency_ms: float
    created_at: datetime


# --- Creative & Production Studio ---
class CreativeStudioGenerateRequest(BaseModel):
    workspace_id: str
    campaign_id: str | None = None
    title: str = Field(..., min_length=3, max_length=260)
    campaign_concept: str = Field(..., min_length=5, max_length=3000)
    target_audience: str = ""
    key_message: str = ""
    channels: list[str] = Field(
        default_factory=lambda: [
            "social_media",
            "paid_ads",
            "video",
            "radio",
            "billboard",
        ]
    )


class CreativeAdaptRequest(BaseModel):
    workspace_id: str
    source_asset_id: str | None = None
    campaign_concept: str = Field(..., min_length=5, max_length=3000)
    title: str = Field(default="Adapted Omnichannel Concept", min_length=3, max_length=260)
    target_formats: list[str] = Field(
        ...,
        min_length=1,
        max_length=12,
    )


class CreativeAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    campaign_id: str | None
    parent_asset_id: str | None
    asset_type: str
    channel_category: str
    target_format: str
    title: str
    concept_summary: str
    brand_identity_alignment_json: dict[str, Any]
    content_json: dict[str, Any]
    production_checklist_json: list[str]
    evidence_label: str
    model_used: str
    cost_usd: float
    created_at: datetime


# --- Learning Loop / Outcomes ---
class PerformanceOutcomeCreate(BaseModel):
    workspace_id: str
    campaign_id: str | None = None
    video_concept_id: str | None = None
    channel_type: str = Field(default="digital", pattern="^(digital|traditional)$")
    measurement_method: str = "youtube_analytics"
    hypothesis_summary: str = Field(..., min_length=5)
    metrics: dict[str, Any] = Field(default_factory=dict)


class PerformanceOutcomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    campaign_id: str | None
    video_concept_id: str | None
    channel_type: str
    measurement_method: str
    hypothesis_summary: str
    metrics_json: dict[str, Any]
    outcome_assessment: str
    lessons_learned_json: list[str]
    next_recommendations_json: list[str]
    recorded_at: datetime


# --- Credits ---
class CreditTopupRequest(BaseModel):
    pack: str = Field(..., pattern="^(starter|growth|scale)$")


# --- File Objects (GCS / Object Store) ---
class FileObjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str | None
    workspace_id: str
    uploaded_by: str | None
    filename: str
    content_type: str
    size_bytes: int
    storage_backend: str
    object_path: str
    object_uri: str
    created_at: datetime


# --- Async Background Jobs (Cloud Tasks / Worker) ---
class BackgroundJobEnqueueRequest(BaseModel):
    workspace_id: str
    job_type: str = Field(
        ...,
        pattern="^(ingest_url|market_research|boardroom_campaign|creative_kit)$",
    )
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None


class BackgroundJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str | None
    workspace_id: str
    created_by: str | None
    job_type: str
    status: str
    idempotency_key: str
    payload_json: dict[str, Any]
    result_json: dict[str, Any]
    error_message: str | None
    attempts: int
    max_attempts: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class WorkerExecuteJobRequest(BaseModel):
    job_id: str
    organization_id: str | None = None
    workspace_id: str
    job_type: str

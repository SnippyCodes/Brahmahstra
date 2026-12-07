# Project Brahmastra — Backend Implementation Checklist & Build Status

> **Last Updated:** December 7, 2026  
> **Sources:** [Comp.md](./Comp.md) (Okara AI competitive audit) + [PROTOTYPE_CHECKLIST.md](./PROTOTYPE_CHECKLIST.md) + [Project-Brahmastra Kundli (2).pdf](./Project-Brahmastra%20Kundli%20(2).pdf)  
> **Status Legend:** `[x]` Implemented & verified in Python backend (`ruff` + `pytest`: 18 passed, 18 skipped offline; Neon `test` `NOBYPASSRLS` + `production` schema/RLS verified) | `[ ]` Planned for AWS Deploy / Paid Beta / Commercial V1

---

## Phase 0: Core Infrastructure, Multi-Tenancy, Model Gateway & Governance

- [x] **[Foundation]** Multi-tenant SQLAlchemy 2.0 async schema (`src/brahmastra/models/entities.py`) with `Organization` -> `OrganizationMembership` -> `Workspace` (Brand) -> `Campaign` hierarchy, RBAC memberships (`owner`, `editor`, `reviewer`, `viewer`), SQLite WAL local mode, PostgreSQL `asyncpg` + `pgvector` support (`DATABASE_URL` + `.env.local` normalization), static Alembic migrations (`0001_initial` + `0002_scope_job_idempotency` scoping `BackgroundJob.idempotency_key` per workspace), and 20-table PostgreSQL `FORCE ROW LEVEL SECURITY` (`infra/sql/rls_policies.sql` with `is_workspace_accessible` for single-ID routes, MCP, SQS worker, and `after_begin` session hook) — **verified live on Neon `test` (`NOBYPASSRLS`) and deployed onto Neon `production` (`br-billowing-dust-biih8yzn`, `brahmastra_app` `NOBYPASSRLS` role created & verified)**.
- [x] **[Foundation]** Bearer JWT auth + scrypt password hashing + per-hop SSRF redirect/IPv6 validation & 2 MB crawl cap + pure-ASGI rate limiter (`rightmost X-Forwarded-For`, `/tools/*` `10/min` throttling, optional `REDIS_URL`) + structured JSON access logging (`brahmastra.access`, `X-Request-ID`, `X-Process-Time-Ms`).
- [x] **[Foundation]** Tiered Model Gateway (`src/brahmastra/core/llm.py`) supporting Amazon Bedrock Converse API (`src/brahmastra/core/aws.py`, `botocore[crt]`, `USE_AWS_BEDROCK`) and LiteLLM (verified live via OpenRouter), budget cap enforcement (`max_workflow_budget_usd`), strict production LLM & JSON-parse error surfacing (`allow_llm_fallback`), markdown JSON fence-stripping (`_clean_response`), and deterministic local synthesis fallback in dev/test.
- [x] **[Brahmastra Edge]** Epistemic governance primitives (`src/brahmastra/core/epistemic.py`) tagging outputs as `Verified`, `Estimated`, `Strategic recommendation`, or `Unknown / insufficient data` with citations & missing inputs.
- [x] **[Foundation]** Pre-flight credit checks (`ensure_sufficient_credits`), atomic SQL credit ledger + billing-secret-verified `/topup` (`X-Billing-Secret`), SSE `/stream` credit charging & message persistence, concurrent `/creative/adapt` credit charging, YouTube daily quota ledger (`youtube_search_api`), and immutable `AuditLog` (`src/brahmastra/services/credits.py`, `/api/v1/telemetry/*`).
- [x] **[Foundation]** Chunked `KnowledgeChunk` `pgvector`/BM25 hybrid retrieval + `FileObject` binary store via AWS S3 / local fallback (`src/brahmastra/core/aws.py`, `/api/v1/knowledge/upload-file`) + split API (30s) & SQS Worker (180s) Lambdas covering `ingest_url`, `onboard_url`, `market_research`, `boardroom_campaign`, `creative_kit`, and `creative_adapt` with transient retry/DLQ + CloudWatch alarms + `DatabaseUrl`/`BillingSecret`/`CORS_ORIGINS`/`MCP_ALLOWED_HOSTS` in `infra/stacks/brahmastra_stack.py`.
- [x] **[Frontend Contract & Demo Mode]** Deterministic zero-LLM Demo Mode reset (`POST /api/v1/demo/reset` in `src/brahmastra/api/v1/demo.py`), V1 capability flags on `/api/v1/health`, and honest `"handoff_brief_ready"` (`live_execution: false`) on approved action handoff (`src/brahmastra/api/v1/approvals.py`).
- [x] **[Quality & Evals]** Committed **DeepEval** build-loop suites (`tests/evals/`) with LangGraph `CallbackHandler` tracing (`boardroom` 4/4, `creative_studio` 3/3, `market_research` 3/3, `video_research` suite committed).
- [ ] **[AWS Deploy Gate]** Deploy `infra/` via Docker + AWS CDK CLI (`cdk deploy --parameters DatabaseUrl=...` using `brahmastra_app` in `.env.production.local`), and verify live Bedrock + `test_video_research_eval.py` once AWS Support lifts the account-level Bedrock restriction.
- [ ] **[Foundation]** 30-day hard deletion & GDPR export background jobs + Google OAuth / Magic Link login + OpenTelemetry / Sentry exporter integration.

---

## Phase 1: Prototype Core (Delivered for Dec 10 Milestone)

### 1.1 Automated Website Onboarding & Brand Context Synthesis
- [x] **[Okara Parity]** Live website onboarding (`POST /api/v1/workspaces/{workspace_id}/onboard-url`) crawling homepage + high-signal subpages, running baseline SEO/GEO audit, ingesting into Knowledge Brain, and generating **7 editable versioned Markdown Brand Context Documents** (`product_information`, `marketing_strategy`, `competitor_analysis`, `brand_voice`, `content_calendar`, `design_guide`, `llms_txt`).
- [x] **[Brahmastra Edge]** URL-free business profile onboarding (`POST /api/v1/workspaces/{workspace_id}/onboard-profile`) synthesizing all 7 Brand Context Documents from structured business info.
- [x] **[Okara Parity]** Persistent `general_instructions`, `writing_instructions`, and Knowledge Source Registry (`content_hash` deduplication, `fetched_at`, `consent_scope`, `ttl_hours`).

### 1.2 Deterministic Python SEO + GEO Audit Engine & Free Utilities
- [x] **[Okara Parity]** Live SEO, Technical & GEO auditor (`src/brahmastra/services/seo_auditor.py`, `/api/v1/seo/audit`): checks Title, Meta Description, H1/H2/H3, Canonical, Robots, Viewport, Open Graph, Twitter Cards, Image `alt`, TTFB, page weight, render-blocking scripts, `/robots.txt` AI bots (`GPTBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), `/sitemap.xml`, `/llms.txt`, and JSON-LD, queuing top fixes for human approval.
- [x] **[Okara Parity]** Free utility endpoints (`/api/v1/tools/*`): `llms-txt`, `robots-txt`, `sitemap-xml`, `meta-tags`, `meta-description` (3 SERP-scored variants), `schema-jsonld` (14 schema types + validation), `utm-builder` (15 presets + GA4 slug normalization + CSV export), and `humanize`.
- [ ] **[Okara Parity]** Google PageSpeed Insights / Lighthouse Core Web Vitals (`FCP`, `LCP`, `CLS`, `TBT`) runner + `llms-full.txt` deep site crawler.

### 1.3 Video Research Copilot, Content Brain & AI Boardroom
- [x] **[Brahmastra Edge]** Knowledge Brain ingestion & BM25 cited retrieval (`src/brahmastra/services/knowledge_brain.py`, `/api/v1/knowledge/*`).
- [x] **[Brahmastra Edge]** Compiled **LangGraph** Creator Video Research Chatbot & AI CMO chat (`src/brahmastra/services/video_research.py`, `/api/v1/chat/*`) with JSON + **SSE streaming** (`/stream`), structured 3-angle outputs (hooks, retention beats, thumbnail concepts, repurposing plans), and quota-guarded YouTube Data API v3 adapter (24h cache + `100 search.list` cap check).
- [x] **[Brahmastra Edge]** Content Brain Video Pipeline (`idea → pre_production → production → post_production → published`) + Curated Video Format Library (`/api/v1/videos/*`).
- [x] **[Brahmastra Edge]** Live Market Research Agent (`src/brahmastra/services/market_research.py`, `POST /api/v1/research/market`, `GET /api/v1/research/reports/{workspace_id}`) analyzing industry, competitors, target audience, market trends & opportunities with **references, source dates, and confidence levels**.
- [x] **[Brahmastra Edge]** Compiled **LangGraph** 7-Step Signature Workflow & 6-Role AI CMO Boardroom (`/api/v1/workflows/boardroom/run`): `AI CMO`, `Market Research Analyst`, `Audience Analyst`, `Creative Strategist`, `Performance Analyst`, and `Critical Reviewer`, plus full **6 Digital + 6 Traditional** channel plans, 3 budget scenarios, and campaign timelines.
- [x] **[Brahmastra Edge]** Creative & Production Studio (`src/brahmastra/services/creative_studio.py`, `POST /api/v1/creative/generate`, `POST /api/v1/creative/adapt`) generating concepts, social ideas, ad copy, video/radio scripts, billboard briefs, storyboards, moodboards & checklists with cross-format brand adaptation.

### 1.4 Approval-Gated Queue, Execution Tracking, Learning Loop & MCP
- [x] **[Okara Parity + Foundation]** Human-in-the-loop `ActionQueueItem` state machine (`/api/v1/approvals/queue/*`) blocking unapproved execution (`409 Conflict`), enforcing idempotency keys, writing audit trails, and supporting task assignment, progress tracking, deadlines & deliverable review (`PATCH /api/v1/approvals/queue/{item_id}/task`).
- [x] **[Foundation]** Performance Learning Loop (`/api/v1/outcomes/*`) evaluating digital & offline metrics (`ad_spend`, `clicks`, `leads`, `conversions`, `qr_scans`, `revenue` -> CPC/CPL/CPA/ROAS) against hypotheses (`exceeded`, `on_track`, `underperformed`) and feeding lessons into future chats and boardroom runs.
- [x] **[Okara Parity]** Streamable HTTP **MCP Server** (`/mcp`, `src/brahmastra/services/mcp_server.py`) exposing live SEO/GEO audits, Schema JSON-LD, UTM builder, workspace brand docs, and pending approvals.

---

## Phase 2–4: Alpha, Paid Beta & Commercial V1 Roadmap

- [ ] **[Okara Parity]** Read-only **GA4 & Google Search Console** OAuth sync (with GSC decay-triggered article refreshes & 24h automated website diff refreshes).
- [ ] **[Okara Parity]** **GEO Prompt Tracker** monitoring ChatGPT, Perplexity, Claude, and Gemini citations + Backlinks/Domain Authority provider integration.
- [ ] **[Okara Parity]** Edit-learning voice memory (`Learned voice lines`) + **17-language LTR/RTL localization**.
- [ ] **[Okara Parity]** Modular `ConnectorAdapter` integrations: **GitHub App PRs**, **WordPress / Webflow / Framer / Wix / HubSpot / Sanity** CMS publishing, **X / LinkedIn / Facebook / IG / TikTok** scheduling, paused **Google/Meta Ads** drafts, and read-only **WhatsApp / Telegram** digest bots.
- [ ] **[Brahmastra Edge]** **Google Meridian / Meta Robyn** MMM connector hooks & dedicated **Knowledge Brain** PDF/audio/podcast transcription pipeline (`Whisper` / cloud STT + `Temporal` durable workers).
- [ ] **[Foundation + Okara Parity]** Dual-currency **Stripe / Razorpay billing** (`USD` global + `INR` India pricing), two-bucket credit resets + top-up packs, agency volume discounts, and Enterprise SAML/OIDC SSO + E2EE chat.

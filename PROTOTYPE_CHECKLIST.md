# Project Brahmastra — Six Core Prototype Features & Okara Alignment Checklist

> **Last Updated:** December 7, 2026  
> **Verification Command:** `uv run pytest -v` (`18 passed, 18 skipped` offline; Neon `test` `NOBYPASSRLS` passed) & `uv run ruff check src tests infra alembic` (`All checks passed!`)  
> **Benchmark Reference:** [Comp.md](./Comp.md) (Okara AI Audit) & [BACKEND_CHECKLIST.md](./BACKEND_CHECKLIST.md)

---

## 1. Do the 6 Core Features Align with Okara AI?

**Yes — strong strategic alignment on core workflow, with intentional differentiation where Okara stops short:**

| # | Brahmastra Core Feature | Alignment with Okara (`Comp.md`) | Brahmastra's Competitive Edge |
|---|---|---|---|
| **1** | **Brand Workspace & Intelligence Profile** | **Direct Parity** — mirrors Okara's URL-led onboarding generating 7 editable Markdown brand docs (`Company` context) + persistent instructions. | Also supports **URL-free business-info onboarding** (`/onboard-profile`), versioned edits, and Knowledge Brain persistence. |
| **2** | **Live Market Research Agent** | **Aligned + Upgraded** — matches Okara's `Competitor Pulse` + live web/social lookups. | Enforces **references, source dates, confidence levels** (`high`/`medium`/`low`), and epistemic labels (`Verified`/`Estimated`/`Unknown`). |
| **3** | **AI CMO Boardroom** | **Exceeds Okara** — Okara offers a single `Talk to AI CMO` chat + siloed agents. | Convenes **6 specialized roles** (`AI CMO`, `Market Research Analyst`, `Audience Analyst`, `Creative Strategist`, `Performance Analyst`, `Critical Reviewer`) with explicit dissent. |
| **4** | **Unified Digital & Traditional Planner** | **Major Differentiator** — Okara is strictly digital-only. | Plans across **all 6 digital + all 6 traditional channels** with 3 budget scenarios and phased timelines. |
| **5** | **Creative & Production Studio** | **Expanded Parity** — Okara covers `Writer`, social posts, and SaaS `UGC Videos`. | Generates **campaign concepts, social ideas, ad copy, video/radio scripts, billboard briefs, storyboards, moodboards, checklists**, plus **cross-format adaptation**. |
| **6** | **Campaign Execution & Performance Intelligence** | **Expanded Parity** — Okara has `Agents Feed` approvals + GA4/GSC/Social tabs. | Adds **task assignment, progress tracking, deadlines, deliverable review**, plus **spend/clicks/leads/conversions/QR-scan** funnel & ROI diagnostics. |

---

## 2. Six Core Prototype Features — Implementation & Test Checklist

### Feature 1: Brand Workspace & Intelligence Profile
- [x] Website URL onboarding (`POST /api/v1/workspaces/{workspace_id}/onboard-url`) extracting SEO/GEO baseline, ingesting site pages, and generating 7 editable Brand Context Docs (`src/brahmastra/services/onboarding.py`).
- [x] Structured business-info onboarding without requiring a URL (`POST /api/v1/workspaces/{workspace_id}/onboard-profile`).
- [x] Persistent editable Brand Context Docs (`GET` / `PUT /api/v1/workspaces/{workspace_id}/documents/{doc_type}`) with version increments & tenant isolation (`src/brahmastra/api/v1/workspaces.py`).
- [x] Tested in `tests/test_end_to_end_api.py` & `tests/test_six_core_features.py`.

### Feature 2: Live Market Research Agent
- [x] Dedicated Market Research service & report model (`src/brahmastra/services/market_research.py`, `MarketResearchReport` in `src/brahmastra/models/entities.py`).
- [x] API routes (`POST /api/v1/research/market`, `GET /api/v1/research/reports/{workspace_id}` in `src/brahmastra/api/v1/research.py`).
- [x] Crawls competitor URLs (SSRF-protected), queries Knowledge Brain & optional YouTube trend pulse, and returns findings across `industry`, `competitors`, `target_audience`, `market_trends`, and `opportunities` with **references, source dates, and confidence levels**.
- [x] Auto-syncs verified findings into workspace `competitor_analysis` Brand Doc.
- [x] Tested in `tests/test_six_core_features.py` (with mocked live competitor HTML).

### Feature 3: AI CMO Boardroom
- [x] Compiled LangGraph workflow (`src/brahmastra/services/boardroom.py`, `POST /api/v1/workflows/boardroom/run`) including dedicated `Reviewer Agent` validation node (`reviewer_validation`).
- [x] Synthesizes all **6 specialized roles**: `AI CMO`, `Market Research Analyst`, `Audience Analyst`, `Creative Strategist`, `Performance Analyst`, and `Critical Reviewer` (dissent).
- [x] Grounds deliberation in workspace Brand Docs, SEO/GEO audit, Knowledge Brain citations, `MarketResearchReport` findings, and `PerformanceOutcome` lessons.
- [x] Tested in `tests/test_end_to_end_api.py` & `tests/test_six_core_features.py`.

### Feature 4: Unified Digital & Traditional Marketing Planner
- [x] Covers all **6 Digital channels** (`Social media marketing`, `Search engine optimization (SEO)`, `Paid advertising`, `Influencer marketing`, `Email marketing`, `Content marketing and digital PR`).
- [x] Covers all **6 Traditional channels** (`Newspaper and magazine advertising`, `Billboards and outdoor advertising`, `Television and radio advertising`, `Events and exhibitions`, `Brochures, flyers and pamphlets`, `Ground-level promotions and activations`).
- [x] Generates channel priorities, **3 budget allocation scenarios** (`Lean`, `Balanced`, `Scale`), measurement framework (GA4/UTMs + offline QR/MMM), and 4-week campaign timeline.
- [x] Tested in `tests/test_end_to_end_api.py` & `tests/test_six_core_features.py`.

### Feature 5: Creative & Production Studio
- [x] Creative & Production Studio service & ORM entity (`src/brahmastra/services/creative_studio.py`, `CreativeAsset` in `src/brahmastra/models/entities.py`).
- [x] API routes (`POST /api/v1/creative/generate`, `POST /api/v1/creative/adapt`, `GET /api/v1/creative/assets/{workspace_id}` in `src/brahmastra/api/v1/creative.py`).
- [x] Generates campaign concepts, social media content ideas, advertising copy, video scripts, radio scripts, billboard briefs, storyboards, moodboards, and production checklists.
- [x] Adapts a single campaign concept across multiple digital & traditional formats while enforcing workspace `brand_voice` and `design_guide`.
- [x] Tested in `tests/test_six_core_features.py`.

### Feature 6: Campaign Execution & Performance Intelligence
- [x] Human-in-the-loop approval gates (`approve`, `reject`, `execute` with `409 Conflict` guard & idempotency in `src/brahmastra/api/v1/approvals.py`).
- [x] Actionable task tracking (`PATCH /api/v1/approvals/queue/{item_id}/task`) supporting responsibility assignment (`assignee_name`), progress tracking (`todo`, `in_progress`, `in_review`, `completed`, `blocked`), deadlines (`due_date`), deliverable submission, and review feedback.
- [x] Performance Intelligence & Learning Loop (`src/brahmastra/services/learning_loop.py`, `POST /api/v1/outcomes/record`, `GET /api/v1/outcomes/summary/{workspace_id}`) analyzing `ad_spend`, `impressions`, `clicks`, `leads`, `conversions`, `qr_scans`, and `revenue` (CPC, CPL, CPA, ROAS, QR-to-conversion rate), comparing vs. objectives, and generating next-campaign recommendations.
- [x] Tested in `tests/test_end_to_end_api.py` & `tests/test_six_core_features.py`.

---

## 3. AWS Small-Scale Backend Deployment Checklist

### Code, Database & IaC Readiness (Completed & Verified)
- [x] PostgreSQL `asyncpg` driver, Neon URL normalization, Alembic migrations (`0001_initial` + `0002_scope_job_idempotency`), 20-table `FORCE ROW LEVEL SECURITY` (`infra/sql/rls_policies.sql`), and restricted `NOBYPASSRLS` role (`brahmastra_app`) applied & verified on Neon `production` (`br-billowing-dust-biih8yzn`).
- [x] Amazon Bedrock Converse API (`bedrock-runtime`, explicit `maxTokens`, adaptive retry) wired in `src/brahmastra/core/aws.py`, `src/brahmastra/core/llm.py`, and `.env.example` (`USE_AWS_BEDROCK=true`, `AWS_REGION`).
- [x] Amazon S3 encrypted artifact store (`ServerSideEncryption="AES256"`) and SQS async dispatcher wired in `src/brahmastra/core/aws.py`, `onboarding.py`, `creative_studio.py`, and `jobs.py`.
- [x] AWS Lambda unified entrypoint (`src/brahmastra/lambda_handler.py` via Mangum + SQS batch-failure handler), container builds (`Dockerfile`, `Dockerfile.lambda`), and AWS CDK Python stack (`infra/app.py`, `infra/stacks/brahmastra_stack.py` with `DatabaseUrl`, `BrahmastraBillingSecret`, `CORS_ORIGINS`, `MCP_ALLOWED_HOSTS`, and CloudWatch DLQ/error alarms).
- [x] Pure-ASGI structured JSON access logs, SSRF per-hop redirect + IPv6 validation, rightmost `X-Forwarded-For` + `/tools/*` throttling, billing-secret top-up guard, and deterministic Demo Mode reset (`POST /api/v1/demo/reset`).

### Infrastructure Provisioning (Remaining AWS Steps)
- [ ] On a host/CI runner with Docker + AWS CDK CLI installed: bootstrap CDK (`cdk bootstrap aws://$ACCOUNT/$REGION`) and deploy `infra/` (`cdk synth` -> `cdk deploy --parameters DatabaseUrl=...` using `.env.production.local`).
- [ ] Verify live **Amazon Bedrock** inference & `tests/evals/test_video_research_eval.py` once AWS Support lifts the account-level Bedrock restriction, and set **AWS Budgets** billing alerts (e.g., `$20-$50/mo`).

# Project Brahmastra — Python Backend

Universal Marketing & Content Intelligence backend built with **FastAPI**, **LangGraph**, **SQLAlchemy 2.0 (async)**, **LiteLLM**, and the **Model Context Protocol (`mcp`)**, grounded in [Project-Brahmastra Kundli (2).pdf](./Project-Brahmastra%20Kundli%20(2).pdf) and benchmarked against Okara in [Comp.md](./Comp.md).

## Key Capabilities

1. **Multi-Tenant Brand Workspaces & Website Onboarding (`/api/v1/workspaces`)**
   - Strict role-based workspace isolation (`owner`, `editor`, `reviewer`, `viewer`).
   - One-step URL onboarding (`/onboard-url`) that crawls the site, runs a baseline SEO/GEO audit, ingests pages into the Knowledge Brain, and generates 7 editable Markdown documents (`product_information`, `marketing_strategy`, `competitor_analysis`, `brand_voice`, `content_calendar`, `design_guide`, `llms_txt`).
2. **Live SEO, Technical & GEO Auditor (`/api/v1/seo`)**
   - SSRF-safe async crawler evaluating Title, Meta Description, H1/H2/H3 structure, Canonical, Robots, Open Graph, Twitter Cards, Image `alt` coverage, TTFB, JSON-LD, `/robots.txt`, `/sitemap.xml`, `/llms.txt`, and AI bot readiness (`GPTBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`).
   - Automatically queues prioritized fixes into the human-in-the-loop approval feed.
3. **Free Creator & SEO Utility Toolkit (`/api/v1/tools`)**
   - `llms.txt` Generator, `robots.txt` Checker/Generator, `sitemap.xml` Cleaner/Generator, Meta Tag Checker, AI Meta Description Generator (3 SERP-scored variants), Schema JSON-LD Validator (14 schema types), GA4 UTM Builder (15 presets + CSV export), and Copy Humanizer.
4. **Video Content Research Chatbot & Talk-to-AI-CMO (`/api/v1/chat`, `/api/v1/videos`)**
   - Compiled **LangGraph** research assistant (`video_research`, `ai_cmo`, `knowledge_qa`) with JSON + **SSE streaming** (`/stream`).
   - Quota-aware YouTube Data API v3 adapter (respecting the `100 search.list` daily cap with 24h workspace caching) and epistemic labeling (`Verified`, `Estimated`, `Strategic recommendation`, `Unknown / insufficient data`).
   - Generates 3 video angles with 3 hooks each, retention beat outlines, thumbnail concepts, and cross-channel repurposing plans, promotable into the Content Brain lifecycle (`idea → pre_production → production → post_production → published`).
5. **AI Boardroom & 7-Step Signature Workflow (`/api/v1/workflows/boardroom/run`)**
   - Orchestrates `Understand → Research → Deliberate → Plan → Brief → Coordinate → Learn` with selective multi-perspective deliberation (including Critical Reviewer dissent), universal **Digital + Traditional/Physical** channel plans, creative briefs, and cost/latency telemetry.
6. **Human-in-the-Loop Approvals, Learning Loop & Cost Telemetry (`/api/v1/approvals`, `/api/v1/outcomes`, `/api/v1/telemetry`)**
   - Enforces explicit human approval before execution (`409 Conflict` if unapproved) with idempotent execution keys and immutable audit logs.
   - Records digital and offline outcomes (including QR/POS/brand-lift/geo-lift/MMM readiness) to calibrate future runs.
7. **External AI Assistant MCP Server (`/mcp`)**
   - Streamable HTTP MCP server exposing `audit_url_seo_geo`, `generate_schema_markup`, `build_utm_link`, `get_workspace_brand_context`, and `list_pending_approvals`.

## Quickstart

```powershell
# 1. Install dependencies
uv sync

# 2. Configure environment (optional LLM/YouTube API keys; works offline out of the box)
Copy-Item .env.example .env

# 3. Run the FastAPI server
uv run uvicorn brahmastra.main:app --reload --port 8000
```

- Interactive Swagger Docs: `http://127.0.0.1:8000/docs`
- Health Endpoint: `http://127.0.0.1:8000/api/v1/health`
- MCP Endpoint: `http://127.0.0.1:8000/mcp`

## Testing & Linting

```powershell
uv run pytest -v
uv run ruff check src tests infra
```

## GCP Deployment (Primary Target Architecture)

Matches the modular monolith + separate worker architecture (`Cloud Run API` + `Cloud Run Worker` + `Cloud SQL PostgreSQL/pgvector` + `Google Cloud Storage` + `Cloud Tasks`):

- **API & Separate Worker Entrypoints:** `brahmastra.main:app` ([Dockerfile](./Dockerfile)) and `brahmastra.worker:worker_app` ([Dockerfile.worker](./Dockerfile.worker)), automated in [infra/gcp/cloudbuild.yaml](./infra/gcp/cloudbuild.yaml).
- **Multi-Tenancy & RLS:** `Organization -> OrganizationMembership -> Workspace (Brand) -> Campaign` enforced in [deps.py](./src/brahmastra/api/deps.py) and PostgreSQL Row-Level Security SQL in [infra/gcp/rls_policies.sql](./infra/gcp/rls_policies.sql).
- **Storage & Async Jobs:** Configure `GCS_BUCKET`, `GCP_PROJECT_ID`, `GCP_LOCATION`, `CLOUD_TASKS_QUEUE`, `WORKER_SERVICE_URL`, and `WORKER_SHARED_SECRET` in `.env` (or Google Secret Manager).

## Small-Scale AWS Deployment (Alternative)

The backend is structured to run locally with zero cloud dependencies (`sqlite+aiosqlite`) and scale onto AWS cleanly:

- **Compute:** `src/brahmastra/lambda_handler.py` wraps FastAPI with `Mangum` and handles SQS worker batches (`Dockerfile.lambda` for AWS Lambda + HTTP API Gateway, or `Dockerfile` for AWS App Runner / ECS Fargate).
- **LLM Inference:** Set `USE_AWS_BEDROCK=true` and `AWS_REGION=ap-south-1` to invoke **Amazon Bedrock Converse API** (`src/brahmastra/core/aws.py`) via IAM role permissions with explicit `maxTokens` and adaptive retries.
- **Database & Storage:** Point `DATABASE_URL` to **Amazon Aurora DSQL** or **Amazon Aurora PostgreSQL (serverless)** (`postgresql+asyncpg://...`), and set `AWS_S3_BUCKET` / `AWS_SQS_QUEUE_URL` for encrypted artifact archiving and async job dispatch.
- **Infrastructure as Code:** See `infra/app.py` and `infra/stacks/brahmastra_stack.py` (`aws-cdk-lib` Python stack provisioning private S3, SQS + DLQ, Secrets Manager, scoped Bedrock IAM, and API Gateway + Lambda).

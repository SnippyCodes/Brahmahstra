# Competitive Intelligence & Product Blueprint: Okara AI vs. Project Brahmastra

> **Research Date:** December 4, 2026  
> **Primary Subject:** [Okara AI (`https://okara.ai/`)](https://okara.ai/) — Public Product, Agents, Tools, Integrations, Pricing & Docs Audit  
> **Internal Reference:** [Project-Brahmastra Kundli (2).pdf](./Project-Brahmastra%20Kundli%20(2).pdf) (Working Strategy Document, 14 Nov 2026)  
> **Verification Scope:** All Okara observations in this document were collected directly from Okara's public pages in an isolated browser session on December 4, 2026, without bypassing authentication gates.

---

## 1. Executive Summary & Market Positioning

**Okara** (operated by **StreamOye Pte Ltd**, Singapore; launched March 2026 by CEO **Fatima Rizwan**) positions itself as *"the AI CMO that automates marketing and growth everywhere."* Its core commercial hook is replacing a **$13,000+/month** traditional marketing team/agency stack—broken down by Okara as a full-time marketer ($5,000), SEO agency ($4,000), content writer ($1,500), social media manager ($1,500), Reddit/community growth ($1,000), plus GEO & 24/7 availability—with a self-serve agent suite starting at **$129/month**.

### Public Traction & Proof Claims
- **Scale Claims:** Advertises *"150,000+ businesses"* on Okara (homepage timeline cites `14M` launch video views in March 2026, `10+` agents shipped Apr–Jul 2026, and `150K websites` by August 2026).
- **Partner & Customer References:** Links to infrastructure/billing case studies with Vercel (*"How Okara runs CMO agents for 120,000 companies on Vercel"*), Stripe, and Deel. Published customer case studies include **Docquity** (500K-doctor network), **Relate** (`+105%` organic clicks), **HeMed** (`+56%` GA4 sessions), **Foremark Legal** (`385K+` launch views), **Unlayer** (`171.6K` views in 24h), **Lovie** (`+56%` avg search position), **Qlero** (`8.5x` search impressions), **PuppyDog**, **WIS Accountancy**, and **Synergy**.
- **20+ Vertical Playbooks (`/marketing-automation`):** Dedicated automation landing pages for SaaS, startups, tech companies, agencies, ecommerce, healthcare, law firms, real estate, financial advisors, insurance, restaurants, hotels, travel, gyms, nonprofits, and small businesses.

### Observed Public Discrepancies (Important for Benchmarking)
1. **Trial Framing:** Homepage, pricing, agent pages, and integration pages market a **"$1 for 7 days"** trial (auto-converting to the paid tier unless cancelled; one per person/card), whereas `/docs/plans` still mentions a *"7-day free trial"*.
2. **Quota Numbers on `/pricing`:** Lite feature cards advertise *"20 prompts tracked on ChatGPT and Google AI"* and *"60+ X posts a month"*, while the comparison matrix below lists AI Search Prompts Tracked as **"Up to 15"** and X/Twitter posts as **"Minimum 30 per month"**.
3. **Agent Count & Broken/Upcoming Routes:** Nav menus and `/login` advertise **11 agents** (`"11 AGENTS INCLUDED"`), docs also document a **Hacker News Agent** (`Pro plan only`), `/docs/dashboard/agents-feed` links to `/agent/hackernews` (which currently returns **404**), and free tool pages list **Link Broker Agent (`SOON`)**, **YouTube (`SOON`)**, and **Link Building (`Coming soon`)**.

---

## 2. Core AI CMO Architecture & Workspace Mechanics

Okara centers its experience around a website-first automated onboarding loop followed by human-gated daily execution:

### 2.1 The 3-Step AI CMO Loop
1. **Research & Context Synthesis (`2–5 min` onboarding via AI CMO Terminal):**
   - Crawls the target website's homepage, pricing page, and sitemap-linked public pages; executes an initial SEO audit and detects competitor and channel opportunities.
   - Auto-generates **7 editable Markdown context documents** in the **Company** panel:
     1. `product-information.md` (Product Information)
     2. `marketing-strategy.md` (30-day Marketing Strategy)
     3. `competitor-analysis.md` (Competitor Analysis, paired with `Competitor Pulse`)
     4. `brand-voice.md` (Brand Voice & style guidelines)
     5. `content-strategy.md` (Content Strategy & monthly 30-article Content Calendar)
     6. `Design Guide` (visual rules enforced across articles, ad creatives, and UGC)
     7. `llms.txt` (AI-crawler index file)
   - Supports persistent project-wide **General Instructions** (`Changelog v10.1`, Dec 4, 2026) and agent-specific **Writing Instructions** (tone, include/avoid keywords, target region, priority subreddits).
2. **Daily Execution Queue (`Agents Feed` / `To Do`):**
   - Agents output reviewable action cards in `Agents Feed` (`Current` & `Archived` tabs): `SEO Recommendation`, `Reddit Thread`, `X Post`, `LinkedIn Post`, `Facebook Post`, `Article`, `Hacker News Pitch`, `GEO Recommendation`, `UGC Video`, and `Influencer Campaign`.
   - **Human-in-the-Loop Safety:** Never auto-posts to Reddit or Hacker News, never spends ad budget automatically, and creates Google Search campaigns paused. Optional auto-publish exists for connected CMS platforms and scheduled social posts (X, LinkedIn, Facebook, IG, TikTok).
3. **Publish, Refresh & Analytics:**
   - Supports 1-click CMS drafts/publishes, scheduled social calendars, or GitHub Pull Requests.
   - Analytics refresh every 6 hours (with GA4/GSC traffic syncing 3x/day at `9am`, `2pm`, `7pm` per traffic docs; `/docs/faq` notes daily sync).

### 2.2 Workspace & Operational Features
- **Talk to AI CMO (`/docs/dashboard/talk-to-ai-cmo`):** Conversational command interface providing daily morning rundowns, strategy Q&A, live Google PageSpeed checks (`v9.4`), image generation/editing (`1:1`, `3:2`, `2:3`, `4:3`, `3:4`, `16:9`, `9:16`; Standard 5 credits / HD 3x 15 credits; persistent image instructions up to 2,000 chars), **context pills** (`+` / Attach, `@Agent`, Connectors), and live community lookups (`100` recent X posts = 2 credits, `50` LinkedIn posts, `25` Reddit thread picks = 2 credits).
- **Multiple Projects (`/docs/features/multi-project`):** Strict workspace isolation (separate URL, strategy docs, audits, Agents Feed, analytics, integrations) billed per additional project.
- **Team Sharing (`/docs/features/team-sharing`):** 7-day email invite links (no Okara account needed for teammates) granting access to Agents Feed, Analytics, Talk to AI CMO, and docs while hiding billing/integrations/admin settings; also offers read-only **Shareable Links** for external stakeholders.
- **Website Refresh (`/docs/features/website-refresh`):** Regenerates strategy docs and competitor lists manually (24h cooldown, 10 credits, 2–4 min) or automatically on major homepage/pricing diffs.
- **Localization (`/docs/features/localization`):** Full content generation and cached on-demand translation across **17 languages** (15 LTR: English, German, Spanish, French, Portuguese, Italian, Dutch, Swedish, Russian, Turkish, Hindi, Korean, Japanese, Chinese Simplified, Chinese Traditional; 2 RTL: Arabic, Urdu).
- **Auto SEO Fixes (`/docs/features/seo-fixes`):** WordPress auto-fixes all 7 supported tag types via Okara SEO AutoFix plugin (`meta description`, `title`, `OG`, `Twitter Card`, `image alt`, `missing H1`, `canonical`); Webflow auto-fixes 5 metadata/alt types via API (H1 & canonical remain manual/GitHub PR).

---

## 3. Complete AI Agent Catalog

| Agent | URL | Plan Tier | Core Function, Volume & Guardrails |
|---|---|---|---|
| **SEO Agent** | `/agent/seo` | Lite, Pro, Ent | Daily site crawl, mobile+desktop Core Web Vitals (`FCP, LCP, CLS, TBT`), on-page & backlink checks, SERP monitoring, Competitor Pulse, GSC/GA4 insights, **2 prioritized fixes/day**. |
| **GEO Agent** | `/agent/geo` | Lite, Pro, Ent | Tracks brand visibility & sentiment across **ChatGPT, Perplexity, Claude, Gemini** (& Google AI Overviews); 0–100 GEO score, competitor share-of-voice, Top Buyer Prompts, citation outreach drafts, `llms.txt`, **2 daily GEO fixes/day** (capped at 15–20 tracked prompts on Lite). |
| **Coding Agent** | `/agent/coding` | Lite, Pro, Ent | GitHub App on selected repos; opens daily **GitHub Pull Requests** fixing JSON-LD schema, canonicals, meta tags, `llms.txt`, and FAQ schema directly in source code (never pushes/merges directly to default branch). |
| **Ads Agent** | `/agent/ads` | Lite, Pro, Ent | Builds **Google Search** campaigns (single landing-page focus, Keyword Planner/GSC research, responsive search ads, suggested budget; created paused) + **Meta image ads** for FB/IG; plain-English GA4 performance Q&A (reads free; setup/edits cost credits). |
| **Influencer Agent** | `/agent/influencer` | Lite, Pro, Ent | End-to-end brief-to-payout in chat across **X & LinkedIn** (IG, YouTube, TikTok marked `SOON`); 400+ creators, 48h creator response SLA, 2+ days advance scheduling, auto-negotiation & payout; **10% platform commission on spend**. |
| **X (Twitter) Agent** | `/agent/twitter` | Lite, Pro, Ent | Daily tweets/threads/Premium long posts (`30–60+/mo`), 1-click tone rewrites (`Punchy / Professional / Casual`), **Learns From Your Edits** (`Learned voice lines`), AI banners, shared calendar with LinkedIn. |
| **Reddit Agent** | `/agent/reddit` | **Pro**, Ent | Monitors brand/competitor/priority subreddits for high-intent threads (`60+ replies/mo`), summarizes subreddit rules, drafts value-first replies & original posts; **manual copy-paste only** to avoid anti-spam bans. |
| **Writer Agent** | `/agent/writer` | **Pro**, Ent | Daily no-prompt SEO/GEO articles (`30+/mo`), internal linking, hero & social images, section rewrites, **Refresh Live Articles In Place** on GSC query decay, draft/auto-publish to 7 CMS/repo targets. |
| **LinkedIn Agent** | `/agent/linkedin` | **Pro**, Ent | Founder-voice posts & long-form articles (`60+/mo`), `Thought Leader / Conversational / Direct` rewrites, edit-learning, personal profile (60-day OAuth) + Company Page support + reactor analytics. |
| **Facebook Agent** | `/agent/facebook` | **Pro**, Ent | Shipped `v9.4` (Nov 27, 2026); `60+` Page posts/month (text, image, UGC video), 1-click cross-post from X/LinkedIn, scheduling, engagement & media-view analytics. |
| **UGC Videos Agent** | `/agent/ugc-video` | **Pro**, Ent | Brief-to-UGC short videos (`Min 30/mo`) without an avatar library; **6 aspect ratios** (`9:16, 16:9, 1:1, 4:3, 3:4, 21:9`), up to `720p`, `~10 min` render, US/UK/AU/IE accents, upfront credit pricing (`60` credits for 15s / `4–10 credits/sec`), MP4 export + IG Reels / TikTok / FB scheduling. |
| **Hacker News Agent** | `/docs/channels/hacker-news` *(404 on `/agent/hackernews`)* | **Pro** | Generates 3 hype-free, emoji-free **Show HN** pitch options (title + 80–150 word builder story) for manual submission. |
| **Link Broker Agent** | Shown `SOON` on `/tools/*` | Upcoming | Advertised as automated backlink building and link outreach management. |

---

## 4. Analytics Suite (6 Dashboard Tabs)

1. **SEO (`/docs/dashboard/analytics/seo`):** 0–100 Health Score, desktop vs mobile Core Web Vitals (`FCP, LCP, CLS, TBT`), page-level meta/H1-H2/word-count/readability checks, site file verification (`robots.txt, sitemap.xml, llms.txt`), severity-sorted Issues List (`Fix` / `Mark done`), and Passed Checks.
2. **Links (`/docs/dashboard/analytics/links` — Paid):** Total backlinks, unique referring domains, Spam Score, Link Health Breakdown (`Healthy, Moderate, At risk, Toxic`), Top Referring Domains by authority, TLD breakdown.
3. **GEO (`/docs/dashboard/analytics/geo` — Paid):** 0–100 GEO Score, AI Readiness technical checklist, AI web mentions, Top Citation Sources (outreach targets), AI Keyword Data, Competitor GEO score comparison, Top Prompts tracked across AI engines.
4. **Technical (`/docs/dashboard/analytics/technical`):** Raw page timings (`TTFB, DOM Content Loaded, Page Load Time, Page Size`), render-blocking assets, keyword/topic relevance, OG/Twitter Card tags, H1/H2/H3 structure, broken links/images/assets.
5. **Traffic (`/docs/dashboard/analytics/traffic` — Paid + Google OAuth):** Read-only sync of **GA4** (`Sessions, Users, Pageviews, Bounce rate, Top pages`) and **GSC** (`Clicks, Impressions, Average CTR, Average position, Top queries, Top pages`).
6. **Social (`/docs/dashboard/analytics/social`):** Unified metrics across X, LinkedIn, Instagram, TikTok, and Facebook (`Impressions/Views, Likes/Reactions, Comments, Reposts/Shares, Saves, Follower delta, Top posts`, X posting cadence), explicitly documenting platform API caveats (IG hides counts <5; TikTok requires Business app + 24–48h lag; FB uses media views after Meta retired Page impressions in 2026).

---

## 5. Free Public SEO & Marketing Tools (`/tools/*`), MCP & Secure Chat

### 5.1 Nine Free Public Tools (Top-of-Funnel Acquisition Engine)
| Tool | URL | Functional Specs |
|---|---|---|
| **AI Humanizer** | `/tools/ai-humanizer` | 3 tones (`Balanced, Casual, Professional`), up to `5,000` chars/run, streaming rewrite, word/char counters, `.txt` export. |
| **llms.txt Generator** | `/tools/llms-txt-generator` | Crawls public site + sitemap (~30s), excludes nav/footers/`noindex`/`robots`-blocked pages, emits `llms.txt` & `llms-full.txt`. |
| **AI Meta Description Generator** | `/tools/meta-description-generator` | `Generate` or `Check existing` modes; 3 tones (`Default, Persuasive, Concise`); 3 editable variants with `120–155` char indicator & live Google SERP preview. |
| **Meta Tag Checker & Analyzer** | `/tools/meta-tag-checker` | Fetches live HTML and audits Title, Meta Description, OG, Twitter Card, Canonical, Robots, Viewport, H1 + social/search previews. |
| **Robots.txt Generator & Checker** | `/tools/robots-txt-generator` | Audits live `/robots.txt`, preserves rules, appends valid `Sitemap:` directives, UTF-8 export. |
| **Sitemap.xml Generator & Checker** | `/tools/sitemap-xml-generator` | Inspects `/sitemap.xml` + same-site homepage links, keeps valid `lastmod`, strips query strings/fragments/dupes/external URLs, emits standards-compliant XML. |
| **UTM Builder** | `/tools/utm-builder` | Single & Bulk CSV mode; **14 channel presets** (Google/Meta/IG/LinkedIn/X/Reddit Ads, organic socials, newsletters, lifecycle, affiliate, podcast, QR); GA4 lowercase/hyphen normalization + validation. |
| **X Video Downloader** | `/tools/x-video-downloader` | Extracts public `x.com` post videos/GIFs with in-browser preview and multi-resolution MP4 download without login. |
| **Schema Markup Generator** | `/tools/schema-markup-generator` | Generates raw JSON-LD or `<script>` tags with live Google field validation across **12 schema types** (`Article/BlogPosting/NewsArticle`, `FAQPage`, `Product`, `Organization`, `LocalBusiness`, `BreadcrumbList`, `HowTo`, `Event`, `WebSite`, `SoftwareApplication`, `VideoObject`, `Person`). |

### 5.2 Okara MCP Server (`/mcp`) & Okara Secure Chat (`/chat`)
- **Okara MCP (`https://okara.ai/api/mcp`):** Included on all paid plans (`1` credit/tool call via OAuth from `Settings → MCP`, no API key required). Supported clients include **ChatGPT, Claude, Grok, Muse (Meta AI), Claude Code, Codex, Cursor**. Exposes audit data, GA4/GSC metrics, content drafting, CMS draft push, and UGC script workflows while preserving human-in-the-loop safety guards.
- **Okara Secure Chat (`/chat`):** Public encrypted AI chat positioning privacy with open-source models (`GPT-OSS 120B` default selector), `AI Humanizer` tool toggle, `5MB` document/image uploads (`JPEG, PNG, PDF, DOCX, DOC, TXT, MD, CSV, XLSX, XLS, JSON`), and *"Encrypted / Never used for training / True deletion"* badges (note: `/whitepaper` currently redirects to `/`).

---

## 6. Integrations, Content Libraries & Ecosystem

### 6.1 Integrations Catalog (17 Dedicated Pages under `/integration/*`)
Each integration page documents exact scopes, write boundaries, and **"Never Touched"** guarantees:
- **CMS & Code (7):** WordPress (OAuth / App Password + SEO AutoFix plugin; never touches theme/users/settings), Webflow (API token; never touches designs/forms/ecommerce), Framer (Project API key; never touches canvas/components), Wix (API key; never touches store/bookings/pages), HubSpot (Service key; never touches CRM contacts/deals/emails), Sanity (API token; never touches Studio/members/billing), GitHub (GitHub App opening branch PRs; never pushes/merges directly to default branch).
- **Analytics & Ads (3):** Google Search Console (`webmasters.readonly`), Google Analytics GA4 (`analytics.readonly`), Google Ads (`adwords` + Meta Ads via Ads Agent; never touches billing/payment methods).
- **Social Publishing (5):** X/Twitter (OAuth 1.0a; never touches DMs/likes/follows), LinkedIn (60-day OAuth + Company Page; never touches messages/connections), Instagram (Business/Creator OAuth for Reels; never touches DMs/comments/followers), TikTok (OAuth with per-video privacy controls; never touches messages/comments), Facebook (Pages OAuth; never touches personal profile/friends/messages).
- **Chat / Daily Digest (2):** WhatsApp & Telegram (6-char verification code; strictly read-only bot Q&A + daily digests, cannot publish).

### 6.2 Creator Video Research, Content Libraries & Growth Programs
- **Launch Library (`/launch-library`):** Searchable directory of **450+ software launch videos on X** across **18 categories**, sortable by most viewed / newest — serves as creator inspiration & launch-video benchmark research.
- **Marketing Skills Library (`/skills`):** **79 downloadable `SKILL.md` agent skills** across 9 domains (`Writer 42, SEO 16, GEO 6, Growth 6, X 3, Influencer 2, LinkedIn 2, Hacker News 1, Reddit 1`; login required for full `.md` download).
- **Prompt Packs (`/prompts`):** **15 role-based prompt packs** (Writers, Marketers, SEO Specialists, Agencies, PR, Content Creators, Social Media Managers, etc.).
- **Handbooks & Utilities:** *Viral Launch Handbook* (`/viral-launch-x-handbook`), *Marketing to AI Agents Handbook* (`/blog/marketing-ai-agents-handbook`, 9 chapters), *SF Tech Week Planner* (`/sf-tech-week`, scores 1,713 events against LinkedIn + industry/goal tags), **Creators Network** (`/creators`, 400+ creators, 5K+ LinkedIn follower floor, YouTube `SOON`), **Agency Program** (`/agency`), and **Affiliate Program** (`/affiliates`, impact.com, 20% recurring for 6 months, $0 payout threshold).

---

## 7. Pricing, Credit Economy, Infrastructure & Governance

### 7.1 Pricing Tiers (`/pricing`, `/docs/plans`, `/agency`)
| Tier | Monthly | Annual Equivalent | Key Allowances & Scope |
|---|---|---|---|
| **Free Plan** | `$0` | `$0` | Post-onboarding option: website analysis, initial strategy doc, competitor list, basic SEO audit. |
| **Trial** | `$1` for 7 days | — | Lite or Pro preview (1 per person/card; auto-converts unless cancelled; `/docs/plans` still says "free trial"). |
| **AI CMO Lite** | `$129/mo` | `$108/mo` (`$1,290/yr`) | `2,000 credits/mo`. SEO, GEO, Influencer (+10% spend fee), X, Coding (GitHub PRs), Ads, Okara MCP, Talk to AI CMO, GSC/GA4, `llms.txt`, Refresh, Team Sharing, 1 project (add-ons extra). |
| **AI CMO Pro** | `$249/mo` | `$208/mo` (`$2,490/yr`) | `2,000 credits/mo`. Everything in Lite + **Reddit**, **Writer** (30+ articles & 7-CMS publish), **LinkedIn**, **Facebook**, **UGC Videos** (30+ videos & IG/TikTok/FB publish), **Hacker News**. |
| **Agency Volume** | `$129 → $78/client` | `$1,290 → $774/yr` | Isolated client workspaces; progressive discounts: #1 `$129`, #2 `$117` (10% off), #3 `$104` (20% off), #4 `$91` (30% off), #5+ `$78` (`$77.40`/40% off). |
| **Enterprise** | Custom | Custom | RBAC (edit vs publish), Enterprise SSO, audit logs, SLA, private Slack, custom multi-site rates. |

### 7.2 Credit Economics (`/docs/credits`)
- Monthly `2,000`-credit pool resets on billing date (no rollover; typical heavy Pro usage `~1,700/mo`; 0 credits pauses scheduled agents & chat).
- **Published Action Costs:** UGC Video `60` (default 15s; `4–10/sec`, example sheet `120` for 12s 720p) · Google Ads setup `~25` · Meta Ad creative `20/ad` (`~7` setup, `10` AI edit, `~1` publish) · Article `18` (+`5` image) · SEO/GEO Analysis `10` · Website Refresh `10` · Hacker News `9` · Reddit `8` · LinkedIn `7` · X post `5` · Chat image `5` (Standard) / `15` (HD 3x) · Live X/Reddit lookup `2` · MCP tool call `1` · GA4/Ads insights `0` (Free).
- **Non-Expiring Top-Ups:** Starter `860/$45` · Growth `2,000/$90` · Scale `4,600/$180`.
- **Refund Policy (`/refund-policy`):** Non-refundable renewals/unused cycles except verified bugs demonstrated on live support call (`5–10` business days).

### 7.3 AI Infrastructure, Privacy & Subprocessors (`/privacy`, `/subprocessors`, `/cookies`)
- **Hybrid Model Stack:** Combines open-source models (`GPT-OSS 120B` visible on `/chat`, Replicate/self-hosted) with commercial zero-training APIs (**OpenAI, Anthropic, Amazon Bedrock**). Customer crawl & chat Service Data is never used for training and is purged/anonymized within 30 days of account deletion.
- **17 Disclosed Subprocessors:** AWS (SG/US), Vercel, Replicate, OpenAI, Anthropic, Stripe, ConvertKit, Resend, Google Analytics, PostHog, impact.com, Rewardful, Twitter Pixel, Reddit Pixel, Google Ads, Supabase, Upstash (Redis + vector DB + queue).
- **Privacy Controls:** Honors Global Privacy Control (GPC) signals; uses `__Secure-authjs.session-token` and `e2ee_session_token` for end-to-end encrypted chat sessions; attributes OpenAI ChatGPT ads (`__obref`, `oaiq_cs`) and creator campaigns (`ugc_vid_*`).

---

## 8. Strategic Comparison & Differentiation Blueprint for Project Brahmastra

Synthesizing Okara's public capabilities with [Project-Brahmastra Kundli (2).pdf](./Project-Brahmastra%20Kundli%20(2).pdf) reveals clear structural gaps where Project Brahmastra can out-execute Okara—especially for **content creators**, **agencies**, and **full-funnel marketing teams**.

### 8.1 Side-by-Side Capability Matrix

| Dimension | Okara AI (Observed Dec 2026) | Project Brahmastra (Brief + Target Architecture) |
|---|---|---|
| **Core Thesis** | Automated digital execution agents + daily `Agents Feed` | **Universal Marketing & Content Intelligence**: strategy-to-execution orchestration layer sitting above channels, creators & tools |
| **Channel Scope** | Digital-only (SEO/GEO, X, LinkedIn, Reddit, FB, IG, TikTok, HN, Search/Meta Ads) | **Digital + Traditional / Offline** (YouTube, Social, SEO/GEO, Email/WhatsApp + OOH, Broadcast, Print, Retail/Events, Offline PR) |
| **Content Creator & Video Research** | YouTube marked **`SOON`**; `Launch Library` is static X launch videos; `UGC Videos` makes short SaaS ad clips | **First-class Video Content Research Chatbot & Content Brain**: topic/outlier discovery, audience question mining, hook/angle synthesis, scripts, storyboards, packaging & repurposing, quota-aware YouTube research |
| **Decision Architecture** | Single AI CMO chat + specialist channel agents | **AI Boardroom**: selective multi-perspective deliberation (CMO, Researcher, Audience Analyst, Creative Director, Performance Analyst, Critical Reviewer) with explicit dissent & trade-offs |
| **Epistemic Trust & Evidence** | Helpful outputs, but no standardized confidence taxonomy | **Mandatory Evidence Labels**: `Verified` (source + date), `Estimated` (assumptions + sensitivity), `Strategic recommendation` (rationale + alternatives), `Unknown / insufficient data` |
| **Three Connected Brains** | Strong Company Markdown docs (`Marketing Brain` equivalent) | Unified foundation powering **Marketing Brain (AI CMO)** + **Content Brain (Content Guru)** + **Knowledge Brain** + **Shared Performance Intelligence** |
| **Measurement & Learning Loop** | GA4/GSC/Social dashboard tabs + GSC-triggered article refresh | Hypothesis-vs-Outcome learning loop spanning digital metrics AND offline measurement (QR/promo codes, POS, brand-lift, geo experiments, Meridian/Robyn MMM) |
| **Cost & Model Governance** | User-facing 2,000-credit pool; opaque internal token spend | **Cost-per-workflow observability**, staged topic filtering, cheap-screening vs premium-reasoning model routing, capped loop depths |
| **Technical SEO & Free Utilities** | Strong suite (9 free tools, Lighthouse/CWV, GEO prompts, GitHub PRs, `llms.txt`) | **Full SEO + GEO Audit Engine & Creator Utilities built natively into the Python backend** (live crawl, meta/OG/Twitter/H1/canonical/robots/sitemap/`llms.txt`, Schema JSON-LD, UTM builder, GEO readiness) |
| **Open Ecosystem** | Okara MCP (`/api/mcp`) + 17 connectors | **Integration Neutrality + MCP Server**: modular connector/adapter architecture + tool/MCP endpoints without forcing proprietary production lock-in |

### 8.2 Key Lessons Adopted from Okara into Brahmastra's Backend
1. **Website-Led Instant Context Synthesis:** Mirror Okara's best onboarding UX—ingest a brand/creator URL + objective and auto-generate structured, editable **Brand Context Documents** (`product_information`, `marketing_strategy`, `competitor_analysis`, `brand_voice`, `content_calendar`, `design_guide`, `llms_txt`) persisted per isolated workspace.
2. **Comprehensive Technical SEO + GEO Audit Tooling:** Include deterministic, fast Python analyzers for live HTML meta tags, headings, links, `robots.txt`, `sitemap.xml`, `llms.txt` generation, Schema JSON-LD validation (12 types), UTM building with channel presets, and AI-search/GEO readiness scoring.
3. **Human-in-the-Loop Execution Queue (`Agents Feed` / `Approvals`):** Every generated brief, script, social draft, SEO fix, or campaign task lands in an approval-gated queue (`pending_review → approved → handed_off / executed / rejected`) with full audit trails—never silently publishing or spending.
4. **External Assistant Connectivity (MCP-Ready):** Expose Brahmastra's brand workspace, SEO/GEO audit tools, and creator video research tools cleanly via API and MCP-compatible tool manifests.

### 8.3 Where Brahmastra Explicitly Beats Okara
1. **Creator-Native Video Research Copilot (Filling Okara's `YouTube: SOON` Gap):** Instead of generic SaaS ad clips, creators get an interactive research chatbot backed by live web/transcript ingestion, audience pain-point mining, angle comparison, retention-oriented hooks, script/storyboard briefs, and quota-safe YouTube research adapters.
2. **Epistemic Rigor (`Verified` vs `Estimated` vs `Unknown`):** Marketing budgets and creator reputations suffer from hallucinated stats. Brahmastra's backend enforces structured provenance, source timestamps, explicit assumptions, and `"Unknown / insufficient data"` guardrails at the schema level.
3. **7-Step Signature Workflow + AI Boardroom:** Moves seamlessly from `1. Understand → 2. Research → 3. Deliberate → 4. Plan → 5. Brief → 6. Coordinate → 7. Learn` while maintaining shared context so downstream creative briefs never lose strategic intent and post-campaign results actively recalibrate future plans.
4. **Universal Channel Planning (Digital + Physical):** Channel mix recommendations evaluate objective, audience, and budget across both digital platforms and offline/field/print/broadcast/OOH touchpoints rather than defaulting to social-only templates.
5. **Sustainable Unit Economics & Emerging-Market Pricing:** Built-in cost-per-workflow tracking, response caching, staged filtering, and dual-tier pricing readiness (aligned with Brahmastra's `$19–$299+` global / `₹1,499–₹24,999+` India hypotheses vs Okara's `$129–$249` floor).

---

## 9. Alignment With Project Brahmastra's Six Core Prototype Features

Evaluating Project Brahmastra's six prototype features against Okara AI shows high strategic alignment on automated brand context and execution workflows, while giving Brahmastra clear differentiation across multi-agent deliberation, offline channels, and ROI governance:

| Core Prototype Feature | Alignment with Okara AI | How Brahmastra Extends Beyond Okara | Implementation Status |
|---|---|---|---|
| **1. Brand Workspace & Intelligence Profile** | Direct parity with Okara's URL crawl generating 7 editable Markdown docs (`Company` context). | Adds URL-free business profile onboarding (`onboard-profile`), version history, and S3 artifact snapshots. | Implemented & tested ([PROTOTYPE_CHECKLIST.md](./PROTOTYPE_CHECKLIST.md)) |
| **2. Live Market Research Agent** | Aligned with Okara's `Competitor Analysis` / `Competitor Pulse` and live web/social lookups. | Enforces explicit references, source dates, confidence scores/levels, and `Verified / Estimated / Unknown` labels. | Implemented & tested (`POST /api/v1/research/market`) |
| **3. AI CMO Boardroom** | Exceeds Okara's single `Talk to AI CMO` chat + siloed agents. | Convenes 6 specialized roles (`AI CMO`, `Market Research Analyst`, `Audience Analyst`, `Creative Strategist`, `Performance Analyst`, `Critical Reviewer`) with dissent. | Implemented & tested (`POST /api/v1/workflows/boardroom/run`) |
| **4. Unified Digital & Traditional Marketing Planner** | Major differentiator — Okara is digital-only. | Plans across all 6 digital and all 6 traditional channels (newspaper/magazine, billboards/OOH, TV/radio, events/exhibitions, brochures/flyers, ground activations) with 3 budget scenarios and timelines. | Implemented & tested (`channel_mix_json`) |
| **5. Creative & Production Studio** | Expanded parity beyond Okara's Writer/social/UGC video agents. | Produces concepts, social ideas, ad copy, video/radio scripts, billboard briefs, storyboards, moodboards, checklists, plus cross-format digital/traditional adaptation. | Implemented & tested (`POST /api/v1/creative/generate`, `/adapt`) |
| **6. Campaign Execution & Performance Intelligence** | Expanded parity beyond Okara's `Agents Feed` & GA4/GSC/Social dashboards. | Adds task ownership (`assignee_name`), progress tracking, deadlines, deliverable review, and spend/clicks/leads/conversions/QR-scan ROI diagnostics feeding future runs. | Implemented & tested (`/api/v1/approvals/queue/{id}/task`, `/api/v1/outcomes/record`) |

Full implementation and test tracking live in [PROTOTYPE_CHECKLIST.md](./PROTOTYPE_CHECKLIST.md) and [BACKEND_CHECKLIST.md](./BACKEND_CHECKLIST.md).

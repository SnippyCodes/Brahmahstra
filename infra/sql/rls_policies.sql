-- PostgreSQL pgvector & Row-Level Security (RLS) setup for pooled multi-tenant deployment.
-- Covers all 20 tenant-scoped tables (only `users` is global).
-- Execute against AWS RDS / Aurora PostgreSQL after `alembic upgrade head`.

CREATE EXTENSION IF NOT EXISTS vector;

ALTER TABLE knowledge_chunks
    ADD COLUMN IF NOT EXISTS embedding_vec vector(64);

CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_vec
    ON knowledge_chunks USING ivfflat (embedding_vec vector_cosine_ops)
    WITH (lists = 100);

-- Enable and force Row-Level Security on all tenant-scoped tables
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
ALTER TABLE organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces FORCE ROW LEVEL SECURITY;
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members FORCE ROW LEVEL SECURITY;
ALTER TABLE brand_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE brand_documents FORCE ROW LEVEL SECURITY;
ALTER TABLE knowledge_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_sources FORCE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE seo_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE seo_audits FORCE ROW LEVEL SECURITY;
ALTER TABLE campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE campaigns FORCE ROW LEVEL SECURITY;
ALTER TABLE action_queue_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE action_queue_items FORCE ROW LEVEL SECURITY;
ALTER TABLE market_research_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE market_research_reports FORCE ROW LEVEL SECURITY;
ALTER TABLE creative_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE creative_assets FORCE ROW LEVEL SECURITY;
ALTER TABLE chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_sessions FORCE ROW LEVEL SECURITY;
ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages FORCE ROW LEVEL SECURITY;
ALTER TABLE video_concepts ENABLE ROW LEVEL SECURITY;
ALTER TABLE video_concepts FORCE ROW LEVEL SECURITY;
ALTER TABLE performance_outcomes ENABLE ROW LEVEL SECURITY;
ALTER TABLE performance_outcomes FORCE ROW LEVEL SECURITY;
ALTER TABLE credit_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE credit_transactions FORCE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;
ALTER TABLE file_objects ENABLE ROW LEVEL SECURITY;
ALTER TABLE file_objects FORCE ROW LEVEL SECURITY;
ALTER TABLE background_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE background_jobs FORCE ROW LEVEL SECURITY;

-- Identity & membership lookup tables (allow active org OR authenticated user context)
DROP POLICY IF EXISTS org_isolation_organizations ON organizations;
CREATE POLICY org_isolation_organizations ON organizations
    USING (
        id = NULLIF(current_setting('app.current_org_id', true), '')
        OR owner_id = NULLIF(current_setting('app.current_user_id', true), '')
        OR EXISTS (
            SELECT 1 FROM organization_memberships om
            WHERE om.organization_id = organizations.id
              AND om.user_id = NULLIF(current_setting('app.current_user_id', true), '')
        )
    )
    WITH CHECK (owner_id = NULLIF(current_setting('app.current_user_id', true), ''));

DROP POLICY IF EXISTS org_isolation_org_memberships ON organization_memberships;
CREATE POLICY org_isolation_org_memberships ON organization_memberships
    USING (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')
        OR user_id = NULLIF(current_setting('app.current_user_id', true), '')
    )
    WITH CHECK (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')
        OR user_id = NULLIF(current_setting('app.current_user_id', true), '')
    );

DROP POLICY IF EXISTS org_isolation_workspaces ON workspaces;
CREATE POLICY org_isolation_workspaces ON workspaces
    USING (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')
        OR owner_id = NULLIF(current_setting('app.current_user_id', true), '')
        OR EXISTS (
            SELECT 1 FROM workspace_members wm
            WHERE wm.workspace_id = workspaces.id
              AND wm.user_id = NULLIF(current_setting('app.current_user_id', true), '')
        )
        OR EXISTS (
            SELECT 1 FROM organization_memberships om
            WHERE om.organization_id = workspaces.organization_id
              AND om.user_id = NULLIF(current_setting('app.current_user_id', true), '')
              AND om.role IN ('owner', 'admin')
        )
    )
    WITH CHECK (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')
        OR owner_id = NULLIF(current_setting('app.current_user_id', true), '')
    );

CREATE OR REPLACE FUNCTION public.is_ws_in_current_org(ws_id text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM workspaces w
        WHERE w.id = ws_id
          AND (
              w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')
              OR w.owner_id = NULLIF(current_setting('app.current_user_id', true), '')
          )
    );
$$;

DROP POLICY IF EXISTS org_isolation_workspace_members ON workspace_members;
CREATE POLICY org_isolation_workspace_members ON workspace_members
    USING (
        user_id = NULLIF(current_setting('app.current_user_id', true), '')
        OR public.is_ws_in_current_org(workspace_id)
    );

-- Fast direct org_id isolation on tables storing organization_id
DROP POLICY IF EXISTS org_isolation_chunks ON knowledge_chunks;
CREATE POLICY org_isolation_chunks ON knowledge_chunks
    USING (organization_id = NULLIF(current_setting('app.current_org_id', true), ''));

DROP POLICY IF EXISTS org_isolation_files ON file_objects;
CREATE POLICY org_isolation_files ON file_objects
    USING (organization_id = NULLIF(current_setting('app.current_org_id', true), ''));

DROP POLICY IF EXISTS org_isolation_jobs ON background_jobs;
CREATE POLICY org_isolation_jobs ON background_jobs
    USING (organization_id = NULLIF(current_setting('app.current_org_id', true), ''));

-- Workspace-scoped tables isolated via parent workspace's organization_id
DROP POLICY IF EXISTS org_isolation_brand_documents ON brand_documents;
CREATE POLICY org_isolation_brand_documents ON brand_documents
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_knowledge_sources ON knowledge_sources;
CREATE POLICY org_isolation_knowledge_sources ON knowledge_sources
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_seo_audits ON seo_audits;
CREATE POLICY org_isolation_seo_audits ON seo_audits
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_campaigns ON campaigns;
CREATE POLICY org_isolation_campaigns ON campaigns
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_action_queue_items ON action_queue_items;
CREATE POLICY org_isolation_action_queue_items ON action_queue_items
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_market_research_reports ON market_research_reports;
CREATE POLICY org_isolation_market_research_reports ON market_research_reports
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_creative_assets ON creative_assets;
CREATE POLICY org_isolation_creative_assets ON creative_assets
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_chat_sessions ON chat_sessions;
CREATE POLICY org_isolation_chat_sessions ON chat_sessions
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_chat_messages ON chat_messages;
CREATE POLICY org_isolation_chat_messages ON chat_messages
    USING (
        EXISTS (
            SELECT 1 FROM chat_sessions s
            JOIN workspaces w ON w.id = s.workspace_id
            WHERE s.id = session_id
              AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')
        )
    );

DROP POLICY IF EXISTS org_isolation_video_concepts ON video_concepts;
CREATE POLICY org_isolation_video_concepts ON video_concepts
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_performance_outcomes ON performance_outcomes;
CREATE POLICY org_isolation_performance_outcomes ON performance_outcomes
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_credit_transactions ON credit_transactions;
CREATE POLICY org_isolation_credit_transactions ON credit_transactions
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

DROP POLICY IF EXISTS org_isolation_audit_logs ON audit_logs;
CREATE POLICY org_isolation_audit_logs ON audit_logs
    USING (EXISTS (SELECT 1 FROM workspaces w WHERE w.id = workspace_id AND w.organization_id = NULLIF(current_setting('app.current_org_id', true), '')));

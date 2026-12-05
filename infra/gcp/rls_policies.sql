-- PostgreSQL pgvector & Row-Level Security (RLS) setup for pooled multi-tenant deployment
-- Execute against Cloud SQL for PostgreSQL before exposing production traffic.

CREATE EXTENSION IF NOT EXISTS vector;

-- Add native pgvector column alongside JSON fallback when migrating to Cloud SQL PostgreSQL
ALTER TABLE knowledge_chunks
    ADD COLUMN IF NOT EXISTS embedding_vec vector(64);

CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_vec
    ON knowledge_chunks USING ivfflat (embedding_vec vector_cosine_ops)
    WITH (lists = 100);

-- Enable Row-Level Security on tenant-scoped tables
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE file_objects ENABLE ROW LEVEL SECURITY;
ALTER TABLE background_jobs ENABLE ROW LEVEL SECURITY;

-- Application sets `SET LOCAL app.current_org_id = '<org_uuid>';` per request transaction
CREATE POLICY org_isolation_workspaces ON workspaces
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_chunks ON knowledge_chunks
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_files ON file_objects
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_jobs ON background_jobs
    USING (organization_id = current_setting('app.current_org_id', true));

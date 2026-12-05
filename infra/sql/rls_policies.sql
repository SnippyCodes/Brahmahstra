-- PostgreSQL pgvector & Row-Level Security (RLS) setup for pooled multi-tenant deployment
-- Execute against AWS RDS / Aurora PostgreSQL before exposing production traffic.

CREATE EXTENSION IF NOT EXISTS vector;

-- Native pgvector column alongside JSON fallback for PostgreSQL deployments
ALTER TABLE knowledge_chunks
    ADD COLUMN IF NOT EXISTS embedding_vec vector(64);

CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_vec
    ON knowledge_chunks USING ivfflat (embedding_vec vector_cosine_ops)
    WITH (lists = 100);

-- Enable and force Row-Level Security on tenant-scoped tables (even for table owner)
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces FORCE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE file_objects ENABLE ROW LEVEL SECURITY;
ALTER TABLE file_objects FORCE ROW LEVEL SECURITY;
ALTER TABLE background_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE background_jobs FORCE ROW LEVEL SECURITY;

-- Application sets transaction-local `app.current_org_id` via set_config(..., true)
CREATE POLICY org_isolation_workspaces ON workspaces
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_chunks ON knowledge_chunks
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_files ON file_objects
    USING (organization_id = current_setting('app.current_org_id', true));

CREATE POLICY org_isolation_jobs ON background_jobs
    USING (organization_id = current_setting('app.current_org_id', true));

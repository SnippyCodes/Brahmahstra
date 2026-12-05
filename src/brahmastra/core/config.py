"""Application configuration via pydantic-settings (local + GCP Cloud Run + AWS)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Project Brahmastra API"
    environment: str = "development"
    debug: bool = True

    # Database: SQLite WAL locally, Cloud SQL PostgreSQL (+ pgvector) or Aurora in cloud
    database_url: str = "sqlite+aiosqlite:///./brahmastra.db"

    # Authentication & API Gateway Guardrails
    auth_secret: str = "dev-change-this-secret-in-production-32chars"
    access_token_expire_minutes: int = 1440
    rate_limit_requests_per_minute: int = 180
    max_request_body_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Google Cloud Platform (Primary Deployment Direction)
    gcp_project_id: str = ""
    gcp_location: str = "asia-south1"
    gcs_bucket: str = ""
    cloud_tasks_queue: str = ""
    worker_service_url: str = ""
    worker_shared_secret: str = "dev-worker-shared-secret"
    local_storage_dir: str = "./local_storage"

    # Optional Redis Cache & Rate-Limit Store
    redis_url: str = ""

    # AWS Cloud Configuration (Alternative Serverless / Bedrock / S3 / SQS)
    aws_region: str = "ap-south-1"
    aws_s3_bucket: str = ""
    aws_sqs_queue_url: str = ""
    use_aws_bedrock: bool = False
    use_bedrock: bool = False
    bedrock_fast_model_id: str = "apac.anthropic.claude-3-5-haiku-20241022-v1:0"
    bedrock_primary_model_id: str = "apac.anthropic.claude-sonnet-4-20250514-v1:0"
    bedrock_reasoning_model_id: str = "apac.anthropic.claude-sonnet-4-20250514-v1:0"
    bedrock_max_tokens: int = 2048

    # Model-agnostic gateway (Gemini / Vertex AI / OpenAI / Anthropic via LiteLLM)
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    primary_model: str = "gpt-4o-mini"
    reasoning_model: str = "gpt-4o"
    fast_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0
    max_workflow_budget_usd: float = 1.00

    # External research & creator connectors
    youtube_api_key: str = ""
    youtube_daily_search_quota: int = 100

    # Crawler guardrails
    crawler_timeout_seconds: float = 12.0
    crawler_max_pages: int = 8
    allow_local_crawl_targets: bool = False

    # CORS & MCP Host Security
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    mcp_allowed_hosts: list[str] = ["127.0.0.1:*", "localhost:*"]

    @property
    def bedrock_enabled(self) -> bool:
        """Return True if Amazon Bedrock inference is enabled via config."""
        return bool(self.use_aws_bedrock or self.use_bedrock)

    @property
    def has_live_llm(self) -> bool:
        """Return True if Bedrock or at least one external LLM provider API key is active."""
        return bool(
            self.bedrock_enabled
            or self.openai_api_key.strip()
            or self.anthropic_api_key.strip()
            or self.gemini_api_key.strip()
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    return Settings()

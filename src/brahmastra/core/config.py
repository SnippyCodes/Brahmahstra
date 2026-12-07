"""Application configuration via pydantic-settings (local + AWS Lambda/ECS/Bedrock)."""

from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Project Brahmastra API"
    environment: str = "development"
    debug: bool = True

    # Database: SQLite WAL locally, Amazon Aurora PostgreSQL (+ pgvector) or RDS in AWS
    database_url: str = "sqlite+aiosqlite:///./brahmastra.db"
    database_url_secret_arn: str = ""

    # Authentication & API Gateway Guardrails
    auth_secret: str = "dev-change-this-secret-in-production-32chars"
    auth_secret_arn: str = ""
    access_token_expire_minutes: int = 1440
    rate_limit_requests_per_minute: int = 180
    tools_rate_limit_per_minute: int = 10
    max_request_body_bytes: int = 10 * 1024 * 1024  # 10 MB
    local_storage_dir: str = "./local_storage"
    billing_webhook_secret: str = ""
    billing_webhook_secret_arn: str = ""

    # Optional Redis Cache & Rate-Limit Store (ElastiCache / Redis)
    redis_url: str = ""

    # AWS Cloud Configuration (Lambda / ECS + Bedrock + S3 + SQS)
    aws_region: str = "ap-south-1"
    aws_s3_bucket: str = ""
    aws_sqs_queue_url: str = ""
    use_aws_bedrock: bool = False
    bedrock_fast_model_id: str = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
    bedrock_primary_model_id: str = "global.anthropic.claude-sonnet-4-5-20250929-v1:0"
    bedrock_reasoning_model_id: str = "global.anthropic.claude-sonnet-4-5-20250929-v1:0"
    bedrock_max_tokens: int = 2048

    # Model-agnostic gateway (LiteLLM fallback / direct API keys)
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    primary_model: str = "gpt-4o-mini"
    reasoning_model: str = "gpt-4o"
    fast_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0
    max_workflow_budget_usd: float = 1.00
    allow_llm_fallback: bool | None = None

    # External research & creator connectors
    youtube_api_key: str = ""
    youtube_daily_search_quota: int = 100

    # Crawler guardrails
    crawler_timeout_seconds: float = 12.0
    allow_local_crawl_targets: bool = False

    # CORS & MCP Host Security
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    mcp_allowed_hosts: list[str] = ["127.0.0.1:*", "localhost:*"]

    @staticmethod
    def _fetch_secret(secret_arn: str, region: str) -> str:
        import boto3

        client = boto3.client("secretsmanager", region_name=region)
        resp = client.get_secret_value(SecretId=secret_arn)
        return str(resp.get("SecretString") or "").strip()

    @model_validator(mode="after")
    def _load_secrets_manager_values(self) -> "Settings":
        """Resolve Secrets Manager ARNs at cold start so raw secrets stay out of Lambda env vars."""
        if (
            self.database_url_secret_arn.strip()
            and self.database_url.strip() in {"", "sqlite+aiosqlite:///./brahmastra.db"}
        ):
            self.database_url = self._fetch_secret(
                self.database_url_secret_arn.strip(), self.aws_region
            )
        if (
            self.auth_secret_arn.strip()
            and self.auth_secret == "dev-change-this-secret-in-production-32chars"
        ):
            self.auth_secret = self._fetch_secret(self.auth_secret_arn.strip(), self.aws_region)
        if self.billing_webhook_secret_arn.strip() and not self.billing_webhook_secret.strip():
            self.billing_webhook_secret = self._fetch_secret(
                self.billing_webhook_secret_arn.strip(), self.aws_region
            )
        return self

    @model_validator(mode="after")
    def _normalize_database_url(self) -> "Settings":
        """Normalize Neon/libpq postgresql:// URLs for SQLAlchemy asyncpg."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url.removeprefix("postgres://")
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")
        if url.startswith("postgresql+asyncpg://"):
            parts = urlsplit(url)
            params = []
            for k, v in parse_qsl(parts.query, keep_blank_values=True):
                if k == "channel_binding":
                    continue
                params.append(("ssl" if k == "sslmode" else k, v))
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))
        self.database_url = url
        return self

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        """Fail fast if non-development environments boot with public default secrets."""
        if not self.is_dev_or_test and (
            self.auth_secret == "dev-change-this-secret-in-production-32chars"
            or len(self.auth_secret.strip()) < 32
        ):
            raise ValueError(
                "AUTH_SECRET must be set to a strong >=32-char secret outside development"
            )
        return self

    @property
    def is_dev_or_test(self) -> bool:
        """Return True for local, development, or test environments."""
        return self.environment.strip().lower() in {"development", "dev", "test", "local"}

    @property
    def bedrock_enabled(self) -> bool:
        """Return True if Amazon Bedrock inference is enabled via config."""
        return bool(self.use_aws_bedrock)

    @property
    def should_fallback_on_llm_error(self) -> bool:
        """Allow deterministic fallback in local/dev/test, but surface LLM errors in production."""
        if self.allow_llm_fallback is not None:
            return self.allow_llm_fallback
        return self.is_dev_or_test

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

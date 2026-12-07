"""Small-scale AWS CDK stack: API Gateway HTTP API + Lambda Container + S3 + SQS + Bedrock IAM."""

from aws_cdk import (
    CfnOutput,
    CfnParameter,
    Duration,
    RemovalPolicy,
    SecretValue,
    Stack,
)
from aws_cdk import (
    aws_apigatewayv2 as apigwv2,
)
from aws_cdk import (
    aws_apigatewayv2_integrations as integrations,
)
from aws_cdk import (
    aws_cloudwatch as cloudwatch,
)
from aws_cdk import (
    aws_iam as iam,
)
from aws_cdk import (
    aws_lambda as lambda_,
)
from aws_cdk import (
    aws_lambda_event_sources as event_sources,
)
from aws_cdk import (
    aws_s3 as s3,
)
from aws_cdk import (
    aws_secretsmanager as secretsmanager,
)
from aws_cdk import (
    aws_sqs as sqs,
)
from constructs import Construct


class BrahmastraStack(Stack):
    """Low-idle-cost AWS serverless stack for Project Brahmastra Python backend."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # 1. Private encrypted S3 bucket for brand snapshots, audit JSONs & creative kits
        artifacts_bucket = s3.Bucket(
            self,
            "BrahmastraArtifactsBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            versioned=True,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="ExpireOldCrawlSnapshots",
                    prefix="workspaces/",
                    expiration=Duration.days(90),
                    noncurrent_version_expiration=Duration.days(30),
                )
            ],
            removal_policy=RemovalPolicy.RETAIN,
        )

        # 2. SQS queue + DLQ for async crawl/research/boardroom jobs
        dlq = sqs.Queue(
            self,
            "BrahmastraJobsDLQ",
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
        )
        jobs_queue = sqs.Queue(
            self,
            "BrahmastraJobsQueue",
            visibility_timeout=Duration.seconds(300),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            dead_letter_queue=sqs.DeadLetterQueue(max_receive_count=3, queue=dlq),
        )

        # 3. Managed application secrets & deployment parameters
        auth_secret = secretsmanager.Secret(
            self,
            "BrahmastraAuthSecret",
            description="JWT signing secret for Project Brahmastra backend",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                exclude_punctuation=True,
                password_length=48,
            ),
        )
        billing_secret = secretsmanager.Secret(
            self,
            "BrahmastraBillingSecret",
            description="Billing webhook secret verifying credit top-ups",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                exclude_punctuation=True,
                password_length=40,
            ),
        )
        database_url_param = CfnParameter(
            self,
            "DatabaseUrl",
            type="String",
            no_echo=True,
            default="postgresql+asyncpg://USER:PASS@HOST/neondb?ssl=require",
            description="Neon or Aurora PostgreSQL asyncpg connection string",
        )
        db_secret = secretsmanager.Secret(
            self,
            "BrahmastraDatabaseSecret",
            description="PostgreSQL DATABASE_URL stored encrypted in AWS Secrets Manager",
            secret_string_value=SecretValue.unsafe_plain_text(database_url_param.value_as_string),
        )
        cors_origins = (
            self.node.try_get_context("cors_origins")
            or '["https://app.brahmastra.ai","http://localhost:3000"]'
        )
        mcp_allowed_hosts = self.node.try_get_context("mcp_allowed_hosts") or '["*"]'
        redis_url = self.node.try_get_context("redis_url") or ""

        # 4. Split API (30s HTTP API GW cap) and SQS Worker (180s async AI/crawl) Lambdas
        shared_env = {
            "ENVIRONMENT": "production",
            "DEBUG": "false",
            "USE_AWS_BEDROCK": "true",
            "DATABASE_URL_SECRET_ARN": db_secret.secret_arn,
            "AWS_S3_BUCKET": artifacts_bucket.bucket_name,
            "AWS_SQS_QUEUE_URL": jobs_queue.queue_url,
            "AUTH_SECRET_ARN": auth_secret.secret_arn,
            "BILLING_WEBHOOK_SECRET_ARN": billing_secret.secret_arn,
            "CORS_ORIGINS": cors_origins,
            "MCP_ALLOWED_HOSTS": mcp_allowed_hosts,
            "REDIS_URL": redis_url,
        }
        bedrock_policy = iam.PolicyStatement(
            actions=[
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream",
            ],
            resources=[
                "arn:aws:bedrock:*::foundation-model/*",
                f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/*",
            ],
        )

        asset_excludes = [
            ".git",
            ".github",
            ".venv",
            ".pytest_cache",
            ".ruff_cache",
            "__pycache__",
            "infra/cdk.out",
            "infra/.venv",
            "cdk.out",
            "local_storage",
            "tests",
            "*.db",
            ".env*",
        ]
        api_fn = lambda_.DockerImageFunction(
            self,
            "BrahmastraApiFunction",
            code=lambda_.DockerImageCode.from_image_asset(
                "..",
                file="Dockerfile.lambda",
                exclude=asset_excludes,
            ),
            memory_size=1024,
            timeout=Duration.seconds(30),
            environment=shared_env,
        )
        worker_fn = lambda_.DockerImageFunction(
            self,
            "BrahmastraWorkerFunction",
            code=lambda_.DockerImageCode.from_image_asset(
                "..",
                file="Dockerfile.lambda",
                exclude=asset_excludes,
            ),
            memory_size=1024,
            timeout=Duration.seconds(180),
            environment=shared_env,
        )

        for fn in (api_fn, worker_fn):
            artifacts_bucket.grant_read_write(fn)
            db_secret.grant_read(fn)
            auth_secret.grant_read(fn)
            billing_secret.grant_read(fn)
            fn.add_to_role_policy(bedrock_policy)

        jobs_queue.grant_send_messages(api_fn)

        # Async worker trigger on SQS (batch_size=1 isolates long LLM/crawl failures)
        worker_fn.add_event_source(
            event_sources.SqsEventSource(
                jobs_queue,
                batch_size=1,
                report_batch_item_failures=True,
            )
        )

        # 5. HTTP API Gateway v2
        http_api = apigwv2.HttpApi(
            self,
            "BrahmastraHttpApi",
            api_name="brahmastra-api",
            default_integration=integrations.HttpLambdaIntegration(
                "BrahmastraLambdaIntegration",
                handler=api_fn,
            ),
        )

        # 6. CloudWatch operational alarms (DLQ + Lambda errors)
        dlq.metric_approximate_number_of_messages_visible().create_alarm(
            self,
            "BrahmastraDlqVisibleAlarm",
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            alarm_description="Alert when failed SQS jobs land in BrahmastraJobsDLQ",
        )
        api_fn.metric_errors().create_alarm(
            self,
            "BrahmastraApiErrorsAlarm",
            threshold=5,
            evaluation_periods=1,
            alarm_description="Alert on elevated API Lambda errors",
        )
        worker_fn.metric_errors().create_alarm(
            self,
            "BrahmastraWorkerErrorsAlarm",
            threshold=3,
            evaluation_periods=1,
            alarm_description="Alert on elevated Worker Lambda errors",
        )

        CfnOutput(self, "ApiEndpoint", value=http_api.api_endpoint)
        CfnOutput(self, "ArtifactsBucketName", value=artifacts_bucket.bucket_name)
        CfnOutput(self, "JobsQueueUrl", value=jobs_queue.queue_url)
        CfnOutput(self, "DatabaseSecretArn", value=db_secret.secret_arn)
        CfnOutput(self, "AuthSecretArn", value=auth_secret.secret_arn)
        CfnOutput(self, "BillingSecretArn", value=billing_secret.secret_arn)

"""Scope BackgroundJob idempotency_key uniqueness per workspace.

Revision ID: 0002_scope_job_idempotency
Revises: 0001_initial
Create Date: 2026-12-07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_scope_job_idempotency"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("background_jobs") as batch_op:
        batch_op.drop_constraint("background_jobs_idempotency_key_key", type_="unique")
        batch_op.create_unique_constraint(
            "uq_job_ws_idempotency",
            ["workspace_id", "idempotency_key"],
        )


def downgrade() -> None:
    with op.batch_alter_table("background_jobs") as batch_op:
        batch_op.drop_constraint("uq_job_ws_idempotency", type_="unique")
        batch_op.create_unique_constraint(
            "background_jobs_idempotency_key_key",
            ["idempotency_key"],
        )

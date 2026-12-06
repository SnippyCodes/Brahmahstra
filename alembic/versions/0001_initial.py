"""Initial baseline schema with pgvector extension on PostgreSQL.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import brahmastra.models.entities  # noqa: F401
from alembic import op
from brahmastra.core.database import Base

revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())

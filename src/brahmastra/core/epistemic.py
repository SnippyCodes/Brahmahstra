"""Epistemic governance primitives per Project Brahmastra trust rules."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class EvidenceLabel(StrEnum):
    """Standardized reliability labels enforced on recommendations and outputs."""

    VERIFIED = "Verified"
    ESTIMATED = "Estimated"
    STRATEGIC_RECOMMENDATION = "Strategic recommendation"
    UNKNOWN_INSUFFICIENT_DATA = "Unknown / insufficient data"


class Citation(BaseModel):
    """Traceable evidence citation supporting a finding or recommendation."""

    source_id: str | None = None
    title: str
    url: str | None = None
    fetched_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    excerpt: str = ""
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class EpistemicClaim(BaseModel):
    """A structured finding or recommendation carrying provenance and caveats."""

    statement: str
    label: EvidenceLabel
    confidence: float = Field(ge=0.0, le=1.0)
    assumptions: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)

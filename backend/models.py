"""SQLAlchemy models for PostgreSQL audit persistence."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from backend.database import Base

# Use JSONB on PostgreSQL for indexed performance, fallback to JSON
JsonType = JSON().with_variant(JSONB, "postgresql")


class AssessmentAudit(Base):
    """Immutable audit record for loan applicant credit risk assessments."""

    __tablename__ = "assessment_audit"

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(
        String(36),
        unique=True,
        index=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(timezone.utc),
    )
    applicant_data = Column(JsonType, nullable=False)
    raw_probability = Column(Float, nullable=False)
    calibrated_pd = Column(Float, nullable=False)
    risk_category = Column(String(20), index=True, nullable=False)
    decision = Column(String(30), index=True, nullable=False)
    reason_codes = Column(JsonType, nullable=False)
    model_version = Column(String(50), nullable=False)
    calibration_version = Column(String(50), nullable=False)
    feature_pipeline_version = Column(String(50), nullable=False)
    policy_version = Column(String(50), nullable=False)

    def to_dict(self) -> dict:
        """Serialize audit record for API response."""
        return {
            "id": self.id,
            "assessment_id": self.assessment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "applicant_data": self.applicant_data,
            "raw_probability": self.raw_probability,
            "calibrated_pd": self.calibrated_pd,
            "risk_category": self.risk_category,
            "decision": self.decision,
            "reason_codes": self.reason_codes,
            "model_version": self.model_version,
            "calibration_version": self.calibration_version,
            "feature_pipeline_version": self.feature_pipeline_version,
            "policy_version": self.policy_version,
        }

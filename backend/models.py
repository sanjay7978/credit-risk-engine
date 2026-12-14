"""SQLAlchemy models for PostgreSQL audit persistence and MLOps model registry."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, Date, DateTime, Float, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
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

    # Phase 9 additions: Bundle provenance
    bundle_id = Column(String(100), nullable=True, index=True)
    bundle_hash = Column(String(64), nullable=True)

    # Advisory out-of-distribution check; null for records written before it was applied
    ood_assessment = Column(JsonType, nullable=True)
    # Grouped, eligibility-filtered adverse-action statements; null for older records
    principal_reasons = Column(JsonType, nullable=True)
    # Advisory PD range and band-ambiguity flag (src/uncertainty.py); null for older records
    uncertainty = Column(JsonType, nullable=True)
    # Hard policy rules that fired (src/decision.py); null for records written before they existed
    policy_rules = Column(JsonType, nullable=True)
    # 'live' for real assessments; 'tour' for the guided-tour demo case, which every ledger
    # aggregate (history, review queue, monitoring, decision mix) leaves out.
    source = Column(String(10), nullable=False, default="live", server_default="live")

    # Audit rows are append-only (a database trigger rejects UPDATE and DELETE; see the
    # audit_integrity migration). Probabilities must be probabilities.
    __table_args__ = (
        CheckConstraint("calibrated_pd BETWEEN 0 AND 1", name="ck_assessment_audit_calibrated_pd_range"),
        CheckConstraint("raw_probability BETWEEN 0 AND 1", name="ck_assessment_audit_raw_probability_range"),
        CheckConstraint("source IN ('live', 'tour')", name="ck_assessment_audit_source"),
    )

    # Relationship to outcome
    outcome = relationship(
        "LoanOutcome",
        back_populates="assessment",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # Underwriter decision, recorded separately so the model assessment stays immutable
    review = relationship(
        "ReviewDecision",
        back_populates="assessment",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # Challenger scores of this application (shadow mode; never used for the decision)
    shadow_scores = relationship(
        "ShadowScore",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="ShadowScore.created_at",
    )

    # Counteroffer issued on a declined or referred case, also stored separately
    counteroffer = relationship(
        "CounterOffer",
        back_populates="assessment",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # Letters drafted for the applicant (AI-worded or template); the latest is shown
    letters = relationship(
        "DecisionLetter",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="DecisionLetter.created_at",
    )

    @property
    def bundle_model_version(self) -> str | None:
        """Extract semantic model version from bundle identifier if present (e.g. champion-v1.0.0 -> v1.0.0)."""
        if self.bundle_id and "-v" in self.bundle_id:
            return "v" + self.bundle_id.split("-v", 1)[1]
        return None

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
            "bundle_id": self.bundle_id,
            "bundle_hash": self.bundle_hash,
            "bundle_model_version": self.bundle_model_version,
            "ood_assessment": self.ood_assessment,
            "principal_reasons": self.principal_reasons,
            "uncertainty": self.uncertainty,
            "policy_rules": self.policy_rules or [],
            "source": self.source or "live",
            "review": self.review.to_dict() if self.review else None,
            "counteroffer": self.counteroffer.to_dict() if self.counteroffer else None,
            "shadow": self.shadow_scores[-1].to_dict() if self.shadow_scores else None,
            "letter": self.letters[-1].to_dict() if self.letters else None,
        }


class ModelRegistry(Base):
    """Authoritative system of record for model packages and champion/candidate state."""

    __tablename__ = "model_registry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    bundle_id = Column(String(100), unique=True, nullable=False, index=True)
    bundle_path = Column(String(500), nullable=False)
    bundle_hash = Column(String(64), nullable=False)
    status = Column(String(30), nullable=False, index=True, default="candidate")
    is_active_champion = Column(Boolean, nullable=False, default=False)

    # Decoupled 4-dimension version metadata
    model_version = Column(String(50), nullable=False)
    calibration_version = Column(String(50), nullable=False)
    feature_pipeline_version = Column(String(50), nullable=False)
    policy_version = Column(String(50), nullable=False)

    # Timestamps & governance
    registered_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    promoted_at = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    registered_by = Column(String(100), nullable=False, default="system")
    promotion_reason = Column(String(500), nullable=True)
    rollback_reason = Column(String(500), nullable=True)

    manifest_metadata = Column(JsonType, nullable=False)
    gate_evaluation_results = Column(JsonType, nullable=True)

    # Relationships
    lifecycle_events = relationship(
        "ModelLifecycleEvent",
        back_populates="model",
        cascade="all, delete-orphan",
        order_by="ModelLifecycleEvent.timestamp.desc()",
    )

    __table_args__ = (
        Index(
            "uq_active_champion",
            "is_active_champion",
            unique=True,
            postgresql_where=(text("is_active_champion = true")),
            sqlite_where=(text("is_active_champion = 1")),
        ),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bundle_id": self.bundle_id,
            "bundle_path": self.bundle_path,
            "bundle_hash": self.bundle_hash,
            "status": self.status,
            "is_active_champion": self.is_active_champion,
            "model_version": self.model_version,
            "calibration_version": self.calibration_version,
            "feature_pipeline_version": self.feature_pipeline_version,
            "policy_version": self.policy_version,
            "registered_at": self.registered_at.isoformat() if self.registered_at else None,
            "promoted_at": self.promoted_at.isoformat() if self.promoted_at else None,
            "archived_at": self.archived_at.isoformat() if self.archived_at else None,
            "registered_by": self.registered_by,
            "promotion_reason": self.promotion_reason,
            "rollback_reason": self.rollback_reason,
            "manifest_metadata": self.manifest_metadata,
            "gate_evaluation_results": self.gate_evaluation_results,
        }


class ModelLifecycleEvent(Base):
    """Immutable audit trail for all model lifecycle status changes."""

    __tablename__ = "model_lifecycle_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    bundle_id = Column(
        String(100),
        ForeignKey("model_registry.bundle_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type = Column(String(50), nullable=False, index=True)
    timestamp = Column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(timezone.utc),
    )
    actor = Column(String(100), nullable=False, default="system")
    details = Column(JsonType, nullable=True)

    model = relationship("ModelRegistry", back_populates="lifecycle_events")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bundle_id": self.bundle_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "actor": self.actor,
            "details": self.details,
        }


class LoanOutcome(Base):
    """Realized loan performance events for mature credit cohorts."""

    __tablename__ = "loan_outcomes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(
        String(36),
        ForeignKey("assessment_audit.assessment_id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
        index=True,
    )
    recorded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    maturity_months = Column(Integer, nullable=False)
    performance_status = Column(String(50), nullable=False)
    days_past_due = Column(Integer, nullable=False, default=0)
    realized_default = Column(Integer, nullable=True)
    loss_given_default = Column(Float, nullable=True)
    metadata_info = Column(JsonType, nullable=True)

    assessment = relationship("AssessmentAudit", back_populates="outcome")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "assessment_id": self.assessment_id,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
            "maturity_months": self.maturity_months,
            "performance_status": self.performance_status,
            "days_past_due": self.days_past_due,
            "realized_default": self.realized_default,
            "loss_given_default": self.loss_given_default,
            "metadata_info": self.metadata_info,
        }


class ReviewDecision(Base):
    """Immutable underwriter decision on an assessment (one per case)."""

    __tablename__ = "review_decisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    review_id = Column(String(36), unique=True, nullable=False, index=True, default=lambda: str(uuid.uuid4()))
    assessment_id = Column(
        String(36),
        ForeignKey("assessment_audit.assessment_id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(timezone.utc),
    )
    reviewer = Column(String(100), nullable=False)
    model_decision = Column(String(30), nullable=False)
    final_decision = Column(String(20), nullable=False, index=True)
    outcome_type = Column(String(30), nullable=False, index=True)
    reason_category = Column(String(40), nullable=False)
    note = Column(String(1000), nullable=False)

    assessment = relationship("AssessmentAudit", back_populates="review")

    def to_dict(self) -> dict:
        return {
            "review_id": self.review_id,
            "assessment_id": self.assessment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "reviewer": self.reviewer,
            "model_decision": self.model_decision,
            "final_decision": self.final_decision,
            "outcome_type": self.outcome_type,
            "reason_category": self.reason_category,
            "note": self.note,
        }


class CounterOffer(Base):
    """Immutable counteroffer issued on a declined or referred assessment (one per case).

    The terms, the PD and decision the model gives at them, and the pricing assumptions are
    all recomputed by the server when the offer is issued, so the record is reproducible.
    """

    __tablename__ = "counteroffers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    offer_id = Column(String(36), unique=True, nullable=False, index=True, default=lambda: str(uuid.uuid4()))
    assessment_id = Column(
        String(36),
        ForeignKey("assessment_audit.assessment_id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        default=lambda: datetime.now(timezone.utc),
    )
    issued_by = Column(String(100), nullable=False)
    note = Column(String(1000), nullable=False, default="")
    model_decision = Column(String(30), nullable=False)
    requested_amount = Column(Float, nullable=False)
    offered_amount = Column(Float, nullable=False)
    months = Column(Integer, nullable=False)
    apr = Column(Float, nullable=False)
    monthly_payment = Column(Float, nullable=False)
    offered_pd = Column(Float, nullable=False)
    offered_decision = Column(String(20), nullable=False)
    expected_profit = Column(Float, nullable=False)
    policy_version = Column(String(50), nullable=False)
    pricing_version = Column(String(60), nullable=False)
    pricing_assumptions = Column(JsonType, nullable=False)

    assessment = relationship("AssessmentAudit", back_populates="counteroffer")

    def to_dict(self) -> dict:
        return {
            "offer_id": self.offer_id,
            "assessment_id": self.assessment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "issued_by": self.issued_by,
            "note": self.note,
            "model_decision": self.model_decision,
            "requested_amount": self.requested_amount,
            "offered_amount": self.offered_amount,
            "months": self.months,
            "apr": self.apr,
            "monthly_payment": self.monthly_payment,
            "offered_pd": self.offered_pd,
            "offered_decision": self.offered_decision,
            "expected_profit": self.expected_profit,
            "policy_version": self.policy_version,
            "pricing_version": self.pricing_version,
            "pricing_assumptions": self.pricing_assumptions,
        }


class ShadowScore(Base):
    """A challenger model's score of a recorded assessment (shadow mode).

    Stored beside the immutable assessment; it never influenced the decision.
    """

    __tablename__ = "shadow_scores"
    __table_args__ = (Index("ix_shadow_scores_assessment_bundle", "assessment_id", "bundle_id", unique=True),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(
        String(36),
        ForeignKey("assessment_audit.assessment_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, index=True, default=lambda: datetime.now(timezone.utc))
    bundle_id = Column(String(100), nullable=False, index=True)
    bundle_hash = Column(String(64), nullable=False)
    raw_probability = Column(Float, nullable=False)
    calibrated_pd = Column(Float, nullable=False)
    decision = Column(String(20), nullable=False)
    history_provided = Column(Boolean, nullable=False, default=False)
    latency_ms = Column(Float, nullable=True)

    assessment = relationship("AssessmentAudit", back_populates="shadow_scores")

    def to_dict(self) -> dict:
        return {
            "assessment_id": self.assessment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "bundle_id": self.bundle_id,
            "bundle_hash": self.bundle_hash,
            "raw_probability": self.raw_probability,
            "calibrated_pd": self.calibrated_pd,
            "decision": self.decision,
            "history_provided": self.history_provided,
            "latency_ms": self.latency_ms,
        }


class DecisionLetter(Base):
    """A letter drafted for the applicant of a recorded case.

    Built only from what the case recorded (stated principal reasons, any issued counteroffer).
    `generated_by` says whether the wording came from the AI or the template.
    """

    __tablename__ = "decision_letters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    letter_id = Column(String(36), unique=True, nullable=False, index=True, default=lambda: str(uuid.uuid4()))
    assessment_id = Column(
        String(36),
        ForeignKey("assessment_audit.assessment_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, index=True, default=lambda: datetime.now(timezone.utc))
    kind = Column(String(20), nullable=False)
    generated_by = Column(String(20), nullable=False)
    model = Column(String(100), nullable=True)
    prompt_version = Column(String(40), nullable=False)
    fallback_reason = Column(String(300), nullable=True)
    content = Column(JsonType, nullable=False)

    assessment = relationship("AssessmentAudit", back_populates="letters")

    def to_dict(self) -> dict:
        return {
            "letter_id": self.letter_id,
            "assessment_id": self.assessment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "kind": self.kind,
            "generated_by": self.generated_by,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "fallback_reason": self.fallback_reason,
            "letter": self.content,
        }


class GuideAnswer(Base):
    """An answer the project guide gave to an opening question, reused when the question is asked again.

    Keyed by the normalised question and the version of the documents and prompt it was answered
    from, so answers go stale when the documents change.
    """

    __tablename__ = "guide_answers"
    __table_args__ = (Index("ix_guide_answers_key_version", "question_key", "corpus_version", unique=True),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    question_key = Column(String(500), nullable=False)
    corpus_version = Column(String(32), nullable=False)
    question = Column(String(1000), nullable=False)
    answer = Column(JsonType, nullable=False)
    model = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    hits = Column(Integer, nullable=False, default=0)
    last_hit_at = Column(DateTime(timezone=True), nullable=True)


class AIDailySpend(Base):
    """Estimated AI spend (USD) per UTC day, so the daily budget survives restarts of the API."""

    __tablename__ = "ai_daily_spend"

    day = Column(Date, primary_key=True)
    spent_usd = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

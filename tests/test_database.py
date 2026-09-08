"""Unit and integration tests for PostgreSQL database connection and AssessmentAudit model."""

from datetime import datetime, timezone
import uuid
import pytest
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal, check_database_health, engine
from backend.models import AssessmentAudit


def test_database_health_check():
    """Verify check_database_health returns True for active PostgreSQL instance."""
    assert check_database_health() is True


def test_create_and_query_assessment_audit():
    """Verify inserting and retrieving an AssessmentAudit record."""
    db = SessionLocal()
    unique_id = str(uuid.uuid4())

    try:
        record = AssessmentAudit(
            assessment_id=unique_id,
            created_at=datetime.now(timezone.utc),
            applicant_data={"AMT_INCOME_TOTAL": 180000.0, "AMT_CREDIT": 450000.0},
            raw_probability=0.085,
            calibrated_pd=0.078,
            risk_category="LOW",
            decision="APPROVE",
            reason_codes=[{"feature": "credit_to_income", "direction": "decreases_risk", "shap_value": -0.15, "reason": "Favorable debt ratio"}],
            model_version="xgboost_calibrated_v1",
            calibration_version="platt_scaling_validation_v1",
            feature_pipeline_version="phase1_features_v1",
            policy_version="illustrative_policy_v1",
        )
        db.add(record)
        db.commit()

        # Query back
        retrieved = db.query(AssessmentAudit).filter(AssessmentAudit.assessment_id == unique_id).first()
        assert retrieved is not None
        assert retrieved.assessment_id == unique_id
        assert retrieved.calibrated_pd == 0.078
        assert retrieved.decision == "APPROVE"
        assert retrieved.risk_category == "LOW"
        assert retrieved.applicant_data["AMT_INCOME_TOTAL"] == 180000.0

        # Test to_dict method
        rec_dict = retrieved.to_dict()
        assert rec_dict["assessment_id"] == unique_id
        assert rec_dict["calibrated_pd"] == 0.078
        assert rec_dict["decision"] == "APPROVE"

    finally:
        # Clean up
        db.query(AssessmentAudit).filter(AssessmentAudit.assessment_id == unique_id).delete()
        db.commit()
        db.close()


def test_assessment_id_unique_constraint():
    """Verify that duplicate assessment_ids trigger IntegrityError."""
    db = SessionLocal()
    duplicate_id = str(uuid.uuid4())

    try:
        record1 = AssessmentAudit(
            assessment_id=duplicate_id,
            created_at=datetime.now(timezone.utc),
            applicant_data={"test": 1},
            raw_probability=0.1,
            calibrated_pd=0.1,
            risk_category="LOW",
            decision="APPROVE",
            reason_codes=[],
            model_version="v1",
            calibration_version="v1",
            feature_pipeline_version="v1",
            policy_version="v1",
        )
        db.add(record1)
        db.commit()

        record2 = AssessmentAudit(
            assessment_id=duplicate_id,
            created_at=datetime.now(timezone.utc),
            applicant_data={"test": 2},
            raw_probability=0.2,
            calibrated_pd=0.2,
            risk_category="MEDIUM",
            decision="MANUAL_REVIEW",
            reason_codes=[],
            model_version="v1",
            calibration_version="v1",
            feature_pipeline_version="v1",
            policy_version="v1",
        )
        db.add(record2)
        with pytest.raises(IntegrityError):
            db.commit()

    finally:
        db.rollback()
        db.query(AssessmentAudit).filter(AssessmentAudit.assessment_id == duplicate_id).delete()
        db.commit()
        db.close()

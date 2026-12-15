"""The audit ledger is append-only and its probabilities are probabilities, enforced by the database."""

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.database import SessionLocal
from backend.models import AssessmentAudit, ReviewDecision


def _record(**overrides):
    values = dict(
        assessment_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc),
        applicant_data={"x": 1},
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
    values.update(overrides)
    return AssessmentAudit(**values)


@pytest.fixture
def stored(purge_audit_rows):
    ids = []

    def add(**overrides):
        record = _record(**overrides)
        case = record.assessment_id
        with SessionLocal() as db:
            db.add(record)
            db.commit()
        ids.append(case)
        return case

    yield add
    with SessionLocal() as db:  # children first: their foreign keys are RESTRICT
        db.execute(text("DELETE FROM review_decisions WHERE assessment_id = ANY(:ids)"), {"ids": ids})
        db.commit()
    purge_audit_rows(ids)


def test_update_of_an_audit_row_is_rejected(stored):
    case = stored()
    with SessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("UPDATE assessment_audit SET decision = 'REJECT' WHERE assessment_id = :id"), {"id": case})
            db.commit()
        db.rollback()
        assert db.query(AssessmentAudit).filter_by(assessment_id=case).one().decision == "APPROVE"


def test_delete_of_an_audit_row_is_rejected(stored):
    case = stored()
    with SessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("DELETE FROM assessment_audit WHERE assessment_id = :id"), {"id": case})
            db.commit()
        db.rollback()
        assert db.query(AssessmentAudit).filter_by(assessment_id=case).count() == 1


@pytest.mark.parametrize("column", ["calibrated_pd", "raw_probability"])
@pytest.mark.parametrize("value", [1.01, -0.01])
def test_probabilities_outside_zero_one_are_rejected(column, value):
    with SessionLocal() as db:
        db.add(_record(**{column: value}))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_boundary_probabilities_are_accepted(stored):
    stored(calibrated_pd=0.0, raw_probability=1.0)


def test_deleting_an_assessment_cannot_cascade_to_its_review(stored, purge_audit_rows):
    case = stored(decision="MANUAL_REVIEW", risk_category="MEDIUM")
    with SessionLocal() as db:
        db.add(ReviewDecision(
            review_id=str(uuid.uuid4()), assessment_id=case, created_at=datetime.now(timezone.utc), reviewer="t",
            model_decision="MANUAL_REVIEW", final_decision="APPROVE", outcome_type="RESOLVED", reason_category="OTHER", note="n",
        ))
        db.commit()
    # Even with the trigger out of the way (test cleanup), the RESTRICT foreign key stops the delete.
    with pytest.raises(DBAPIError):
        purge_audit_rows([case])
    with SessionLocal() as db:
        assert db.query(ReviewDecision).filter_by(assessment_id=case).count() == 1
        trigger_enabled = db.scalar(text("SELECT tgenabled FROM pg_trigger WHERE tgname = 'trg_assessment_audit_immutable'"))
    assert trigger_enabled == "O", "the failed cleanup rolled back, so the trigger is enabled again"

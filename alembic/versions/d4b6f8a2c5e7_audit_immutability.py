"""audit_immutability

Makes the audit ledger tamper-evident at the database level:
- foreign keys onto assessment_audit are ON DELETE RESTRICT (was CASCADE), so deleting an
  assessment can no longer erase its reviews, outcomes, counteroffers, shadow scores or letters;
- a trigger rejects any UPDATE or DELETE of an assessment_audit row (TRUNCATE is not covered by
  row triggers; the test suite uses it to reset the database);
- probabilities are constrained to [0, 1].

Revision ID: d4b6f8a2c5e7
Revises: c1a5e7b9d3f2
Create Date: 2026-12-14 13:10:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd4b6f8a2c5e7'
down_revision: Union[str, Sequence[str], None] = 'c1a5e7b9d3f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHILD_TABLES = ('loan_outcomes', 'review_decisions', 'counteroffers', 'shadow_scores', 'decision_letters')


def _set_fk_action(action: str) -> None:
    for table in CHILD_TABLES:
        name = f'{table}_assessment_id_fkey'
        op.drop_constraint(name, table, type_='foreignkey')
        op.create_foreign_key(name, table, 'assessment_audit', ['assessment_id'], ['assessment_id'], ondelete=action)


def upgrade() -> None:
    _set_fk_action('RESTRICT')

    op.execute(
        """
        CREATE FUNCTION assessment_audit_immutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'assessment_audit is append-only: % is not allowed', TG_OP
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_assessment_audit_immutable
        BEFORE UPDATE OR DELETE ON assessment_audit
        FOR EACH ROW EXECUTE FUNCTION assessment_audit_immutable()
        """
    )

    op.create_check_constraint('ck_assessment_audit_calibrated_pd_range', 'assessment_audit', 'calibrated_pd BETWEEN 0 AND 1')
    op.create_check_constraint('ck_assessment_audit_raw_probability_range', 'assessment_audit', 'raw_probability BETWEEN 0 AND 1')


def downgrade() -> None:
    op.drop_constraint('ck_assessment_audit_raw_probability_range', 'assessment_audit', type_='check')
    op.drop_constraint('ck_assessment_audit_calibrated_pd_range', 'assessment_audit', type_='check')
    op.execute('DROP TRIGGER trg_assessment_audit_immutable ON assessment_audit')
    op.execute('DROP FUNCTION assessment_audit_immutable()')
    _set_fk_action('CASCADE')

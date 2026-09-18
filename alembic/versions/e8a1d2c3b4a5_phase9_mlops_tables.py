"""phase9_mlops_tables

Revision ID: e8a1d2c3b4a5
Revises: f79800c2afc8
Create Date: 2026-09-16 20:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e8a1d2c3b4a5'
down_revision: Union[str, Sequence[str], None] = 'f79800c2afc8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Update assessment_audit table with bundle provenance
    op.add_column('assessment_audit', sa.Column('bundle_id', sa.String(length=100), nullable=True))
    op.add_column('assessment_audit', sa.Column('bundle_hash', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_assessment_audit_bundle_id'), 'assessment_audit', ['bundle_id'], unique=False)

    # 2. Create model_registry table
    op.create_table('model_registry',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('bundle_id', sa.String(length=100), nullable=False),
        sa.Column('bundle_path', sa.String(length=500), nullable=False),
        sa.Column('bundle_hash', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('is_active_champion', sa.Boolean(), nullable=False),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('calibration_version', sa.String(length=50), nullable=False),
        sa.Column('feature_pipeline_version', sa.String(length=50), nullable=False),
        sa.Column('policy_version', sa.String(length=50), nullable=False),
        sa.Column('registered_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('promoted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('registered_by', sa.String(length=100), nullable=False),
        sa.Column('promotion_reason', sa.String(length=500), nullable=True),
        sa.Column('rollback_reason', sa.String(length=500), nullable=True),
        sa.Column('manifest_metadata', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
        sa.Column('gate_evaluation_results', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_model_registry_bundle_id'), 'model_registry', ['bundle_id'], unique=True)
    op.create_index(op.f('ix_model_registry_status'), 'model_registry', ['status'], unique=False)
    op.create_index(
        'uq_active_champion',
        'model_registry',
        ['is_active_champion'],
        unique=True,
        postgresql_where=sa.text('is_active_champion = true')
    )

    # 3. Create model_lifecycle_events table
    op.create_table('model_lifecycle_events',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('bundle_id', sa.String(length=100), nullable=False),
        sa.Column('event_type', sa.String(length=50), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actor', sa.String(length=100), nullable=False),
        sa.Column('details', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.ForeignKeyConstraint(['bundle_id'], ['model_registry.bundle_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_model_lifecycle_events_bundle_id'), 'model_lifecycle_events', ['bundle_id'], unique=False)
    op.create_index(op.f('ix_model_lifecycle_events_event_type'), 'model_lifecycle_events', ['event_type'], unique=False)
    op.create_index(op.f('ix_model_lifecycle_events_timestamp'), 'model_lifecycle_events', ['timestamp'], unique=False)

    # 4. Create loan_outcomes table
    op.create_table('loan_outcomes',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('assessment_id', sa.String(length=36), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('maturity_months', sa.Integer(), nullable=False),
        sa.Column('performance_status', sa.String(length=50), nullable=False),
        sa.Column('days_past_due', sa.Integer(), nullable=False),
        sa.Column('realized_default', sa.Integer(), nullable=True),
        sa.Column('loss_given_default', sa.Float(), nullable=True),
        sa.Column('metadata_info', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_audit.assessment_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_loan_outcomes_assessment_id'), 'loan_outcomes', ['assessment_id'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_loan_outcomes_assessment_id'), table_name='loan_outcomes')
    op.drop_table('loan_outcomes')
    
    op.drop_index(op.f('ix_model_lifecycle_events_timestamp'), table_name='model_lifecycle_events')
    op.drop_index(op.f('ix_model_lifecycle_events_event_type'), table_name='model_lifecycle_events')
    op.drop_index(op.f('ix_model_lifecycle_events_bundle_id'), table_name='model_lifecycle_events')
    op.drop_table('model_lifecycle_events')
    
    op.drop_index('uq_active_champion', table_name='model_registry')
    op.drop_index(op.f('ix_model_registry_status'), table_name='model_registry')
    op.drop_index(op.f('ix_model_registry_bundle_id'), table_name='model_registry')
    op.drop_table('model_registry')

    op.drop_index(op.f('ix_assessment_audit_bundle_id'), table_name='assessment_audit')
    op.drop_column('assessment_audit', 'bundle_hash')
    op.drop_column('assessment_audit', 'bundle_id')

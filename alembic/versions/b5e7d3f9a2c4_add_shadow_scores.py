"""add_shadow_scores

Challenger (shadow) scores of recorded assessments, stored beside the immutable assessment.

Revision ID: b5e7d3f9a2c4
Revises: a4f6c2d8e3b1
Create Date: 2026-10-11 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b5e7d3f9a2c4'
down_revision: Union[str, Sequence[str], None] = 'a4f6c2d8e3b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('shadow_scores',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('assessment_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('bundle_id', sa.String(length=100), nullable=False),
        sa.Column('bundle_hash', sa.String(length=64), nullable=False),
        sa.Column('raw_probability', sa.Float(), nullable=False),
        sa.Column('calibrated_pd', sa.Float(), nullable=False),
        sa.Column('decision', sa.String(length=20), nullable=False),
        sa.Column('history_provided', sa.Boolean(), nullable=False),
        sa.Column('latency_ms', sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_audit.assessment_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_shadow_scores_assessment_id'), 'shadow_scores', ['assessment_id'], unique=False)
    op.create_index(op.f('ix_shadow_scores_created_at'), 'shadow_scores', ['created_at'], unique=False)
    op.create_index(op.f('ix_shadow_scores_bundle_id'), 'shadow_scores', ['bundle_id'], unique=False)
    op.create_index('ix_shadow_scores_assessment_bundle', 'shadow_scores', ['assessment_id', 'bundle_id'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_shadow_scores_assessment_bundle', table_name='shadow_scores')
    op.drop_index(op.f('ix_shadow_scores_bundle_id'), table_name='shadow_scores')
    op.drop_index(op.f('ix_shadow_scores_created_at'), table_name='shadow_scores')
    op.drop_index(op.f('ix_shadow_scores_assessment_id'), table_name='shadow_scores')
    op.drop_table('shadow_scores')

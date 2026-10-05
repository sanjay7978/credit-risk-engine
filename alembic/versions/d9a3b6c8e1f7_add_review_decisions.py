"""add_review_decisions

Underwriter decisions, stored beside the immutable model assessment.

Revision ID: d9a3b6c8e1f7
Revises: c2e8f5a1d6b4
Create Date: 2026-10-06 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd9a3b6c8e1f7'
down_revision: Union[str, Sequence[str], None] = 'c2e8f5a1d6b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('review_decisions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('review_id', sa.String(length=36), nullable=False),
        sa.Column('assessment_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviewer', sa.String(length=100), nullable=False),
        sa.Column('model_decision', sa.String(length=30), nullable=False),
        sa.Column('final_decision', sa.String(length=20), nullable=False),
        sa.Column('outcome_type', sa.String(length=30), nullable=False),
        sa.Column('reason_category', sa.String(length=40), nullable=False),
        sa.Column('note', sa.String(length=1000), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_audit.assessment_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_review_decisions_review_id'), 'review_decisions', ['review_id'], unique=True)
    op.create_index(op.f('ix_review_decisions_assessment_id'), 'review_decisions', ['assessment_id'], unique=True)
    op.create_index(op.f('ix_review_decisions_created_at'), 'review_decisions', ['created_at'], unique=False)
    op.create_index(op.f('ix_review_decisions_final_decision'), 'review_decisions', ['final_decision'], unique=False)
    op.create_index(op.f('ix_review_decisions_outcome_type'), 'review_decisions', ['outcome_type'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_review_decisions_outcome_type'), table_name='review_decisions')
    op.drop_index(op.f('ix_review_decisions_final_decision'), table_name='review_decisions')
    op.drop_index(op.f('ix_review_decisions_created_at'), table_name='review_decisions')
    op.drop_index(op.f('ix_review_decisions_assessment_id'), table_name='review_decisions')
    op.drop_index(op.f('ix_review_decisions_review_id'), table_name='review_decisions')
    op.drop_table('review_decisions')
